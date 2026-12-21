# W3-04 — Dead Letter Queue (DLQ) và Redrive

## Mục tiêu

Kiểm chứng khả năng cô lập message lỗi kéo dài sang Dead Letter Queue (DLQ) khi vượt ngưỡng `maxReceiveCount` (TC10) và phục hồi có kiểm soát bằng native SQS redrive sau khi khắc phục lỗi (TC11), đảm bảo không ghi trùng side effect nghiệp vụ trong DynamoDB Orders (`processingCount = 1`).

## Cơ chế hoạt động trên hệ thống hiện tại

- **Source Queue:** `lambda-powertools-baseline-queue` (SQS Standard, `VisibilityTimeout = 60s`).
- **DLQ:** `lambda-powertools-baseline-dlq` (SQS Standard, lưu giữ message lỗi để điều tra và phục hồi).
- **RedrivePolicy:** `maxReceiveCount = 5`, trỏ sang `lambda-powertools-baseline-dlq`.
- **Lambda Consumer:** `lambda-powertools-baseline-consumer` (chạy mã Improved có Idempotency, Logger và controlled fault injection từ W3-03, `Timeout = 10s`, `BatchSize = 5`, chưa bật partial batch response).
- **Lỗi kéo dài có kiểm soát (`persistent`):** Khi `ORDER_TEST_FAULT_MODE=persistent` và `ORDER_TEST_FAULT_ORDER_ID=W304-<yyyyMMddHHmmss>-FAULT`, handler ném `SimulatedPersistentError` trước khi gọi Powertools Idempotency và `OrderRepository.saveOnce()`. Không ghi dữ liệu vào bảng `Orders` trong suốt quá trình lỗi kéo dài.

## Thiết kế kiểm thử TC10 và TC11

### TC10 — Lỗi kéo dài chuyển vào DLQ

1. Bật `ORDER_TEST_FAULT_MODE=persistent` và `ORDER_TEST_FAULT_ORDER_ID=<RUN_ID>-FAULT` trên Lambda Consumer.
2. Chạy preflight chỉ đọc bằng `scripts/test_dlq_tc10_tc11.py --phase tc10` để xác minh ownership/tags, Account ID, Region, concurrency, `RedrivePolicy` (`maxReceiveCount = 5`), `Orders` chưa có đơn mục tiêu, Source Queue và DLQ đều rỗng.
3. Bật Event Source Mapping, chạy `--phase tc10 --apply` để gửi đúng 1 SQS message thử nghiệm.
4. Quan sát CloudWatch Logs và xác minh:
   - Đầy đủ và chính xác các lần nhận từ `attempt = 1` đến `5` theo `maxReceiveCount = 5` với `errorType = SimulatedPersistentError`; từ chối nếu thiếu, thừa hoặc ngoài phạm vi `1..5`.
   - Khớp đầy đủ tương quan `runId`, `orderId` và `messageId` trong CloudWatch Logs.
   - Không có bản ghi `SUCCESS` / `EXECUTED` trong CloudWatch và bảng `Orders` không chứa `orderId` thử nghiệm.
   - Source Queue trở về rỗng (`0/0/0`) và DLQ chứa đúng 1 message khớp `orderId` và `MessageId` đã gửi.

### TC11 — Tắt lỗi và Native SQS Redrive có kiểm soát

1. Tắt fault injection: đặt `ORDER_TEST_FAULT_MODE=off` và xóa `ORDER_TEST_FAULT_ORDER_ID`.
2. Chạy preflight `--phase tc11` để xác minh phạm vi trước khi redrive:
   - Fault mode đã tắt, `Orders` vẫn chưa có đơn mục tiêu.
   - Source Queue rỗng, DLQ có đúng 1 message sẵn sàng (`NotVisible = 0`, `Delayed = 0`) và nội dung khớp `orderId` mục tiêu.
   - **Tác động của `ReceiveMessage` trong TC11 preflight:** Script gọi `sqs:ReceiveMessage` với `VisibilityTimeout = 0` để đọc và kiểm tra `orderId` trong DLQ. Thao tác này không xóa message, không giữ message ở trạng thái ẩn và không kích hoạt redrive, **nhưng trong SQS vẫn làm tăng `ApproximateReceiveCount`** (và cập nhật `ApproximateFirstReceiveTimestamp` nếu là lần nhận đầu trên DLQ). Do đó, TC11 preflight là bước kiểm tra phạm vi không hủy dữ liệu, **không phải thao tác hoàn toàn chỉ đọc**.
