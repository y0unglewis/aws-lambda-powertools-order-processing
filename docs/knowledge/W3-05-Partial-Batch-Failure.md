# W3-05 — Xử lý lỗi từng phần của Batch (Partial Batch Failure)

## Mục tiêu

Triển khai mẫu **Partial Batch Failure** bằng `@aws-lambda-powertools/batch` (`2.37.0`) cho Lambda Consumer đọc từ SQS Standard Queue, đảm bảo khi một batch hỗn hợp có bản ghi lỗi:

- Các bản ghi hợp lệ vẫn được xử lý bình thường và xóa khỏi queue (không bị retry lại cả batch).
- Chỉ `messageId` của các bản ghi thất bại được trả về trong `SQSBatchResponse.batchItemFailures` để SQS giao lại và chuyển sang DLQ khi vượt `maxReceiveCount = 5`.
- Toàn bộ batch lỗi **không** bị báo thành công giả.

## Thiết kế triển khai trên Consumer Improved

- **Thư viện:** `@aws-lambda-powertools/batch` phiên bản `2.37.0` (đồng bộ với `@aws-lambda-powertools/idempotency` và `@aws-lambda-powertools/logger` `2.37.0`).
- **Bộ xử lý:** `BatchProcessor(EventType.SQS)` khởi tạo qua `createBatchProcessor()` trong `src/config/powertools.ts` và tái sử dụng ngoài handler.
- **Điều phối từng record:** `processPartialResponse(event, recordHandler, processor, { context, processInParallel: false, throwOnFullBatchFailure: true })`:
  - `processInParallel: false`: xử lý tuần tự từng record trong batch (với `BatchSize = 5`) để tránh tranh chấp khóa Idempotency nội batch khi SQS Standard giao trùng cùng `orderId` trong cùng một batch. Khi một record lỗi, `BatchProcessor` ghi nhận lỗi cho record đó và tiếp tục xử lý các record kế tiếp.
  - `throwOnFullBatchFailure: true`: khi **mọi record** trong batch đều thất bại, Powertools ném `FullBatchFailureError` thay vì trả kết quả thành công giả; AWS Lambda ghi nhận invocation lỗi và SQS thử lại toàn bộ batch.
- **Idempotency và Conditional Write từng record:** `makeIdempotent` tiếp tục bọc riêng thao tác xử lý từng đơn (`repository.saveOnce(order)`), không bọc cả batch handler.
- **Bảo vệ dữ liệu lỗi và Structured Logging:**
  - Mỗi record giữ correlation đầy đủ gồm `orderId`, `messageId`, `runId`, `attempt`, `requestId` (`context.awsRequestId`) và `batchSize` (`event.Records.length`).
  - Lỗi gốc được quy đổi sang `errorType` nằm trong danh sách cho phép; chỉ ném lại `new Error("Order processing failed.")` không mang `cause`, `existingRecord` hay payload nhạy cảm.
  - Không dùng `sleep` hoặc vòng lặp retry lồng trong nghiệp vụ.

## Khác biệt hành vi Retry/Backoff khi bật `ReportBatchItemFailures`

Theo tài liệu AWS Lambda/SQS, khi bật `FunctionResponseTypes = ["ReportBatchItemFailures"]` trên Event Source Mapping, hành vi thử lại/backoff tự nhiên của SQS Event Source Mapping khác với chế độ thất bại toàn batch (vì invocation có một phần thành công được xem là invocation không lỗi và chỉ các `itemIdentifier` báo lỗi mới quay lại queue sau `VisibilityTimeout`). Do đó:

- Số liệu đo retry/backoff ở W3-03 (`ReportBatchItemFailures` tắt) được tách riêng với thí nghiệm W3-05 (`ReportBatchItemFailures` bật).
- Không suy diễn lịch backoff cố định hay tuyên bố `exactly-once` toàn hệ thống từ kết quả TC12.

## Phân biệt Timeout mô phỏng và Timeout AWS thật

- **Timeout mô phỏng (unit test cục bộ):** Mô phỏng `repository.save` ném `TimeoutError` trong `tests/unit/consumer.handler.test.cjs` để xác minh logger ghi `errorType = TimeoutError` an toàn, không lộ dữ liệu nhạy cảm, record lỗi được đưa vào `batchItemFailures` (mixed batch) hoặc ném `FullBatchFailureError` (all-failure).
- **Timeout AWS thật:** Nếu Lambda vượt quá `Timeout = 10s` trên AWS, runtime dừng đột ngột trước khi trả `SQSBatchResponse`. Khi đó **toàn bộ batch** không được xóa khỏi SQS và sẽ quay lại queue sau `VisibilityTimeout = 60s`; các record đã ghi trước khi timeout được bảo vệ chống lặp side effect nhờ Powertools Idempotency và DynamoDB Conditional Write (`saveOnce`). Trong phạm vi W3-05 không chèn `sleep` nhân tạo vào mã nghiệp vụ để ép timeout thật.

## Thiết kế kiểm thử TC12 trên AWS

### Kịch bản chính — Mixed Batch (`scripts/test_partial_batch_tc12.py`)

1. **Cấu hình trước khi chạy:**
   - Deploy Lambda Consumer mới có `@aws-lambda-powertools/batch`.
   - Bật `FunctionResponseTypes = ["ReportBatchItemFailures"]` trên Event Source Mapping `102e1ffb-a393-4298-a876-27c6c3d2f155` (giữ `BatchSize = 5`, `MaximumBatchingWindowInSeconds = 0`, `MaximumConcurrency = 5`).
   - Đặt `ORDER_TEST_FAULT_MODE=persistent` và `ORDER_TEST_FAULT_ORDER_ID=<RUN_ID>-FAULT` trên Lambda Consumer.
