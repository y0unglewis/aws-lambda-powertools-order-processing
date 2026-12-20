# W3-05 — Xử lý lỗi từng phần của Batch (Partial Batch Failure)

## Mục tiêu

Triển khai mẫu **Partial Batch Failure** bằng `@aws-lambda-powertools/batch` (`2.37.0`) cho Lambda Consumer đọc từ SQS Standard Queue và bật `ReportBatchItemFailures` trên Event Source Mapping, bảo đảm khi batch hỗn hợp có bản ghi lỗi:

- Bản ghi hợp lệ vẫn được xử lý (`processingCount = 1`) và xóa khỏi queue, không bị retry lại theo bản ghi lỗi.
- Chỉ `messageId` của bản ghi thất bại được báo trong `SQSBatchResponse.batchItemFailures` để SQS retry và chuyển sang DLQ sau `maxReceiveCount = 5`.
- Toàn bộ batch lỗi ném `FullBatchFailureError`, không báo thành công giả.

## Thiết kế triển khai trên Consumer Improved

- **Thư viện:** `@aws-lambda-powertools/batch` `2.37.0` (đồng bộ với `@aws-lambda-powertools/idempotency` và `@aws-lambda-powertools/logger` `2.37.0`, pin qua `package-lock.json`).
- **Bộ xử lý:** `BatchProcessor(EventType.SQS)` khởi tạo qua `createBatchProcessor()` trong `src/config/powertools.ts` và tái sử dụng ngoài handler.
- **Điều phối từng record:** `processPartialResponse(event, recordHandler, processor, { context, processInParallel: false, throwOnFullBatchFailure: true })`:
  - `processInParallel: false`: xử lý tuần tự để tránh tranh chấp khóa Idempotency nội batch khi có `orderId` trùng lặp; khi một record lỗi, processor ghi nhận lỗi record đó và tiếp tục các record còn lại.
  - `throwOnFullBatchFailure: true`: khi mọi record trong batch đều thất bại, ném `FullBatchFailureError` để Lambda ghi nhận invocation lỗi và SQS retry cả batch.
- **Idempotency, bảo vệ dữ liệu lỗi và Correlation:** `makeIdempotent` + `repository.saveOnce` (conditional write) bọc riêng từng record; log JSON ghi `orderId`, `messageId`, `runId`, `attempt`, `requestId`, `batchSize`, `outcome`, `errorType` nằm trong danh sách an toàn; không log payload gốc hay `existingRecord`, không dùng `sleep` hoặc retry lồng.

## Khác biệt Retry/Backoff và phân biệt Timeout

- **Retry/Backoff khi bật `ReportBatchItemFailures`:** Hành vi retry/backoff tự nhiên của SQS Event Source Mapping thay đổi so với chế độ lỗi toàn batch (W3-03), vì invocation thành công một phần không được tính là invocation lỗi. Số liệu khoảng cách giữa các lần nhận là giá trị quan sát thực tế, không phải lịch backoff cố định và không suy diễn `exactly-once`.
- **Phân biệt Timeout mô phỏng và Timeout AWS thật:** `TimeoutError` chỉ được kiểm chứng bằng **unit test mô phỏng cục bộ** (`tests/unit/consumer.handler.test.cjs`), **không** tuyên bố kiểm thử Lambda runtime timeout 10s thực tế trên AWS đã PASS. Trong thực tế AWS, nếu Lambda vượt quá `Timeout = 10s` trước khi trả `SQSBatchResponse`, toàn bộ batch quay lại queue sau `VisibilityTimeout` và các record đã ghi trước đó được bảo vệ bởi Powertools Idempotency + conditional write.

## Kết quả thực nghiệm trên AWS Learner Lab (20/12/2026)

- **Môi trường:** Account `507796976785`, Region `us-east-1`, commit thực nghiệm `047ba7fbba053fa89c132bd19621588e458693dd`, Consumer `CodeSHA256`: `zMQUOU4fEwFgw/qM7aaqJXjmsBv3Ue98VqwG4r3JeGA=`.
- **Triển khai & cấu hình:** Deploy Consumer Improved thành công ([deploy-consumer](../../evidence/week-03/W3-05/W3-05-deploy-consumer_logs.txt)) và bật `FunctionResponseTypes = ["ReportBatchItemFailures"]` trên Event Source Mapping `102e1ffb-a393-4298-a876-27c6c3d2f155` ([partial-batch-config](../../evidence/week-03/W3-05/W3-05-partial-batch-config_logs.txt)).