3. Chạy `--phase tc11 --apply` để kích hoạt native SQS redrive:
   - Chụp trạng thái `ListMessageMoveTasks` trước khi khởi tạo (dừng ngay nếu đã có task khác ở trạng thái `RUNNING`/`CANCELLING`).
   - Gọi `StartMessageMoveTask` (`SourceArn = dlq_arn`, `DestinationArn = queue_arn`, `MaxNumberOfMessagesPerSecond = 1`) và xác minh `TaskHandle` hợp lệ, không trùng task cũ.
   - **Xác minh danh tính redrive task:** Không mặc định lấy task mới nhất trong `ListMessageMoveTasks`. Ưu tiên khớp chính xác `TaskHandle` khi AWS trả về (thường khi task đang `RUNNING`) và ghim `StartedTimestamp`; khi task đã hoàn tất và AWS không còn trả về `TaskHandle`, kết hợp snapshot trước khi khởi tạo, `SourceArn`, `DestinationArn` và `StartedTimestamp` để xác định duy nhất. Dừng ngay nếu không thể xác định duy nhất.
   - Chỉ chấp nhận khi task đạt `Status = COMPLETED` và `ApproximateNumberOfMessagesMoved = 1` (và `ApproximateNumberOfMessagesToMove = 1` nếu có).
4. Xác minh xử lý sau redrive:
   - CloudWatch Logs ghi nhận cả `EXECUTED` và `SUCCESS` khớp `runId`, `orderId`, `processingCount = 1` và **cùng thuộc một `messageId` hợp lệ sau redrive** (không yêu cầu `messageId` sau redrive phải giống `messageId` trước redrive vì SQS cấp `MessageId` mới khi redrive). Không có lỗi `FAILED` sau redrive.
   - Bảng `Orders` có `processingCount = 1`, `totalAmount = 300000`, `status = PROCESSED`.
   - Cả Source Queue và DLQ đều rỗng (`0/0/0`).

## Xử lý lỗi quyền và lỗi API trong TC11

- Ưu tiên tuyệt đối **native SQS redrive** (`sqs:StartMessageMoveTask` / `sqs:ListMessageMoveTasks`). Không dùng `SendMessage` mới thay cho native redrive.
- **Phân biệt lỗi quyền với lỗi API/cấu hình:**
  - Nếu AWS trả về nhóm mã lỗi phân quyền (`AccessDenied`, `AccessDeniedException`, `UnauthorizedOperation`, `AWS.SimpleQueueService.AccessDenied`), script dừng với mã thoát `2` và ghi nhận rõ trạng thái `BLOCKED (Learner Lab)`.
  - Các lỗi `ClientError` khác (ví dụ `InvalidParameterValue`, `ResourceNotFoundException`, `UnsupportedOperation`, `ThrottlingException`) được báo lỗi kỹ thuật/cấu hình (`RuntimeError`), không gán nhầm thành blocker quyền Learner Lab.

## Phạm vi thực nghiệm AWS và kiểm thử bổ sung

- Thực nghiệm AWS Learner Lab (TC10 và TC11 PASS, native SQS redrive `COMPLETED` chuyển 1 message, `processingCount = 1`) được thực hiện tại commit `30923d74de82d2fa33f41138553d6c0b14b82a51` với minh chứng gốc lưu tại `evidence/week-03/W3-04/`.
- Các cải tiến kiểm tra chặt hơn trong `scripts/test_dlq_tc10_tc11.py` sau thực nghiệm được kiểm chứng cục bộ bằng unit/regression test mock (`tests/test_dlq_tc10_tc11.py`), không chạy lại trên AWS và không sửa đổi minh chứng thực nghiệm đã lưu.

## Khôi phục sau kiểm thử

- Đảm bảo `ORDER_TEST_FAULT_MODE=off` và không còn `ORDER_TEST_FAULT_ORDER_ID`.
- Vô hiệu hóa Event Source Mapping (`Disabled`) cuối phiên.
- Kiểm tra Source Queue và DLQ đều rỗng, giữ lại tài nguyên cho W3-05 và lưu đầy đủ log, ảnh gốc có Account ID, Region, ngày giờ vào `evidence/week-03/W3-04/`.

## Tham khảo

- [Amazon SQS Dead-Letter Queues](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-dead-letter-queues.html)
- [Configuring a DLQ Redrive](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-configure-dead-letter-queue-redrive.html)
- [ListMessageMoveTasks API Reference](https://docs.aws.amazon.com/AWSSimpleQueueService/latest/APIReference/API_ListMessageMoveTasks.html)
