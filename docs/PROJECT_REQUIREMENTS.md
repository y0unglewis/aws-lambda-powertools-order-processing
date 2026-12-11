# Yêu cầu đồ án

Nguồn: mô tả chính thức do sinh viên cung cấp khi đăng ký môn Cloud Computing đợt 2, HK1 2026–2027. Bản này tổng hợp yêu cầu; phần nghiệm thu nội bộ không phải rubric bổ sung.

## Đề tài và sản phẩm

**Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools** (Serverless). GVHD: Huỳnh Xuân Phụng.

- Áp dụng idempotency, retry with backoff, DLQ, partial batch failure, structured logging.
- Sản phẩm: order-processing application sử dụng Powertools (idempotency với DynamoDB, logger, metrics), tình huống gửi trùng và lỗi tạm thời, báo cáo Before/After.
- Dịch vụ bắt buộc: Lambda, SQS, DynamoDB, CloudWatch, API Gateway. Không X-Ray.
- Tối đa 2 sinh viên, 4 tuần, ít nhất 8 giờ/tuần/sinh viên; worklog tuần ghi vai trò và giờ thực tế.
- Tất cả tài nguyên phải thực sự deploy và chạy trên AWS Learner Lab. Có thể dùng AI tham khảo, sinh code, debug; ghi rõ AI-assisted; sinh viên giải thích được code/cấu hình.
- Chỉ us-east-1/us-west-2; LabRole/LabInstanceProfile, không tạo IAM user/role; EC2 nano–large, tối đa 9 instances, 32 vCPU chạy đồng thời/region; EBS tối đa 100 GB gp2/gp3. Project/Owner tags, cleanup sau mỗi phiên, báo cáo chi phí cuối đợt.
- Minh chứng Console/CLI có Account ID, Region, time; source/templates trên Git; report, architecture diagram; video tối đa 10 phút.

## Tiến độ yêu cầu

Tuần 1 nghiên cứu dịch vụ, thiết kế kiến trúc, nền tảng và tags; tuần 2 core + test từng phần; tuần 3 tích hợp, security, CloudWatch, IaC/automation khi phù hợp; tuần 4 test tổng thể, cost, cleanup, report/demo. VPC/S3/EC2 là ví dụ nền tảng chung, không tự thêm vào đề tài nếu không cần; xác nhận GVHD khi có nghi vấn.

## Hướng phát triển (ngoài Phase 1)

Đề tài mở rộng: tiêu chuẩn độ tin cậy cho hệ thống serverless doanh nghiệp. Giai đoạn 2: kiểm thử hỗn loạn có kiểm soát đối với Lambda. Giai đoạn 3: thư viện nội bộ và danh sách kiểm tra khi rà soát. Hướng nghiên cứu: phân loại lỗi và chiến lược phục hồi. Phases 2–3 do GVHD quyết định thời gian/quy mô; giữ giới hạn lab, tái sử dụng Phase 1 IaC/source; nghiên cứu cần câu hỏi, phương pháp, đo trên AWS và so sánh cách khác.

## Nghiệm thu nội bộ đề xuất

- [ ] API, SQS, Lambda, DynamoDB hoạt động thật trên AWS; CloudWatch có logs/metrics.
- [ ] Baseline và improved có ref Git, cùng input và cấu hình đối chứng.
- [ ] Gửi trùng/đồng thời, payload conflict, crash sau write: improved không lặp side effect trong phạm vi đã kiểm thử.
- [ ] Lỗi tạm thời phục hồi; lỗi kéo dài vào DLQ; partial batch chỉ retry record lỗi; ghi rõ hành vi backoff mặc định.
- [ ] Có dữ liệu và phương pháp đo trước/sau, không tuyên bố exactly-once toàn hệ thống hoặc tiết kiệm chi phí nếu chưa đo.
- [ ] Đủ worklogs, AI disclosure, source/templates, diagram, report, evidence, video, chi phí và cleanup.

Xem [Danh sách nhiệm vụ](TASK_BREAKDOWN.md), [Quy định AWS Learner Lab](AWS_LAB_RULES.md).

## Quy cách báo cáo tuần (R4)

Nộp toàn bộ nội dung trực tiếp dạng Markdown trên website, không đính kèm tệp. Lưu ảnh và log thực tế tại evidence/week-XX/ và dẫn link trong báo cáo.
