# W3-07 — Thu thập chỉ số tùy chỉnh (Powertools Metrics)

## Mục tiêu

Tích hợp `@aws-lambda-powertools/metrics` (`2.37.0`) vào Lambda Consumer Improved để phát hành chỉ số tùy chỉnh qua CloudWatch Embedded Metric Format (EMF), dùng một dimension hữu hạn duy nhất (`service = "order-processing"`), phân biệt chính xác ghi mới, duplicate (Idempotency cache hit và conditional-write fallback), retry, lỗi và payload conflict, và kiểm chứng thực tế trên AWS Learner Lab qua kịch bản **TC14**.

## Thiết kế triển khai trên Consumer Improved

- **Thư viện:** `@aws-lambda-powertools/metrics` `2.37.0` (đồng bộ với `idempotency`, `logger`, `batch`, cố định qua `package-lock.json`).
- **Namespace:** `OrderProcessing`.
- **Dimension duy nhất:** `service = "order-processing"`; không sử dụng `orderId`, `messageId`, `requestId`, `runId`, `timestamp` hay thông điệp lỗi làm metric dimension để tránh cardinality cao.
- **Quản lý vòng đời:** Instance `Metrics` được khởi tạo ngoài handler (`createMetrics()` trong `src/config/powertools.ts`) và flush cuối mỗi invocation trong khối `finally` (kể cả khi ném `FullBatchFailureError`) để tránh rò buffer giữa warm invocations. Mọi thao tác ghi/flush metric được bọc an toàn để không nuốt hoặc thay đổi lỗi nghiệp vụ.

### Định nghĩa các chỉ số

| Metric | Đơn vị | Định nghĩa |
|---|---|---|
| `OrdersReceived` | `Count` | Tăng `1` cho mỗi record attempt Consumer nhận xử lý. |
| `OrdersProcessed` | `Count` | Tăng `1` khi đơn hàng thực sự được ghi mới (`PutCommand` thành công) vào DynamoDB Orders (`created = true`). |
| `DuplicateOrders` | `Count` | Tăng `1` khi record thành công nhưng không ghi mới (`created = false`), bao gồm cả Idempotency cache hit và conditional-write fallback. |
| `OrderErrors` | `Count` | Tăng `1` cho mỗi record attempt thất bại. |
| `OrderRetries` | `Count` | Tăng `1` khi record có `ApproximateReceiveCount > 1`. |
| `OrderConflicts` | `Count` | Tăng `1` khi xảy ra lỗi cùng `orderId` nhưng khác payload (`IdempotencyValidationError` hoặc `OrderPayloadConflictError`). |
| `ProcessingDuration` | `Milliseconds` | Thời gian xử lý từng record (chỉ ghi giá trị hữu hạn và không âm). |

### Phân biệt ghi mới, duplicate và conflict

- Không dùng `processingCount = 1` làm dấu hiệu ghi mới (vì bản ghi cũ trong bảng Orders vẫn giữ `processingCount = 1`).
- Không suy diễn log `EXECUTED` luôn là ghi mới (vì conditional-write fallback vẫn đi vào callback idempotent).
- `OrderRepository.saveOnceWithOutcome()` trả `{ order, created }`; `createIdempotentOrderProcessor()` dùng cờ theo từng lượt gọi (`markCreated`) thay vì đọc cờ từ kết quả cache của Powertools Idempotency.

## Kết quả thực nghiệm trên AWS Learner Lab (20/12/2026)

- **Môi trường:** Account `507796976785`, Region `us-east-1`, Run ID `W307-20261220133509`, Git SHA `a4cdbc6980d587aca02f58906de1eb8bf96b1f87`, Consumer ZIP SHA256 Base64 `E5vAYjy521dB+85th5pxgB0tswSX4xJ9ujPXIuuD14I=`.

### 1. Preflight và triển khai Consumer Improved

- **Preflight chỉ đọc PASS:** Xác minh Account, Region, ownership tags, `LabRole`, encryption, concurrency, Event Source Mapping (`102e1ffb-a393-4298-a876-27c6c3d2f155`, `Disabled`, `BatchSize = 5`), `FaultMode = off`, queue/DLQ rỗng và hash artifact ZIP local khớp `E5vAYjy521dB+85th5pxgB0tswSX4xJ9ujPXIuuD14I=` ([preflight log](../../evidence/week-03/W3-07/W3-07-preflight_logs.txt), [ảnh preflight](../../evidence/week-03/W3-07/02-w3-07-preflight.png)).
- **Deploy PASS:** Cập nhật `lambda-powertools-baseline-consumer` khi mapping `Disabled`, xác minh `CodeSha256` sau triển khai khớp `E5vAYjy521dB+85th5pxgB0tswSX4xJ9ujPXIuuD14I=` ([deploy log](../../evidence/week-03/W3-07/W3-07-deploy_logs.txt), [ảnh deploy](../../evidence/week-03/W3-07/03-w3-07-consumer-deployed.png)).

### 2. TC14 — Workload và đối chiếu chỉ số thực tế

