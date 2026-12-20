# W3-07 — Thu thập chỉ số tùy chỉnh (Powertools Metrics)

## Cấu hình Metrics (CloudWatch EMF)

- **Thư viện:** `@aws-lambda-powertools/metrics` phiên bản `2.37.0` (đồng bộ với `idempotency`, `logger`, `batch`, cố định qua `package-lock.json`).
- **Namespace:** `OrderProcessing`
- **Dimension duy nhất:** `service = "order-processing"` (không sử dụng `orderId`, `messageId`, `requestId`, `runId`, `timestamp` hay thông điệp lỗi làm metric dimension để tránh cardinality cao).
- **Quản lý vòng đời:** Instance `Metrics` được khởi tạo ngoài handler (`createMetrics()` trong `src/config/powertools.ts`) và flush cuối mỗi invocation (kể cả khi ném `FullBatchFailureError`) để tránh rò buffer giữa warm invocations. Mọi thao tác ghi/flush metric được bọc an toàn để không nuốt hoặc thay đổi lỗi nghiệp vụ.

## Định nghĩa các chỉ số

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

## Kịch bản kỳ vọng TC14 (`scripts/test_metrics_tc14.py`)

Workload gồm **10 messages / 7 unique orders**, tất cả đều tuân thủ `schemaVersion = 1` và `submittedAt`:

1. Wave 1: 6 đơn hợp lệ (`OK1`–`OK6`) và 1 đơn transient (`W307-yyyyMMddHHmmss-FAULT`, lỗi ở lượt 1–2, thành công ở lượt 3).
2. Chờ cả 7 đơn hoàn tất trong DynamoDB và queue rỗng, rồi gửi Wave 2 gồm 3 duplicate của `OK1`.

Giá trị kỳ vọng khi không có redelivery ngoài dự kiến:

| Metric | Kỳ vọng |
|---|---:|
| `OrdersReceived` | `12` (6 OK + 3 attempt FAULT + 3 duplicate) |
| `OrdersProcessed` | `7` |
| `DuplicateOrders` | `3` |
| `OrderErrors` | `2` |
| `OrderRetries` | `2` (attempt 2 và 3 của FAULT) |
| `OrderConflicts` | `0` |
| `ProcessingDuration` | `SampleCount = 12` |

## Hạn chế và trạng thái kiểm chứng

- **SQS Standard at-least-once delivery:** Có thể phát sinh redelivery ngoài dự kiến làm tăng `OrdersReceived`, `OrderRetries` hoặc `DuplicateOrders` thực tế so với baseline lý tưởng; khi đối chiếu phải kiểm tra tính nhất quán giữa structured logs, EMF và CloudWatch Metrics thay vì ép số liệu giả.
- **Độ trễ ingestion của CloudWatch:** CloudWatch Metrics trích xuất bất đồng bộ từ log EMF; `verify` dùng bounded polling và **không** coi việc thiếu datapoint là số `0`.
- **Trạng thái AWS:** **Chưa chạy TC14 trên AWS Learner Lab.** Hiện mới hoàn thành mã nguồn, unit tests (`tests/unit/metrics.test.cjs`), script `scripts/test_metrics_tc14.py` và mock regression tests (`tests/test_metrics_tc14.py`).