2. **Preflight chỉ đọc (`--phase all`, không có `--apply`):**
   - Kiểm tra Account ID, Region, tags (`Project`, `Owner`), `LabRole`, `CodeSha256`, encryption, `RedrivePolicy` (`maxReceiveCount = 5`), `VisibilityTimeout >= 6 * Timeout + BatchingWindow`, concurrency (Consumer `5`, API `2`), `ReportBatchItemFailures` đã bật, bảng `Orders` chưa có 3 đơn thử nghiệm, Source Queue và DLQ đều rỗng.
3. **Gửi batch hỗn hợp (`--apply`):**
   - Gửi đồng thời 3 message trong một lời gọi `sqs:SendMessageBatch`:
     - `<RUN_ID>-OK1`: đơn hợp lệ (`quantity=2`, `unitPrice=150000`, `totalAmount=300000`).
     - `<RUN_ID>-FAULT`: đơn lỗi `persistent` khớp `ORDER_TEST_FAULT_ORDER_ID`.
     - `<RUN_ID>-OK2`: đơn hợp lệ đặt sau đơn lỗi (`quantity=1`, `unitPrice=200000`, `totalAmount=200000`).
   - Trường hợp SQS Standard chia nhỏ batch khi mapping đang bật, script hỗ trợ quy trình 2 pha không tự sửa AWS: tắt mapping thủ công → `--phase enqueue --apply --state-file <path>` → chờ vài giây và bật lại mapping thủ công → `--phase verify --apply --state-file <path>`.
4. **Tiêu chí nghiệm thu TC12:**
   - **Bằng chứng cùng một Lambda invocation:** CloudWatch Logs phải chứng minh cả 3 record (`OK1`, `FAULT`, `OK2`) ở `attempt = 1` đều có **cùng một `requestId`** và `batchSize >= 3`. Nếu các record bị chia sang nhiều `requestId` khác nhau hoặc `batchSize < 3`, script **từ chối kết luận PASS**.
   - **Chỉ record lỗi được retry:** `OK1` và `OK2` chỉ xuất hiện ở `attempt = 1` (`EXECUTED` và `SUCCESS`, `processingCount = 1`), không có `attempt >= 2` và không có `FAILED`. Riêng `FAULT` thất bại `SimulatedPersistentError` đủ `attempt = 1..5` theo `maxReceiveCount = 5` và không có `EXECUTED`/`SUCCESS`.
   - **Đối chiếu DynamoDB và SQS/DLQ:** `Orders` có `OK1` (`processingCount=1`, `totalAmount=300000`, `PROCESSED`), `OK2` (`processingCount=1`, `totalAmount=200000`, `PROCESSED`) và không có `FAULT`. Source Queue rỗng (`0/0/0`), DLQ có đúng 1 message khớp `FAULT` và `MessageId` đã gửi *(lưu ý: bước xác minh message trong DLQ cuối TC12 dùng `ReceiveMessage(VisibilityTimeout=0)` sẽ làm tăng `ApproximateReceiveCount` trên DLQ; bước preflight TC12 không gọi `ReceiveMessage`)*.

### Kế hoạch bổ sung cho All-Failure và xử lý sau TC12

- **All-failure:** Được kiểm chứng tự động ở unit test (`FullBatchFailureError` khi toàn bộ record lỗi). Nếu muốn kiểm chứng thêm trên AWS trong cùng phiên, có thể gửi 1 message lỗi `persistent` riêng (không kèm record hợp lệ) và xác minh CloudWatch ghi invocation error (không phải success giả) rồi message đi vào DLQ sau 5 lần nhận.
- **Khôi phục an toàn sau TC12:**
  1. Tắt fault injection: đặt `ORDER_TEST_FAULT_MODE=off` và xóa `ORDER_TEST_FAULT_ORDER_ID`.
  2. Xử lý 1 message lỗi `FAULT` đang nằm trong DLQ có kiểm soát (ví dụ native redrive sau khi xác minh phạm vi DLQ chỉ có đúng 1 message của `<RUN_ID>-FAULT` để xác nhận phục hồi sạch, hoặc xóa đúng 1 message thử nghiệm theo `ReceiptHandle` sau khi đã lưu đủ minh chứng — không dùng `PurgeQueue`).
  3. Vô hiệu hóa Event Source Mapping (`Disabled`) cuối phiên và kiểm tra Source Queue, DLQ đều rỗng (`0/0/0`).

## Phạm vi kiểm chứng hiện tại

- Mã nguồn Consumer, unit tests (`tests/unit/`) và regression tests mock cho script (`tests/test_partial_batch_tc12.py`) đã được kiểm tra cục bộ không dùng AWS credentials.
- Thực nghiệm AWS thật (deploy Consumer mới, bật `ReportBatchItemFailures` và chạy TC12) chưa được thực hiện trong bước chuẩn bị mã nguồn này.

## Tham khảo

- [AWS Lambda Powertools TypeScript — Batch Processing](https://docs.aws.amazon.com/powertools/typescript/latest/features/batch/)
- [Reporting batch item failures for Amazon SQS](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html#services-sqs-batchfailurereporting)