### 1. TC12 — Mixed Batch (Attempt 01 & Attempt 02)

- **Attempt 01 (`W305-20261220012601`) — Split batch, không giả mạo PASS:** Với `MaximumBatchingWindowInSeconds = 0`, SQS Standard tách 3 record (`OK1`, `FAULT`, `OK2`) sang 3 invocation riêng (`batchSize = 1`). Verifier dừng và từ chối kết luận PASS ([TC12 attempt01](../../evidence/week-03/W3-05/W3-05-TC12_logs.txt)); message `FAULT` sau đó được tắt lỗi và phục hồi sạch qua native SQS redrive ([attempt01-recovery](../../evidence/week-03/W3-05/W3-05-attempt01-recovery_logs.txt)).
- **Attempt 02 (`W305-20261220020644`) — PASS với mixed invocation thực tế:** Điều chỉnh tạm thời `MaximumBatchingWindowInSeconds = 10` và `VisibilityTimeout = 70s` (`>= 6 * 10 + 10`) và cập nhật tiêu chí kiểm tra mixed invocation thực tế trong `scripts/test_partial_batch_tc12.py` (yêu cầu có ít nhất 1 record hợp lệ và record lỗi trong cùng invocation với `batchSize >= 2`, không ép cả 3 record phải nằm chung 1 invocation).
  - CloudWatch chứng minh mixed invocation thực tế (`requestId: b0c0457b-95f3-5422-849d-26daab52f0c1`, `batchSize = 2`) gồm `OK1` (`SUCCESS`, `attempt = 1`, `processingCount = 1`, `totalAmount = 300000`) và `FAULT` (`FAILED`, `SimulatedPersistentError`, `attempt = 1`), còn `OK2` chạy ở invocation riêng (`batchSize = 1`, `processingCount = 1`, `totalAmount = 200000`).
  - `OK1` và `OK2` không bị retry; chỉ `FAULT` retry đủ `attempt = 1..5` (khoảng cách quan sát `68.853s`, `69.839s`, `60.981s`, `79.043s`), không ghi vào `Orders`, và chuyển đúng vào DLQ ([attempt02-mixed-batch-verification](../../evidence/week-03/W3-05/W3-05-attempt02-mixed-batch-verification_logs.txt)).
  - Tắt fault injection và chạy native SQS redrive (`Status = COMPLETED`, `Moved = 1`): `FAULT` phục hồi với `processingCount = 1`, `totalAmount = 300000`, `status = PROCESSED`, Source Queue và DLQ đều rỗng ([attempt02-redrive](../../evidence/week-03/W3-05/W3-05-attempt02-redrive_logs.txt), [attempt02-recovery](../../evidence/week-03/W3-05/W3-05-attempt02-recovery_logs.txt)).

### 2. All-Batch Failure, phân tích lỗi payload và Corrected Replay

