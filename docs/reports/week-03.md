# Báo cáo tiến độ tuần 3/4

**Đề tài:** Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools (Serverless)  
**Sinh viên:** Nguyễn Thị Như Ý — 24110070  
**Giảng viên hướng dẫn:** Huỳnh Xuân Phụng  
**Thời gian:** 19/12/2026–25/12/2026 (UTC+7); hạn báo cáo: 25/12/2026; số liệu cập nhật đến ngày 21/12/2026.  
**Repository:** https://github.com/y0unglewis/aws-lambda-powertools-order-processing

## 1. Mục tiêu và công việc đã thực hiện

**Mục tiêu tuần 3:** Hoàn thiện các mẫu độ tin cậy (Retry/Backoff, DLQ, Native SQS Redrive, Partial Batch Failure), quan sát (Custom Metrics qua CloudWatch EMF, Dashboard và Alarms), bảo mật và tự động hóa triển khai/dọn dẹp cho phiên bản **Improved** (ứng viên `v0.2.0-reliable`) trên AWS Learner Lab (`us-east-1`, tài khoản `507796976785`), đồng thời bảo toàn đầy đủ minh chứng thực nghiệm trung thực (kể cả các lần thử FAIL/split batch).

Trong tuần 3, em hoàn thiện toàn bộ 6 nhiệm vụ trọng tâm còn lại: giả lập lỗi có kiểm soát và retry/backoff tự nhiên (W3-03), DLQ và native SQS redrive (W3-04), Powertools Batch Processing và `ReportBatchItemFailures` (W3-05), Powertools Metrics qua CloudWatch EMF (W3-07), CloudWatch Dashboard và Alarms (W3-08), cùng bảo mật, tự động hóa triển khai/dọn dẹp và kiểm thử tích hợp nâng cao (W3-09). Cả 6 Pull Request (`#59`–`#64`) đã được hợp nhất vào nhánh `develop`. Các Issue `#20`, `#21`, `#22`, `#24`, `#25`, `#26` đã đóng trên GitHub. Riêng tiêu chí cố định phiên bản của W3-09 vẫn **PENDING**: `v0.2.0-reliable` là ứng viên phát hành, chưa tạo tag trên `main`.

