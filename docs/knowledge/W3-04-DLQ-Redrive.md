# W3-04 — Dead Letter Queue (DLQ) và Redrive

## Mục tiêu

Kiểm chứng khả năng cô lập message lỗi kéo dài sang Dead Letter Queue (DLQ) khi vượt ngưỡng `maxReceiveCount` (TC10) và phục hồi có kiểm soát bằng native SQS redrive sau khi khắc phục lỗi (TC11), đảm bảo không ghi trùng side effect nghiệp vụ trong DynamoDB Orders (`processingCount = 1`).

## Cơ chế hoạt động trên hệ thống hiện tại

- **Source Queue:** `lambda-powertools-baseline-queue` (SQS Standard, `VisibilityTimeout = 60s`).
- **DLQ:** `lambda-powertools-baseline-dlq` (SQS Standard, lưu giữ message lỗi để điều tra và phục hồi).
- **RedrivePolicy:** `maxReceiveCount = 5`, trỏ sang `lambda-powertools-baseline-dlq`.
- **Lambda Consumer:** `lambda-powertools-baseline-consumer` (đang chạy mã Improved có Idempotency, Logger và controlled fault injection từ W3-03, `Timeout = 10s`, `BatchSize = 5`, chưa bật partial batch response).
- **Lỗi kéo dài có kiểm soát (`persistent`):** Khi `ORDER_TEST_FAULT_MODE=persistent` và `ORDER_TEST_FAULT_ORDER_ID=W304-<yyyyMMddHHmmss>-FAULT`, handler ném `SimulatedPersistentError` trước khi gọi Powertools Idempotency và `OrderRepository.saveOnce()`. Không ghi dữ liệu vào bảng `Orders` trong suốt quá trình lỗi kéo dài.

## Thiết kế kiểm thử TC10 và TC11

### TC10 — Lỗi kéo dài chuyển vào DLQ

1. Bật `ORDER_TEST_FAULT_MODE=persistent` và `ORDER_TEST_FAULT_ORDER_ID=<RUN_ID>-FAULT` trên Lambda Consumer.
2. Chạy preflight chỉ đọc bằng `scripts/test_dlq_tc10_tc11.py --phase tc10` để xác minh cấu hình, tags, `RedrivePolicy`, `Orders` chưa có đơn mục tiêu, Source Queue và DLQ đều rỗng.
3. Bật Event Source Mapping, chạy `--phase tc10 --apply` để gửi đúng 1 SQS message thử nghiệm.
4. Quan sát CloudWatch Logs ghi nhận các lần nhận lỗi `SimulatedPersistentError`, xác minh:
   - Không có bản ghi `SUCCESS` / `EXECUTED` trong CloudWatch.
   - Bảng `Orders` không chứa `orderId` thử nghiệm.
   - Source Queue trở về rỗng (`0/0/0`) và DLQ chứa đúng 1 message khớp `orderId` và `MessageId` đã gửi.

### TC11 — Tắt lỗi và Native SQS Redrive có kiểm soát

1. Tắt fault injection: đặt `ORDER_TEST_FAULT_MODE=off` và xóa `ORDER_TEST_FAULT_ORDER_ID`.
2. Chạy preflight chỉ đọc `--phase tc11` để xác minh phạm vi:
   - Fault mode đã tắt, `Orders` vẫn chưa có đơn mục tiêu.
   - Source Queue rỗng, DLQ chỉ có đúng 1 message sẵn sàng và nội dung khớp `orderId` thử nghiệm.
3. Chạy `--phase tc11 --apply` để kích hoạt native SQS redrive qua API `StartMessageMoveTask` (`SourceArn = dlq_arn`, `DestinationArn = queue_arn`, `MaxNumberOfMessagesPerSecond = 1`).
4. Theo dõi `ListMessageMoveTasks` đến khi `COMPLETED`, sau đó xác minh:
   - CloudWatch Logs ghi nhận `EXECUTED` và `SUCCESS` với `processingCount = 1` (lưu ý: native SQS redrive cấp `MessageId` mới khi chuyển message từ DLQ về Source Queue).
   - Bảng `Orders` có `processingCount = 1`, `totalAmount = 300000`, `status = PROCESSED`.
   - Cả Source Queue và DLQ đều rỗng (`0/0/0`).

## Xử lý giới hạn quyền Learner Lab

- Ưu tiên tuyệt đối **native SQS redrive** (`sqs:StartMessageMoveTask` / `sqs:ListMessageMoveTasks`).
- Nếu Learner Lab trả về `AccessDenied` / `AccessDeniedException`, script dừng ngay và ghi nhận trạng thái `BLOCKED` kèm mã lỗi thực tế. Không giả mạo PASS và không coi việc gửi một message mới bằng `SendMessage` là native redrive.

## Khôi phục sau kiểm thử

- Đảm bảo `ORDER_TEST_FAULT_MODE=off` và không còn `ORDER_TEST_FAULT_ORDER_ID`.
- Vô hiệu hóa Event Source Mapping (`Disabled`) cuối phiên nếu chưa chạy tiếp.
- Kiểm tra Source Queue và DLQ đều rỗng, lưu đầy đủ log và ảnh gốc có Account ID, Region, ngày giờ vào `evidence/week-03/W3-04/`.

## Tham khảo

- [Amazon SQS Dead-Letter Queues](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html)
- [Configuring a DLQ Redrive](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-configure-dead-letter-queue-redrive.html)