- **All-batch failure (`W305-20261220025950-ALLFAIL`):** Direct invoke Lambda với 3 record JSON lỗi (`{invalid-json`) trả `FunctionError: Unhandled` và `FullBatchFailureError`; `recordErrors` chỉ chứa `"Order processing failed."`, không lộ payload hay dữ liệu nhạy cảm ([all-batch-failure](../../evidence/week-03/W3-05/W3-05-all-batch-failure_logs.txt)).
- **Thử nghiệm 3 message SQS với payload không hợp lệ (`W305-20261220030214-FAULT`):** 3 message gửi trực tiếp vào SQS thiếu hai trường bắt buộc `schemaVersion` và `submittedAt` nên `isValidOrderEvent` từ chối **trước khi `injectTestFault` được thực thi**. Cả 3 message đi vào DLQ ([allfail-dlq-verified](../../evidence/week-03/W3-05/W3-05-allfail-dlq-verified_logs.txt)). Native SQS redrive đã chuyển 3 message thành công về Source Queue ([allfail-redrive](../../evidence/week-03/W3-05/W3-05-allfail-redrive_logs.txt)), nhưng xử lý nghiệp vụ tiếp tục thất bại do bản thân payload vẫn sai hợp đồng ([allfail-recovery-failed](../../evidence/week-03/W3-05/W3-05-allfail-recovery-failed_logs.txt)).
- **Cleanup có kiểm soát:** Đã xác minh đúng 3 message test thiếu `schemaVersion`/`submittedAt` trong DLQ và xóa từng message theo `ReceiptHandle`, **không** dùng `PurgeQueue` ([invalid-payload-cleanup](../../evidence/week-03/W3-05/W3-05-allfail-invalid-payload-cleanup_logs.txt)).
- **Corrected Replay qua API Gateway (phân biệt rõ với Native SQS Redrive):** Gửi lại 3 yêu cầu hợp lệ cùng `orderId = W305-20261220030214-FAULT` qua API Gateway để kiểm chứng phục hồi sau khi sửa payload (**không** coi đây là native redrive): nhận 3 HTTP `202` ([corrected-replay](../../evidence/week-03/W3-05/W3-05-allfail-corrected-replay_logs.txt)); kết quả 3/3 message `SUCCESS`, 2/2 xung đột `IdempotencyAlreadyInProgressError` tự phục hồi ở `attempt = 2`, 1 lần `EXECUTED`, `processingCount = 1`, `totalAmount = 300000`, `status = PROCESSED` ([corrected-replay-verification](../../evidence/week-03/W3-05/W3-05-allfail-corrected-replay-verification_logs.txt)).
- **Giữ nguyên minh chứng lỗi/FAIL ban đầu:** Các log verifier báo FAIL do assertion sai và log nghiệm thu lại đều được lưu giữ nguyên bản, không xóa hoặc chỉnh sửa ([attempt02-TC12-failed](../../evidence/week-03/W3-05/W3-05-attempt02-TC12-failed_logs.txt), [allfail-retry-verification-failed](../../evidence/week-03/W3-05/W3-05-allfail-retry-verification-failed_logs.txt), [corrected-replay-verification-failed](../../evidence/week-03/W3-05/W3-05-allfail-corrected-replay-verification-failed_logs.txt)).

### 3. Khôi phục cấu hình và Final Verification

- Đã khôi phục cấu hình về chuẩn ([restore-config](../../evidence/week-03/W3-05/W3-05-restore-config_logs.txt)) và nghiệm thu cuối phiên PASS ([final-verification](../../evidence/week-03/W3-05/W3-05-final-verification_logs.txt)):
  - Lambda Consumer `Active`, `Timeout = 10s`, `Fault mode: off`.
  - Event Source Mapping `Disabled`, `BatchSize = 5`, `MaximumBatchingWindowInSeconds = 0`, `FunctionResponseTypes = ["ReportBatchItemFailures"]`, `MaximumConcurrency = 5`.
  - Source Queue và DLQ có `VisibilityTimeout = 60s` và đều rỗng (`0/0/0`).
  - Ngân sách Learner Lab hiển thị `$0/$50` cuối phiên (`50-w3-05-final-budget.png`); không khẳng định chi phí thực tế bằng 0 nếu số liệu billing chưa cập nhật.

## Đối chiếu tiêu chí nghiệm thu Issue #22 và hạn chế còn lại

- **Đạt:** Tích hợp `@aws-lambda-powertools/batch@2.37.0` + `package-lock.json`, bật `ReportBatchItemFailures`, trả đúng `messageId` lỗi, xác minh mixed batch AWS thực nhận (`attempt02`), không báo thành công giả khi toàn batch lỗi (`FullBatchFailureError`), khôi phục cấu hình và giữ nguyên toàn bộ minh chứng thật + regression tests trong CI.
- **Hạn chế còn lại:**
  1. `TimeoutError` mới chỉ kiểm chứng bằng unit test mô phỏng local; chưa thực hiện kiểm thử Lambda runtime timeout 10s thật trên AWS.
  2. Trong `attempt02`, mixed invocation thực tế gom 2/3 record (`OK1` + `FAULT`) với `MaximumBatchingWindowInSeconds = 10` tạm thời; SQS Standard không đảm bảo gom cố định toàn bộ 3 record vào một batch khi `MaximumBatchingWindowInSeconds = 0`.
  3. Ngân sách hiển thị `$0/$50` tại thời điểm chụp ảnh cuối phiên không thay thế báo cáo Cost Explorer cuối kỳ (W4-03).

## Tham khảo

- [AWS Lambda Powertools TypeScript — Batch Processing](https://docs.aws.amazon.com/powertools/typescript/latest/features/batch/)
- [Reporting batch item failures for Amazon SQS](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html#services-sqs-batchfailurereporting)
