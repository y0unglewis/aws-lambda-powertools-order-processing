# Quy định AWS Learner Lab

## Giới hạn

| Hạng mục | Quy định |
|---|---|
| Khu vực | us-east-1 hoặc us-west-2; ưu tiên us-east-1 |
| IAM | LabRole/LabInstanceProfile; không tạo IAM user/role |
| EC2 | nano–large, tối đa 9 instances và 32 vCPU đồng thời/region |
| EBS | Tối đa 100 GB; gp2/gp3/sc1/standard, không provisioned IOPS |
| Lambda | Tối đa 10 concurrent executions; giới hạn tải thử theo tài khoản và quyền Lab |
| Nhãn tài nguyên | Project và Owner trên tài nguyên hỗ trợ tags |
| Dọn dẹp | Dừng/xóa tài nguyên sau mỗi phiên |
| Chi phí | Kiểm tra budget từng phiên; Cost Explorer theo service/tag, phân tích tối ưu và cleanup cuối đợt |
| Phạm vi | Lambda, SQS, DynamoDB, API Gateway, CloudWatch; không X-Ray |

EC2/EBS là giới hạn chung, không bắt buộc tạo. Ngân sách tuần 1 đã kiểm tra; quyền tạo tài nguyên và ngân sách còn lại phải kiểm chứng theo phiên.

## Trước mỗi phiên

- Xác nhận lab account, region, người phụ trách, tài nguyên của project và budget còn lại. Nếu CLI đã cấu hình, dùng aws sts get-caller-identity; chỉ lưu minh chứng gốc không chứa credentials, session token, mật khẩu, cookie hoặc thông tin của người khác. Thông tin cá nhân của chính chủ repository (họ tên, MSSV, email sinh viên, AWS Account ID, Learner Lab username, thông tin khóa học, IP nội bộ, đường dẫn máy cá nhân) được phép xuất hiện trong evidence theo xác nhận của chủ repository.
- Kiểm tra quyền Lambda execution role/PassRole, SQS event source mapping, DynamoDB, API Gateway, CloudWatch. Không sửa role có sẵn; nếu AccessDenied, ghi blocker và hỏi GVHD.
- Chỉ deploy khi được phép. CloudFormation đề xuất, nếu được phép và có phương án đóng gói artifact hợp lệ. Không tạo IAM role gián tiếp qua template/construct; không mặc định LabRole là CloudFormation service role hợp lệ.
- Tránh VPC/NAT/EC2, dịch vụ ngoài phạm vi hoặc tài nguyên đắt nếu không cần; kiểm tra template, tags, dự kiến chi phí và tên tài nguyên.

## Cấu hình thử nghiệm ban đầu (đề xuất)

Lambda timeout 10s, SQS visibility timeout 60s, batch size 5, batching window 0s, maxReceiveCount 5, idempotency expiration 24 giờ (86400s, thống nhất với thiết kế tuần 1). Kiểm tra visibility >= 6 * Lambda timeout + batching window; queue và Lambda cùng region. Dùng Standard Queue, DLQ redrive policy và DLQ retention phù hợp (dài hơn source queue). Bật ReportBatchItemFailures chỉ ở thí nghiệm improved tương ứng. Điều chỉnh sau thử nghiệm có ghi nhận.

- Lambda/SQS có retry và backoff mặc định; thí nghiệm riêng cho code error/throttling và partial batch. Không hứa chính xác thời điểm retry hoặc batch grouping.
- Retry ứng dụng nếu cần: chỉ lỗi tạm thời, bounded exponential backoff + jitter, không vượt timeout; không retry lồng không kiểm soát. Phân biệt retry SDK, retry ứng dụng và SQS redelivery.
- DynamoDB on-demand nếu lab cho phép; TTL idempotency, conditional write cho dữ liệu nghiệp vụ. TTL không thay thế bảo vệ lâu dài chống ghi trùng.
- Xác minh encryption at rest của SQS/DLQ và DynamoDB; kiểm soát truy cập API, TLS, không hardcode secrets.
- CloudWatch retention ngắn, metric dimensions hữu hạn; giới hạn tải thử, bắt đầu 10 events rồi mới tăng. Không tạo alarm/dashboards quá mức ngân sách.

## Trong và sau phiên

- Lưu ảnh/log gốc có Account ID, Region, ngày giờ và kết quả; không crop/chỉnh sửa ảnh. Ghi Git SHA, run ID, config và số liệu. Chỉ push minh chứng không chứa credentials, session token, mật khẩu, cookie hoặc dữ liệu của người khác; thông tin của chính chủ repository được phép công khai theo xác nhận trong `AGENTS.md`. Giữ nguyên secret scanning; chụp lại an toàn nếu ảnh gốc có bí mật.
- Trước cleanup dừng gửi test, vô hiệu event source mapping khi cần, lưu log/DLQ/data phục vụ báo cáo. Xóa đúng stack/tài nguyên của project (API, Lambda, mapping, queues, tables, logs, dashboard/alarms và artifacts nếu có); không xóa tài nguyên chung.
- Kiểm tra tài nguyên còn lại, chi phí hiển thị và ghi pending nếu số liệu chưa cập nhật. End Lab không chứng minh đã cleanup.
- Ghi worklog, lỗi quyền, phương án xử lý và chi phí; không giả định chi phí bằng 0.

Tham khảo: [SQS configuration](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html), [SQS error handling](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html), [Powertools TypeScript](https://docs.aws.amazon.com/powertools/typescript/latest/).
