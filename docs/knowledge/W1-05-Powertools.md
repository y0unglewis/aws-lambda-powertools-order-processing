# W1-05 — Lambda Powertools và phân loại lỗi

## Kiến thức

Powertools for AWS Lambda là bộ thư viện, không phải dịch vụ AWS riêng. Đề tài sử dụng Idempotency, Batch Processing, Logger và Metrics. Idempotency quản lý các yêu cầu cùng nghiệp vụ; dùng `orderId` thay vì SQS messageId. Bản ghi có trạng thái INPROGRESS/COMPLETED và thời hạn hiệu lực; kiểm tra payload ổn định để phát hiện conflict. Powertools không bảo đảm exactly-once toàn hệ thống. Crash sau khi ghi Orders nhưng trước COMPLETED cần Conditional Write và đọc lại bản ghi để xử lý an toàn.

## Phân loại lỗi và cách xử lý

| Loại | Ví dụ | Cách xử lý |
|---|---|---|
| Tạm thời | Throttling, lỗi mạng | Retry hữu hạn, theo dõi backoff |
| Kéo dài | Thiếu quyền, cấu hình sai | Sửa nguyên nhân; DLQ theo policy |
| Validation | quantity âm | API 400; record lỗi trong queue theo chính sách DLQ |
| Conflict | Cùng orderId, payload khác | Không ghi đè; ghi log lỗi |

## Áp dụng

Dùng Batch Processor theo từng record và bật ReportBatchItemFailures. `messageId` phục vụ báo record lỗi; `orderId` phục vụ nghiệp vụ. Logger hỗ trợ JSON log; Metrics hỗ trợ chỉ số tổng hợp. Retry có sẵn ở AWS SDK và Lambda/SQS; khi bật partial batch, Lambda không giảm tốc độ polling vì lỗi record theo cách thông thường. So sánh bằng cùng điều kiện, đo riêng cơ chế retry/backoff. Không dùng X-Ray.

## Tham khảo

- https://docs.aws.amazon.com/powertools/typescript/latest/features/idempotency/
- https://docs.aws.amazon.com/powertools/typescript/latest/features/batch/
- https://docs.aws.amazon.com/powertools/typescript/latest/features/logger/
- https://docs.aws.amazon.com/powertools/typescript/latest/features/metrics/
- https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html
