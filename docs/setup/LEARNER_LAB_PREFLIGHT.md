# W1-08 — Kiểm tra AWS Learner Lab

- Issue: #9
- Trạng thái: Đã kiểm tra nền tảng; tổng 45 phút, Issue #9 đã đóng. Xem [ảnh và log](../../evidence/week-01/learner-lab/README.md).
- Chỉ kiểm tra đọc, chưa tạo/sửa/xóa tài nguyên, chưa triển khai.

## 1. Mở lab và kiểm tra thông tin

1. Mở AWS Academy Learner Lab; đọc giới hạn và bảng ngân sách. Start Lab nếu được cấp quyền và cần làm việc; đợi trạng thái sẵn sàng, mở AWS Console.
2. Ghi riêng số dư/ngân sách, thời gian phiên, Account ID, region và thời điểm kiểm tra. Không đưa thông tin xác thực lên repo public.
3. Chọn us-east-1 hoặc us-west-2 theo quyền lab thực tế. Ưu tiên us-east-1 nếu được phép. Chưa giả định tài khoản được cấp quyền.
4. Xác minh LabRole có sẵn và policy có thể xem được; không tạo IAM role/user, không sửa policy. Nếu không xem được, ghi BLOCKED/UNKNOWN, không tìm cách vượt quyền.

## 2. Kiểm tra CLI (tùy chọn, nếu đã cấu hình credential tạm thời của Learner Lab đúng hướng dẫn)

Chạy tại PowerShell. Không sử dụng credential của tài khoản khác. Không gửi credential vào chat/GitHub.

```powershell
aws --version
aws configure list
aws sts get-caller-identity
$region = 'us-east-1'
aws lambda list-functions --region $region --max-items 5
aws sqs list-queues --region $region --max-items 5
aws dynamodb list-tables --region $region --max-items 5
aws apigatewayv2 get-apis --region $region --max-items 5
aws logs describe-log-groups --region $region --max-items 5
aws iam get-role --role-name LabRole
```

Các lệnh là kiểm tra đọc; chỉ chạy sau khi xác nhận đúng lab. Nếu CLI chưa có credentials, dùng Console; không cần chia sẻ secret access key/session token. List thành công chỉ xác minh quyền list tương ứng; không chứng minh quyền Create/Update/PassRole. Nếu AccessDenied, ghi nguyên loại lỗi (ẩn identifier nhạy cảm), không coi là quyền deploy bị từ chối cho mọi API.

## 3. Bảng kết quả thực tế

| Kiểm tra | Cách kiểm tra | Kết quả |
|---|---|---|
| Learner Lab hoạt động | Trạng thái lab | PASS, đã End Lab thành công |
| Ngân sách và số dư | Bảng ngân sách lab | $50, sử dụng $0 theo hiển thị |
| Region | Console, xác minh giới hạn lab | us-east-1 |
| Lambda | Console/CLI list | 5 functions có sẵn |
| SQS | Console/CLI list | Không output/lỗi trong log; chưa lưu exit code |
| DynamoDB | Console/CLI list | TableNames rỗng |
| API Gateway | Console/CLI list | Items rỗng (v2) |
| CloudWatch Logs | Console/CLI list | 3 log groups có sẵn |
| LabRole | IAM get-role hoặc role được hiển thị trong Lambda console | Đã đọc LabRole, trust policy có Lambda |
| iam:PassRole / quyền triển khai | Kiểm tra policy nếu được phép; chưa có thao tác Create | UNKNOWN |

## 4. Quy ước tên tài nguyên và tags (đề xuất)

Prefix `lambda-powertools` (thêm `baseline` hoặc `improved` khi cần cách ly thí nghiệm). Ví dụ: `lambda-powertools-baseline-orders`, `lambda-powertools-improved-orders`, `lambda-powertools-improved-dlq`, `lambda-powertools-improved-idempotency`. Dùng cùng cấu hình thử nghiệm, không chia sẻ dữ liệu làm sai lệch kết quả baseline/improved.

Tags: `Project=lambda-powertools-order-processing`, `Owner=y0unglewis`, `Environment=lab`, `Variant=baseline` hoặc `improved` nếu phù hợp. Chỉ áp dụng khi dịch vụ và quyền lab cho phép; chưa tạo tags/tài nguyên ở bước này.

## 5. Ngân sách và cleanup

- Kiểm tra số dư thật và giới hạn lab; không ghi chi phí 0 nếu chưa xác minh.
- Không chạy load test, deploy, redrive hoặc tạo thêm tài nguyên trong task tuần 1.
- Sau khi kiểm tra, đóng lab theo quy định của khóa học; không tự xóa tài nguyên đã tồn tại, không ảnh hưởng lab khác.
- Lưu ảnh và log thực tế theo quy định R4; không công khai credential. Kiểm tra nội dung trước khi push.

## 6. Nghiệm thu

- [x] Xác nhận môi trường lab và ngân sách, region.
- [x] Đã thực hiện lệnh kiểm tra 5 dịch vụ; SQS thiếu exit code, không khẳng định quyền list độc lập.
- [x] Kiểm tra LabRole và phạm vi quyền có thể xác minh, ghi rõ quyền chưa biết.
- [ ] Review quy ước tên/tag, giới hạn chi phí và cleanup.
- [x] Ghi kết quả thực tế, blocker và minh chứng; không đánh dấu PASS khi chưa kiểm tra.
- [x] Đã review kiến trúc sơ bộ; chưa xác nhận khả năng triển khai AWS.