| Nhiệm vụ | Công việc và kết quả | Minh chứng GitHub |
|---|---|---|
| W3-03 | Triển khai fault injection qua biến môi trường (`transient`/`persistent`), viết tài liệu và kiểm thử TC09 (3 lần nhận, khoảng cách `59,427s` và `60,612s`, `processingCount = 1`). | [Issue #20](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/20) · [PR #59](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/59) · [`9760db8`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/commit/9760db8e630cdefc90ce4ffb9cbbe6f70229b745) · [Tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/knowledge/W3-03-Retry-Backoff.md) · [Minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-03/) |
| W3-04 | Kiểm thử lỗi kéo dài vào DLQ sau `maxReceiveCount = 5` (TC10) và phục hồi bằng native SQS redrive (TC11, `Moved = 1`, `processingCount = 1`); gia cố script và thêm mock regression tests sau thực nghiệm. | [Issue #21](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/21) · [PR #60](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/60) · [`30923d7`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/commit/30923d74de82d2fa33f41138553d6c0b14b82a51) · [Tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/knowledge/W3-04-DLQ-Redrive.md) · [Minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-04/) |
| W3-05 | Tích hợp `@aws-lambda-powertools/batch@2.37.0` và `ReportBatchItemFailures`; TC12 attempt01 ghi nhận split batch, attempt02 PASS với mixed invocation thực tế; kiểm thử all-batch failure (`FullBatchFailureError`), cleanup 3 message sai hợp đồng (không purge) và corrected replay qua API Gateway. | [Issue #22](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/22) · [PR #61](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/61) · [`047ba7f`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/commit/047ba7fbba053fa89c132bd19621588e458693dd) · [Tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/knowledge/W3-05-Partial-Batch-Failure.md) · [Minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-05/) |
| W3-07 | Tích hợp `@aws-lambda-powertools/metrics@2.37.0` (namespace `OrderProcessing`, dimension `service=order-processing`); TC14 PASS (`10` messages, `7` unique orders, khớp `12/7/3/2/2/0` theo logs/EMF, `OrderConflicts = null` trên CloudWatch, `ProcessingDuration` `SampleCount = 12`, `Average ≈ 338,15 ms`). | [Issue #24](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/24) · [PR #62](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/62) · [`a4cdbc6`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/commit/a4cdbc6980d587aca02f58906de1eb8bf96b1f87) · [Tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/knowledge/W3-07-Metrics.md) · [Minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-07/) |
| W3-08 | Triển khai CloudWatch Dashboard (8 widgets) và 2 Alarms (`lambda-errors-alarm`, `dlq-messages-alarm`, không SNS/Actions); kiểm thử chuyển trạng thái `ALARM → OK` bằng lỗi `persistent` thật (không dùng `SetAlarmState`) và phục hồi bằng native SQS redrive. | [Issue #25](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/25) · [PR #63](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/63) · [`7e5d551`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/commit/7e5d551221375512fb0f93d0546c6daf39f3c794) · [Tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/knowledge/W3-08-Monitoring.md) · [Minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-08/) |
| W3-09 | Hoàn thiện `security-audit`, tự động hóa `migrate-logs`/`deploy`/`verify`/`cleanup`, cơ chế `post_write_crash` và xử lý 3 hotfix thực nghiệm; chạy TC05 (`strict` FAIL, `client-retry` PASS), TC08 (attempt01 verifier FAIL, attempt02 PASS controlled post-write exception), TC15 PASS, redeploy tại chỗ và full cleanup (`CLEANED`). | [Issue #26](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/26) · [PR #64](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/64) · [`dd81db9`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/commit/dd81db9908d4d5b6141e0d35cbbb1ec18abd5947)..[`58699ad`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/commit/58699ad6a7c21e202bcd7d9333a3ae352ad00b33) · [Tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/knowledge/W3-09-Security-Integration.md) · [Chỉ mục minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-03/W3-09/README.md) |

## 2. Triển khai hệ thống và kết quả kiểm thử

### 2.1. Kiến trúc và cấu hình phiên bản Improved (ứng viên `v0.2.0-reliable`)

Phiên bản Improved mở rộng kiến trúc tuần 2 mà không tạo thêm IAM Role/policy mới, không bật Function URL công khai và không dùng AWS X-Ray. Ghi chú: `v0.2.0-reliable` hiện mới là **ứng viên phát hành** — tag sẽ chỉ được tạo trên nhánh `main` sau khi hoàn tất quy trình release PR theo `CONTRIBUTING.md`.

| Thành phần | Cấu hình đã triển khai và kiểm chứng |
|---|---|
| Region / Tài khoản | `us-east-1` / `507796976785` (AWS Learner Lab) |
| Lambda API & Consumer | Runtime `nodejs22.x`, `256 MB`, timeout `10 giây`, dùng chung `LabRole`; reserved concurrency `API = 2`, `Consumer = 5` (tổng `7 <= 10`) |
| API Gateway | HTTP API, 3 routes (`GET /health`, `POST /orders`, `GET /orders/{orderId}`) dùng `AWS_IAM`, stage `$default` throttling `rate = 5.0`, `burst = 10` |
| SQS Source & DLQ | Standard queue, `VisibilityTimeout = 60s`, `maxReceiveCount = 5`, SSE-SQS; DLQ riêng theo dõi lỗi kéo dài |
| Event Source Mapping | `BatchSize = 5`, `MaximumBatchingWindowInSeconds = 0`, `MaximumConcurrency = 5`, `FunctionResponseTypes = ["ReportBatchItemFailures"]` |
| DynamoDB | `Orders` (`orderId`) và `Idempotency` (`id`, thuộc tính TTL `expiration`, thời hạn idempotency `expiresAfterSeconds = 86400` (24 giờ)), `PAY_PER_REQUEST`, mã hóa SSE, conditional write `attribute_not_exists(orderId)` |
| AWS Lambda Powertools | `idempotency`, `logger`, `batch`, `metrics` đồng bộ phiên bản `2.37.0` (`package-lock.json`); `processInParallel: false`, `throwOnFullBatchFailure: true` |
| Giám sát (W3-08) | Dashboard `lambda-powertools-order-processing-monitoring` (8 widgets), 2 Alarms (`Period = 60s`, `EvaluationPeriods = 1`, `DatapointsToAlarm = 1`, `TreatMissingData = notBreaching`, không SNS/Actions) |
| Fault injection (test-only) | Chỉ cấu hình qua biến môi trường Lambda (`ORDER_TEST_FAULT_MODE` mặc định `off`, `ORDER_TEST_FAULT_ORDER_ID` đúng mẫu `^W3\d{2}-\d{14}-FAULT$`), hỗ trợ `transient`, `persistent`, `post_write_crash` |

### 2.2. Kết quả kiểm thử thực tế trên AWS Learner Lab

| Kịch bản | Run ID | Git SHA | Kết quả | Quan sát chính |
|---|---|---|---|---|
| **TC09 — Retry & Backoff** (W3-03) | `W303-20261219143135` | `9760db8` | **PASS** | Cùng 1 message thất bại ở attempt 1–2, thành công ở attempt 3; khoảng cách `59,427s` và `60,612s`; `processingCount = 1`, `totalAmount = 300.000`, `PROCESSED`. |
| **TC10 — Persistent failure → DLQ** (W3-04) | `W304-20261219235920` | `30923d7` | **PASS** | 5 lần nhận lỗi liên tiếp (`59,438s`, `59,982s`, `60,085s`, `59,913s`), không ghi bảng `Orders`, message chuyển sang DLQ (`dlqReceiveCount = 6`). |
| **TC11 — Native SQS redrive** (W3-04) | `W304-20261219235920` | `30923d7` | **PASS** | Tắt fault, native SQS redrive `COMPLETED` (`Moved = 1`), `messageId` mới, `processingCount = 1`, `totalAmount = 300.000`, 2 queue rỗng. |
| **TC12 — Attempt01** (W3-05) | `W305-20261220012601` | `047ba7f` | **FAIL (split batch; chưa chứng minh mixed invocation)** | Với `MaximumBatchingWindowInSeconds = 0`, quan sát thấy 3 record được giao trong 3 invocation riêng (`batchSize = 1`); verifier chưa thể xác nhận Partial Batch Failure trong cùng invocation, sau đó phục hồi message lỗi. |
| **TC12 — Attempt02** (W3-05) | `W305-20261220020644` | `047ba7f` | **PASS** | Tạm đặt batching window `10s`, `VisibilityTimeout = 70s`; mixed invocation thật (`requestId = b0c0457b-...`, `batchSize = 2`: `OK1` + `FAULT`); chỉ `FAULT` retry `1..5` → DLQ → native redrive (`Moved = 1`, `processingCount = 1`). |
| **All-batch failure & Replay** (W3-05) | `W305-20261220025950` / `030214` | `047ba7f` | **PASS (phân biệt rõ)** | Direct invoke `{invalid-json` trả `FullBatchFailureError` đã sanitize; 3 SQS message thiếu `schemaVersion`/`submittedAt` bị từ chối trước fault injection → cleanup riêng 3 message (không `PurgeQueue`) → corrected replay qua API Gateway (`3` HTTP `202`, `2` `IdempotencyAlreadyInProgressError` phục hồi, `processingCount = 1`). |
| **TC14 — Powertools Metrics** (W3-07) | `W307-20261220133509` | `a4cdbc6` | **PASS** | `10` messages / `7` unique orders → `OrdersReceived = 12`, `OrdersProcessed = 7`, `DuplicateOrders = 3`, `OrderErrors = 2`, `OrderRetries = 2`, `OrderConflicts = 0` (logs/EMF) và `null` trên CloudWatch; `ProcessingDuration` `SampleCount = 12`, `Average = 338,1517300833347 ms`. |
| **Monitoring Alarm Test** (W3-08) | `W308-20261220153243` | `7e5d551` | **PASS** | Lỗi `persistent` thật (không dùng `SetAlarmState`) kích hoạt Lambda errors `ALARM 15:35:53Z → OK 15:45:53Z` và DLQ `ALARM 15:42:37Z → OK 15:54:37Z`; native redrive `COMPLETED` (`1/1`, `processingCount = 1`). |
| **TC05 — Attempt01 (strict)** (W3-09) | `W309-20261221024345` | `5e301ac` | **FAIL** | 10 POST đồng thời trả `2` HTTP `202` và `8` HTTP `503` do `API reservedConcurrency = 2`; `processingCount = 1`. Giữ nguyên kết quả FAIL lịch sử. |
| **TC05 — Attempt02 (`client-retry`)** (W3-09) | `W309-20261221025633` | `3e549ca` | **PASS (`client-retry`)** | `initialAccepted = 2/10 (20%)`, `finalAccepted = 10/10 (100%)`, `29` attempts, `19` retries, `10` distinct `SUCCESS`, `1` `executedCreated`, `processingCount = 1`, queues rỗng. |
| **TC08 — Attempt01** (W3-09) | `W309-20261221030258` | `3e549ca` | **VERIFY FAIL** | Verifier cũ chưa xử lý generic `FullBatchFailureError` envelope của Lambda `nodejs22.x`; CloudWatch ghi nhận `recordErrors` đã sanitize. Giữ nguyên FAIL. |
| **TC08 — Attempt02** (W3-09) | `W309-20261221032505` | `58699ad` | **PASS (post-write exception)** | Cùng `messageId`: `EXECUTED(created=true)` → `SimulatedPostWriteCrashError` → retry attempt 2 `EXECUTED(created=false)` → `SUCCESS`; `processingCount = 1`; conflict `nested_record_errors_verified` (`runtime_log`), `0` trường nhạy cảm bị rò. |
| **TC15 — Integration & Security** (W3-09) | `W309-20261221033144` | `58699ad` | **PASS** | Unsigned `GET /health` & `POST /orders` trả `403`; signed `200`/`400`/`202`/`404`/`200`/`202`; `processingCount = 1`; conflict đã sanitize; `7` EMF metrics; `security-audit` PASS (`findings = []`). |
| **Live HTTP `429` throttling** (W3-09) | — | — | **NOT_RUN** | Chỉ xác minh cấu hình stage throttling (`rate = 5.0`, `burst = 10`); không flood API trên Learner Lab. |
| **Fresh deploy từ stack trống** (W3-09) | — | — | **NOT_RUN** | Đã kiểm chứng in-place redeploy trên AWS và mock fresh deploy trong `tests/test_improved_aws.py`; chưa chạy fresh deploy thật từ trạng thái AWS trống sau cleanup. |
| **Lambda runtime timeout `10s`** (W3-05) | — | — | **NOT_RUN** | `TimeoutError` chỉ được mô phỏng bằng unit test local; chưa kiểm thử timeout runtime thật trên AWS. |
| **Hard runtime crash `SIGKILL`/`OOM`** (W3-09) | — | — | **NOT_RUN** | TC08 chỉ thực nghiệm controlled post-write exception (`SimulatedPostWriteCrashError`). |

Một số lưu ý kỹ thuật quan trọng khi diễn giải kết quả:

- **Retry và Backoff (W3-03, W3-04):** Các khoảng cách `~59,4–60,6 giây` là thời gian quan sát do SQS `VisibilityTimeout = 60s` và cơ chế retry/redelivery tự nhiên của SQS/Lambda, **không** phải kết quả đo được lịch exponential backoff cố định hay retry vòng lặp trong ứng dụng (Consumer không dùng `sleep` hoặc retry lồng).
- **Corrected replay vs Native redrive (W3-05):** Với 3 message SQS thiếu `schemaVersion`/`submittedAt`, native redrive chuyển message thành công nhưng vẫn lỗi validation; chỉ sau khi dọn 3 message sai và gửi lại payload hợp lệ qua API Gateway (`corrected replay`) thì đơn hàng mới xử lý thành công. Hai cơ chế này được phân biệt rõ ràng.
- **Phân biệt số lượng ở TC14 (W3-07):** `10` input messages (gồm `7` unique orders và `3` duplicate messages) tạo ra `12` record attempts (vì đơn `FAULT` lỗi `2` lần trước khi thành công ở lượt 3), nhưng chỉ có `7` lần ghi nghiệp vụ mới (`OrdersProcessed = 7`) và `3` duplicate thành công (`DuplicateOrders = 3`). `OrderConflicts = 0` trên logs/EMF, còn CloudWatch trả `null` do không có datapoint — không quy đổi thiếu datapoint thành số `0`.
- **Phân biệt `TC05 strict` và `client-retry`, `HTTP 503` và `HTTP 429` (W3-09):** Kết quả `client-retry PASS` **không** đồng nghĩa 10/10 yêu cầu được chấp nhận ngay lần gửi đầu (`initialAccepted = 2/10`). Lỗi `HTTP 503` trong TC05 phát sinh từ giới hạn `API reservedConcurrency = 2` (metric `AWS/Lambda Throttles`), **không** phải lỗi `HTTP 429` do API Gateway rate/burst throttling.
- **Phân biệt TC08 với hard crash (W3-09):** TC08 kiểm chứng **controlled post-write exception** (`SimulatedPostWriteCrashError` ngay sau khi ghi `Orders` trước khi hoàn tất bản ghi Idempotency), **không** phải hard runtime crash (`SIGKILL` hoặc `OOM`).

### 2.3. So sánh Baseline (`v0.1.0-baseline`) và Improved (ứng viên `v0.2.0-reliable`)

| Tiêu chí | Baseline (`v0.1.0-baseline`) | Improved (ứng viên `v0.2.0-reliable`) |
|---|---|---|
| Chống xử lý trùng (TC04) | `processingCount = 3` khi gửi trùng 3 lần | `processingCount = 1` (Powertools Idempotency + Conditional Write) |
| Xử lý lỗi & Retry (TC09) | Không có fault injection kiểm chứng retry có kiểm soát | `transient`/`persistent`/`post_write_crash` test-only; TC09 xác minh 3 lần nhận (`processingCount = 1`) |
| DLQ & Redrive (TC10–11) | Cấu hình `maxReceiveCount = 5` nhưng chưa nghiệm thu phục hồi | TC10 vào DLQ sau 5 lần nhận lỗi; TC11 native SQS redrive `COMPLETED` (`Moved = 1`, `processingCount = 1`) |
| Batch processing (TC12) | Lỗi 1 record làm thất bại cả batch | Powertools Batch + `ReportBatchItemFailures`; mixed invocation thật chỉ retry record lỗi |
| Crash sau ghi & Concurrent duplicate | Chưa kiểm thử | TC05 `client-retry` PASS (`1` side effect); TC08 controlled post-write exception PASS (`processingCount = 1`) |
| Quan sát (Observability) | Log cơ bản | Structured JSON Logger (sanitize lỗi), Metrics EMF (`OrderProcessing`), Dashboard 8 widgets & 2 Alarms (`ALARM → OK`) |
| Bảo mật & Tự động hóa | Script Baseline, chưa có `security-audit` & `secret-scan` | `security-audit` PASS (`findings = []`), `secret-scan` PASS, `migrate-logs`/in-place redeploy/full cleanup `CLEANED` |

**Kiểm thử local theo tiến độ Improved (không phải so sánh Baseline/Improved):** Cuối tuần 2: `61/61` unit tests (`8/8` suites). Cuối tuần 3: typecheck, ESLint, build, `100/100` Jest unit tests (`10/10` suites), `80/80` Python regression tests PASS. [CI của PR #65](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/50747839052).

Em **không** kết luận toàn hệ thống đạt `exactly-once`, cũng **không** suy ra mức tiết kiệm chi phí hay benchmark thông lượng/độ trễ từ các kịch bản kiểm thử chức năng này; phần so sánh quy mô `10/100` events, độ trễ `mean/P95` và đánh giá chi phí thuộc phạm vi tuần 4 (`W4-01`–`W4-03`).

## 3. Phân công và giờ công

Toàn bộ 6 nhiệm vụ tuần 3 do em (`y0unglewis`) trực tiếp thực hiện và xác nhận thời gian thực tế, với sự hỗ trợ của công cụ AI đã khai báo ở Mục 7. Thời gian chuẩn bị báo cáo tuần 3 hiện chưa được cộng vào nhật ký cho đến khi em xác nhận số phút thực tế.

| Nhiệm vụ | Issue | Phút thực tế |
|---|---:|---:|
| W3-03 | #20 | 180 |
| W3-04 | #21 | 70 |
| W3-05 | #22 | 190 |
| W3-07 | #24 | 60 |
| W3-08 | #25 | 120 |
| W3-09 | #26 | 180 |
| **Tổng tuần 3** | | **800 (13 giờ 20 phút)** |

Lũy kế 3 tuần đã xác nhận: **2.155 phút (35 giờ 55 phút)** trên **31 phiên làm việc** (`3/4` tuần đạt mốc tối thiểu `480` phút/tuần; tuần 1: `550`, tuần 2: `805`, tuần 3: `800`). Xem [Worklog tuần 3](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/worklogs/week-03-y0unglewis.md) và [Tổng hợp giờ công](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/worklogs/SUMMARY.md).

## 4. Khó khăn, cách xử lý và giới hạn thực tế

- **Ba hotfix thực nghiệm ở W3-09 (bảo toàn lịch sử FAIL):**
  1. *Hotfix01 (`5e301ac`):* Preflight gọi `lambda:GetFunctionConcurrency` trên `RoleCreationFunction` và bị policy `Pvoclabs1` của Learner Lab từ chối (`AccessDenied`). Em chuyển sang dùng `lambda:GetAccountSettings` kết hợp kiểm tra trực tiếp 2 hàm thuộc dự án (`totalReserved = 7 <= 10`).
  2. *Hotfix02 (`3e549ca`):* TC05 `attempt01` (`strict`) FAIL do `API reservedConcurrency = 2` chỉ chấp nhận `2/10` request đồng thời (`8` HTTP `503`). Em giữ nguyên `attempt01` FAIL và bổ sung biến thể `--tc05-mode client-retry` (bounded exponential backoff + jitter) báo cáo tách bạch `initialAccepted` và `finalAccepted`.
  3. *Hotfix03 (`58699ad`):* TC08 `attempt01` verifier FAIL vì Lambda `nodejs22.x` trả generic `FullBatchFailureError` envelope ở response payload và chỉ ghi `recordErrors` đã sanitize trong CloudWatch runtime `Invoke Error`. Em giữ nguyên `attempt01` FAIL và cập nhật verifier polling CloudWatch theo `requestId`.
- **Các lỗi thao tác và phân tích đã khắc phục khác:**
  - *W3-05:* `attempt01` gặp split batch (`batchSize = 1`); `3` message SQS test thiếu `schemaVersion`/`submittedAt` nên lỗi validation trước fault injection. Đã thực hiện cleanup có kiểm soát đúng 3 message (không `PurgeQueue`) và corrected replay qua API Gateway, giữ nguyên các log verifier FAIL.
  - *W3-08:* `preflight` lần 1 dừng vì Git SHA không hợp lệ (đã lưu log và sửa tham số); không dùng `SetAlarmState` hay direct invoke JSON sai cú pháp.
  - *W3-04:* Script kiểm thử được gia cố thêm kiểm tra attempt `1..5`, nhận diện redrive task và phân biệt `AccessDenied` sau khi kết thúc thí nghiệm AWS — phần sửa sau chỉ được kiểm chứng bằng `18` mock tests, **chưa chạy lại trên AWS**.
- **Giới hạn quyền Learner Lab và các hạng mục `NOT_RUN`:**
  - Bắt buộc dùng chung `LabRole` (không tạo/sửa IAM), nên chưa tách được hai role least-privilege riêng cho API và Consumer; không dùng X-Ray; không cấu hình SNS/Alarm Actions.
  - Các kịch bản ở trạng thái **`NOT_RUN`** trên AWS: kiểm thử `live HTTP 429` throttling thực tế, `fresh deployment` từ trạng thái AWS trống hoàn toàn (mới kiểm thử in-place redeploy trên AWS và mock fresh deploy), kiểm thử Lambda runtime timeout `10s` thật (chỉ mô phỏng unit test ở W3-05), và hard runtime crash (`SIGKILL`/`OOM`) ở TC08.
  - CloudWatch `OrderConflicts` trả `null` ở TC14 vì không phát sinh conflict trong workload; Dashboard W3-08 hiển thị dữ liệu lịch sử gộp của nhiều phiên nên không quy toàn bộ datapoints cho riêng W3-08.
- **Rà soát quyền riêng tư (Privacy Review) toàn bộ tuần 3:**
  - *W3-09:* 45 ảnh PNG AWS Console/CloudShell (`02`–`29`) và tệp `W3-09-preflight-attempt01-failed_logs.txt` chứa `voclabs/<user>=<email sinh viên>` nên được **giữ nguyên bản (không crop/sửa) trong gói backup riêng tư**, không đưa lên repository public. Thư mục công khai `evidence/week-03/W3-09/` gồm **58 tệp sạch PII** (`2` PNG, `52` TXT, `4` JSON; `0/2` PNG có PII); ảnh `28` (full cleanup) còn thiếu và được bù bằng cleanup log, final manifests `CLEANED` và log kiểm kê sau cleanup.
  - *Rà soát OCR và kiểm tra trực tiếp toàn bộ `100` ảnh PNG trong `evidence/week-03/`:* Phát hiện **`88/100` ảnh PNG** đã hợp nhất ở các PR `#59`–`#63` (`W3-03`: `5/6`, `W3-04`: `5/6`, `W3-05`: `46/48`, `W3-07`: `8/10`, `W3-08`: `24/28`) hiển thị `voclabs/<user>=<email sinh viên>` trên thanh tài khoản AWS Console/CloudShell (riêng `W3-03/02-preflight.png` hiển thị thêm assumed-role ARN chứa email trong output `aws sts get-caller-identity`); **`12/100` ảnh sạch PII** (`10` ảnh ngân sách Learner Lab và `2` ảnh widget `W3-08/09`, `W3-08/10`); **`0/100` ảnh chứa AWS credentials/secrets**. Đã tạo gói backup riêng tư ngoại tuyến (ngoài repository Git) `week-03-historical-png-pii-backup-20261221.zip` (`14.655.608` bytes, `88/88` PNG khớp SHA256, `SHA256: FE4891ACBE745A806EE31E32DEBC107BBEBDD03F673911E1FA4643B84875F65B`). Sinh viên quyết định **giữ nguyên 88 ảnh lịch sử và các liên kết hiện có**; ảnh có PII vẫn công khai, không được coi là minh chứng sạch PII; **không** crop/chỉnh sửa ảnh gốc, **không** rewrite Git history và **không** tuyên bố đã loại bỏ PII khỏi toàn bộ lịch sử repository.

## 5. Chi phí và trạng thái tài nguyên AWS cuối phiên

- **Ngân sách hiển thị:** Ảnh đầu và cuối phiên W3-09 (`01-w3-09-lab-budget.png`, `30-w3-09-final-budget.png`) hiển thị **`$0 of $50`**. Tuy nhiên, do thanh toán của AWS Learner Lab có độ trễ cập nhật, em **không** khẳng định chi phí thực tế tuyệt đối bằng `0`; việc đánh giá chi phí theo Cost Explorer sẽ thực hiện ở `W4-03`.
- **Sao lưu ngoại tuyến trước cleanup:** Đã lưu gói `W3-09-evidence-before-cleanup.tar.gz` (`SHA256: 4EDEED2A50DD42714A0A0819BBA51B0E3DCA775B952E6A38164961D868335D5F`, `68` tệp: `198` API log events, `613` Consumer log events, `30` Orders records, `14` Idempotency records). Gói này chỉ lưu ngoại tuyến, không đưa lên repository public.
- **Trạng thái tài nguyên cuối tuần 3:** Đã **full cleanup thành công (`status: CLEANED`)** cả nhóm giám sát W3-08 (Dashboard và 2 Alarms) lẫn toàn bộ stack Improved W3-09 (API Gateway, Lambda API/Consumer, SQS Source/DLQ rỗng trước khi xóa mà không `purge_queue`, bảng DynamoDB `Orders`/`Idempotency`, Event Source Mapping và 2 CloudWatch Log Groups W2 đã được gắn ownership tags). Kiểm kê sau cleanup (`W3-09-post-cleanup-inventory_logs.txt`) xác nhận toàn bộ tài nguyên dự án không còn tồn tại (`totalReserved = 0`), và phiên Learner Lab đã kết thúc. Minh chứng lịch sử của W3-03 đến W3-08 vẫn được bảo toàn đầy đủ.

## 6. Kế hoạch tuần 4

Theo `docs/TASK_BREAKDOWN.md` và `docs/REPORT_SCHEDULE.md`, tuần 4 diễn ra từ `26/12/2026` đến `01/01/2027` (hạn báo cáo tuần 4: **`01/01/2027`**; dự kiến báo cáo phản biện `04/01/2027` và hội đồng `12/01/2027`). Tổng thời gian dự kiến: **9 giờ**.

| Nhiệm vụ | Issue | Nội dung dự kiến | Giờ dự kiến |
|---|---|---|---:|
| W4-01 | [#27](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/27) | Chạy bộ kiểm thử TC01–15 so sánh trước/sau (10/100 events, giới hạn concurrency, raw results). | 2 |
| W4-02 | [#28](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/28) | Tổng hợp số liệu và biểu đồ (input/unique, attempts, side effects, duplicate, errors, DLQ, latency mean/P95). | 1 |
| W4-03 | [#29](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/29) | Đánh giá chi phí bằng Cost Explorer theo service/tag, phân biệt số liệu thực tế và ước tính. | 0,5 |
| W4-08 | [#44](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/44) | Vẽ và hoàn thiện sơ đồ kiến trúc AWS (AWS Icons, file nguồn chỉnh sửa và PNG/PDF). | 1 |
| W4-04 | [#30](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/30) | Viết báo cáo cuối kỳ (PDF/DOCX 15–30 trang, đầy đủ Appendix A/B và tài liệu tham khảo). | 2 |
| W4-05 | [#31](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/31) | Chuẩn bị slide thuyết trình và luyện vấn đáp Authorship Check. | 1 |
| W4-06 | [#32](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/32) | Quay video demo (`<= 10` phút) trực tiếp trên AWS. | 1 |
| W4-07 | [#33](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/33) | Dọn dẹp tài nguyên, kiểm tra 8 thành phần hồ sơ cuối kỳ, không secrets, tạo tag `v1.0.0` khi nghiệm thu. | 0,5 |

## 7. Công khai việc sử dụng AI

Nhật ký AI tuần 3 tại [docs/ai-logs/week-03.md](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/ai-logs/week-03.md) hiện gồm **13 mục đã duyệt (`AI-01` đến `AI-13`, trạng thái `APPROVED`)** :

- **Google Antigravity** (`Gemini Neon Medium`, `Gemini Neon High`): hỗ trợ thiết kế/triển khai script và kiểm thử (`W3-04`, `W3-05`, `W3-07`, `W3-08`, `W3-09`), tích hợp Powertools Batch/Metrics, cơ chế `post_write_crash`, 3 hotfix thực nghiệm W3-09, rà soát PII và tổng hợp tài liệu/worklog.
- **OpenAI ChatGPT** (`GPT-6.2 Sol Instant`, `GPT-6.2 Sol Medium`, `GPT-6.2 Sol High`): hỗ trợ review mã nguồn độc lập, phân tích log/lỗi thực nghiệm (`W3-03`–`W3-09`), hướng dẫn các thao tác trên AWS Learner Lab, đối chiếu tiêu chí nghiệm thu và rà soát chéo báo cáo tuần 3 trong AI-13.

Em trực tiếp thực hiện toàn bộ lệnh trên PowerShell và AWS CloudShell, triển khai/kiểm thử trên AWS Learner Lab, thu thập và sao lưu ảnh/log minh chứng, xác nhận giờ công thực tế và duyệt nội dung khai báo AI trước khi đưa vào repository. Tổng giờ công tuần 3 đã xác nhận giữ nguyên **`800 phút`** (lũy kế **`2.155 phút`**).

## 8. Minh chứng chính

- [Toàn bộ minh chứng tuần 3](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/) (`234` tệp được theo dõi gồm `233` tệp minh chứng và `1` tệp `W3-09/README.md` trên 6 thư mục `W3-03`..`W3-09`).
- [W3-03 — TC09](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-03/) · [W3-04 — TC10/TC11](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-04/) · [W3-05 — TC12 & Replay](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-05/) · [W3-07 — TC14 Metrics](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-07/) · [W3-08 — Dashboard & Alarms](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-03/W3-08/) · [W3-09 — Chỉ mục công khai (58 tệp sạch PII)](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-03/W3-09/README.md).
- Pull Requests tuần 3: [PR #59](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/59) · [PR #60](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/60) · [PR #61](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/61) · [PR #62](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/62) · [PR #63](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/63) · [PR #64](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/64).
- Cleanup & Kiểm kê cuối tuần 3: [W3-09-cleanup_logs.txt](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-03/W3-09/W3-09-cleanup_logs.txt) · [W3-09-final-deployment-manifest.json](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-03/W3-09/W3-09-final-deployment-manifest.json) · [W3-09-final-monitoring-manifest.json](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-03/W3-09/W3-09-final-monitoring-manifest.json) · [W3-09-post-cleanup-inventory_logs.txt](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-03/W3-09/W3-09-post-cleanup-inventory_logs.txt).
- [Worklog tuần 3](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/worklogs/week-03-y0unglewis.md) · [Tổng hợp giờ công](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/worklogs/SUMMARY.md) · [AI Log tuần 3](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/ai-logs/week-03.md).