- **Workload (`W307-20261220133509`):** Gồm **10 messages / 7 unique orders** tuân thủ `schemaVersion = 1` và `submittedAt` ([run log](../../evidence/week-03/W3-07/W3-07-TC14-run_logs.txt), [ảnh workload](../../evidence/week-03/W3-07/04-w3-07-tc14-workload.png)):
  - Wave 1: 6 đơn hợp lệ (`W307-20261220133509-OK1` đến `OK6`) và 1 đơn lỗi tạm thời (`W307-20261220133509-FAULT`, lỗi ở lượt 1–2, thành công ở lượt 3).
  - Sau khi cả 7 đơn hoàn tất trong DynamoDB và queue rỗng, gửi Wave 2 gồm 3 duplicate của `W307-20261220133509-OK1`.
- **Verification PASS** ([verify log](../../evidence/week-03/W3-07/W3-07-TC14-verification_logs.txt), [ảnh verify](../../evidence/week-03/W3-07/05-w3-07-tc14-verification.png)):
  - DynamoDB Orders: cả 7 đơn duy nhất có `processingCount = 1`, `totalAmount = 300000`, `status = PROCESSED`.
  - Source Queue và DLQ đều rỗng (`0/0/0`).
  - Đối chiếu số liệu thực tế trong time window của run:

| Metric | Kỳ vọng | Structured logs | EMF totals | CloudWatch (`OrderProcessing`, `service=order-processing`) |
|---|---:|---:|---:|---:|
| `OrdersReceived` | `12` | `12` | `12` | `12.0` |
| `OrdersProcessed` | `7` | `7` | `7` | `7.0` |
| `DuplicateOrders` | `3` | `3` | `3` | `3.0` |
| `OrderErrors` | `2` | `2` | `2` | `2.0` |
| `OrderRetries` | `2` | `2` | `2` | `2.0` |
| `OrderConflicts` | `0` | `0` | `0` | `null` (không có datapoint) |
| `ProcessingDuration` | `SampleCount = 12` | — | `12` mẫu | `SampleCount = 12.0`, `AverageMs = 338.1517300833347` |

- `OrderConflicts` trả `null` trên CloudWatch do không phát sinh xung đột payload nào trong TC14 nên không có datapoint; không quy đổi giả thiếu datapoint thành `0`.
- Minh chứng CloudWatch Console: [danh sách custom metrics](../../evidence/week-03/W3-07/06-w3-07-custom-metrics.png), [biểu đồ count metrics](../../evidence/week-03/W3-07/07-w3-07-count-metrics.png), [biểu đồ ProcessingDuration](../../evidence/week-03/W3-07/08-w3-07-processing-duration.png).

### 3. Khôi phục cấu hình và Final Verification

- **Cleanup PASS:** Tắt fault injection (`ORDER_TEST_FAULT_MODE = off`, xóa `ORDER_TEST_FAULT_ORDER_ID`), vô hiệu hóa Event Source Mapping (`Disabled`), Source Queue và DLQ đều rỗng (`0/0/0`), không purge queue hoặc xóa tài nguyên ([final verification log](../../evidence/week-03/W3-07/W3-07-final-verification_logs.txt), [ảnh final verification](../../evidence/week-03/W3-07/09-w3-07-final-verification.png)).
- **Ngân sách Learner Lab:** Đầu phiên và cuối phiên đều hiển thị `$0/$50` ([budget đầu phiên](../../evidence/week-03/W3-07/01-w3-07-lab-budget.png), [budget cuối phiên](../../evidence/week-03/W3-07/10-w3-07-final-budget.png)); không khẳng định chi phí thực tế bằng `0` nếu số liệu billing chưa cập nhật.

## Đối chiếu tiêu chí nghiệm thu Issue #24 và hạn chế còn lại

- **Đạt:** Tích hợp `@aws-lambda-powertools/metrics@2.37.0` + `package-lock.json`, namespace `OrderProcessing`, dimension hữu hạn `service = "order-processing"`, flush cuối invocation kể cả khi lỗi toàn batch, định nghĩa đầy đủ 7 metric, unit tests local (`92/92` PASS), mock regression tests trong CI và kiểm chứng TC14 thật trên AWS khớp `12/7/3/2/2/0` (logs/EMF) cùng `ProcessingDuration` (`SampleCount = 12`, `AverageMs = 338.1517300833347`).
- **Hạn chế còn lại:**
  1. `OrderConflicts` chỉ được kiểm chứng giá trị `> 0` qua unit tests local (`tests/unit/metrics.test.cjs`); trong TC14 trên AWS không có xung đột payload nên CloudWatch trả `null` (không có datapoint).
  2. SQS Standard có tính chất at-least-once delivery; ở các lần chạy khác có thể phát sinh redelivery ngoài dự kiến làm thay đổi `OrdersReceived`, `OrderRetries` hoặc `DuplicateOrders` so với baseline `12/7/3/2/2/0`.
  3. CloudWatch Metrics trích xuất bất đồng bộ từ log EMF nên luôn có độ trễ ingestion; khi kiểm tra phải dùng bounded polling và không coi thiếu datapoint là `0`.
  4. Ngân sách hiển thị `$0/$50` tại thời điểm chụp ảnh không thay thế báo cáo Cost Explorer cuối kỳ (W4-03).

## Tham khảo

- [AWS Lambda Powertools TypeScript — Metrics](https://docs.aws.amazon.com/powertools/typescript/latest/features/metrics/)
- [Amazon CloudWatch Embedded Metric Format Specification](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Embedded_Metric_Format_Specification.html)
