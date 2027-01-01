# W4-02 — Tổng hợp số liệu và biểu đồ so sánh Baseline vs Improved

- **Issue:** [#28](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/28)
- **Nguồn dữ liệu:** raw JSON/CSV thực nghiệm AWS `us-east-1` ngày `2026-12-25` tại [evidence/week-04/W4-01/raw/](../../evidence/week-04/W4-01/raw/) (`baseline-10`, `improved-10`, `baseline-100`, `improved-100`, `compare-10`, `compare-100`).
- **Tệp xuất:** [benchmark_summary.csv](../../evidence/week-04/W4-02/benchmark_summary.csv), [benchmark_summary.json](../../evidence/week-04/W4-02/benchmark_summary.json).
- **Script tái tạo:** [scripts/generate_w4_02_charts.py](../../scripts/generate_w4_02_charts.py).

## 1. Bảng tổng hợp 4 nhóm benchmark

| Chỉ số | Baseline 10 | Improved 10 | Baseline 100 | Improved 100 |
|---|---:|---:|---:|---:|
| **Run ID** | `W401-20261225130935` | `W401-20261225141117` | `W401-20261225132911` | `W401-20261225142046` |
| **Git Tag / SHA** | `v0.1.0-baseline` (`976ae659`) | `v0.2.0-reliable` (`f7e79f46`) | `v0.1.0-baseline` (`976ae659`) | `v0.2.0-reliable` (`f7e79f46`) |
| **Total Input Requests** | `10` | `10` | `100` | `100` |
| **Accepted HTTP `202`** | `10` (`100%`) | `10` (`100%`) | `100` (`100%`) | `100` (`100%`) |
| **Unique Orders** | `7` | `7` | `70` | `70` |
| **Lambda Invocations (Consumer)** | `10` | `11` | `100` | `100` |
| **Lambda Cold Starts (Consumer)** | `4` | `5` | `4` | `0` |
| **Processing Attempts (EMF `OrdersReceived`)** | `N/A` *(null)* | `11` | `N/A` *(null)* | `100` |
| **Successful Processed Log Lines (Baseline)** | `10` | `N/A` *(null)* | `100` | `N/A` *(null)* |
| **Business Side Effects** | `10` | `7` | `100` | `70` |
| **Duplicate Side Effects** | `3` | `0` (`-100%`) | `30` | `0` (`-100%`) |
| **Orders với `processingCount > 1`** | `2` | `0` | `22` | `0` |
| **Errors (structured / window log)** | `0` | `1` *(xem §3)* | `0` | `0` (`EMF=null`) |
| **Retries** | `N/A` *(null)* | `1` *(xem §3)* | `N/A` *(null)* | `0` (`EMF=null`) |
| **DLQ Visible** | `0` | `0` | `0` | `0` |
| **Throttles (CloudWatch API / Consumer)** | `0` / `0` | `0` / `0` | `0` / `0` | `0` / `0` |
| **API Latency Mean / P95 (ms)** | `273.82` / `1,073.20` | `267.64` / `1,023.12` | `89.91` / `145.16` | `69.64` / `89.93` |
| **Consumer Duration Mean / P95 (ms, theo invocation)** | `223.66` / `528.58` | **`465.22` / `935.32`** | `33.96` / `56.30` | **`44.93` / `103.08`** |
| **EMF `ProcessingDuration` Mean / P95 (ms)** | `N/A` *(null)* | `410.80` / `858.31` | `N/A` *(null)* | `33.31` / `60.64` |
| **End-to-End Mean / P95 (ms)** | `715.29` / `1,720.50` | **`1,074.00` / `2,311.40`** | `156.81` / `425.10` | `124.93` / `185.00` |
| **API Reserved / Observed Max Concurrency** | `2` / `2` | `2` / `2` | `2` / `2` | `2` / `1` |
| **Consumer Reserved / Observed Max Concurrency** | `5` / `4` | `5` / `5` | `5` / `4` | `5` / `2` |

> **Ghi chú bắt buộc:**
> - Các ô `N/A (null)` **không** bị thay bằng `0` (Baseline không phát EMF và log lỗi `Failed to process message` không có `orderId` nên `recordAttempts = null`; ở `Improved 100` không có lỗi/retry nên CloudWatch EMF không phát datapoint cho `OrderErrors`/`OrderRetries`/`OrderConflicts` và giữ `null`).
> - Hai giá trị `Observed Max Concurrency` (`API` và `Consumer`) **tuyệt đối không cộng lại** để kết luận peak concurrency đồng thời toàn hệ thống vì hai cực đại có thể xảy ra ở thời điểm khác nhau.
> - Định nghĩa thống kê (theo `scripts/benchmark_w4_01.py`): **`Mean`** = trung bình số học (`arithmetic mean`); **`P95`** = nội suy tuyến tính (`linear interpolation`) trên các mẫu hữu hạn đã sắp xếp. **`Consumer Duration` (`lambdaReportDuration`) là độ trễ theo từng Lambda invocation** (`per-invocation latency`), khác với `EMF ProcessingDuration` (độ trễ theo từng record).
> - Cả hai compare (`compare-10`, `compare-100`) đều đạt `improvementRatioEligible = true`, `ineligibleReasons = []`, `unintendedConfigDiffs = []`.

### 1.1. Phân biệt bắt buộc 4 đại lượng (không được đánh đồng)

| Đại lượng | Định nghĩa kỹ thuật | Giá trị trong `Improved 10` | Vì sao không được đánh đồng |
|---|---|---:|---|
| **Input / Accepted Event** | Số HTTP `202` đi qua API Gateway và được đưa vào SQS | `10` (`7` unique, `3` dup) | Bao gồm cả các yêu cầu gửi trùng (`duplicate`) |
| **Lambda Invocation** | Số lượt AWS gọi hàm Consumer (`REPORT` lines) | `11` | Với `BatchSize=5`, tổng quát `invocations <= processing attempts`; ở tải `2 RPS` thực tế mỗi batch chỉ chứa `1` record, cộng `1` lượt retry nên thành `11` |
| **Record Processing Attempt** | Số lần một SQS record được bắt đầu xử lý trong Consumer (EMF `OrdersReceived`) | `11` | Cao hơn `Accepted Event` khi có retry; trên Baseline là `null` vì không có EMF và log lỗi không gắn `orderId` |
| **Business Side Effect** | Số lần nghiệp vụ thực sự ghi mới đơn hàng vào `Orders` | `7` | Phải bằng số `uniqueOrders` khi Idempotency đúng; ở Baseline bằng `10`/`100` (gồm cả `3`/`30` lần ghi trùng) |

## 2. Danh sách biểu đồ học thuật

![Hình 1. So sánh tính đúng đắn nghiệp vụ: Side Effects và Duplicate](../../evidence/week-04/W4-02/chart_01_side_effects_comparison.png)

![Hình 2. So sánh độ trễ Mean và P95](../../evidence/week-04/W4-02/chart_02_latency_mean_p95.png)

![Hình 3. Lambda Invocations, Processing Attempts, Cold Starts, Errors, Retries và DLQ](../../evidence/week-04/W4-02/chart_03_attempts_errors_retries.png)

![Hình 4. Reserved Concurrency so với Observed Peak Concurrency](../../evidence/week-04/W4-02/chart_04_concurrency_reserved_vs_observed.png)

![Hình 5. Ước tính chi phí AWS us-east-1 và mô phỏng theo quy mô tháng](../../evidence/week-04/W4-02/chart_05_cost_breakdown_and_scaling.png)

## 3. Phân tích kết quả, trade-off và giới hạn phép so sánh

1. **Loại bỏ `100%` duplicate business side effects:** Cả ở `10` events (`3 → 0`) và `100` events (`30 → 0`), phiên bản Improved đều đảm bảo mỗi `orderId` chỉ tạo **đúng `1`** business side effect (`processingCount = 1`). Không tuyên bố `exactly-once` tuyệt đối trên SQS Standard vì delivery vẫn là at-least-once và vẫn phát sinh Lambda invocation cho mọi duplicate message.
2. **Đánh đổi độ trễ (Improved chậm hơn Baseline trên Consumer):**
   - **Workload `10` events:** Consumer Duration Mean (theo invocation) tăng `+108.0%` (`223.66 → 465.22 ms`), P95 tăng `+77.0%` (`528.58 → 935.32 ms`); End-to-End Mean tăng `+50.1%` (`715.29 → 1,074.00 ms`), P95 tăng `+34.3%` (`1,720.50 → 2,311.40 ms`). Các yếu tố có khả năng ảnh hưởng gồm chi phí Powertools Idempotency I/O (đọc/ghi bảng Idempotency), sự khác biệt về số cold starts (`5` so với `4` ở Baseline), `1` lần retry `IdempotencyAlreadyInProgressError` và dao động runtime/mạng của lượt chạy đơn lẻ.
   - **Workload `100` events:** Consumer Duration Mean (theo invocation) tăng `+32.3%` (`33.96 → 44.93 ms`), P95 tăng `+83.1%` (`56.30 → 103.08 ms`). Nếu tách riêng warm invocation (từ raw `REPORT` logs trong archive), Consumer Billed Mean là **`45.40 ms` (Improved, `n=100`) so với `14.14 ms` (Baseline, `n=96`)** — gấp khoảng `3.2×`. API Response và End-to-End của `Improved 100` thấp hơn Baseline (`69.64 vs 89.91 ms` và `124.93 vs 156.81 ms`); việc `Improved 100` không ghi nhận cold start (`0` so với `2` ở API và `4` ở Consumer của `Baseline 100`) là **một yếu tố có khả năng ảnh hưởng** cùng với các khác biệt kiến trúc/runtime và biến thiên của lượt đo đơn lẻ (`n=1`) — chưa đủ cơ sở để khẳng định cold start là nguyên nhân chính duy nhất đã được chứng minh.
3. **Hiện tượng `IdempotencyAlreadyInProgressError` ở `Improved 10`:** Hai bản sao của `W401-20261225141117-ORD-001` tới Consumer đồng thời; bản sao thứ nhất đang giữ khóa `INPROGRESS` nên bản sao thứ hai bị chặn hợp lệ bằng `IdempotencyAlreadyInProgressError` (xem [consumer-diagnostics.json](../../evidence/week-04/W4-01/raw/improved-10/consumer-diagnostics.json)), được SQS tự retry ở `attempt 2` và trả `SUCCESS` từ cache (`0` duplicate side effects, `0` DLQ). Đây là minh chứng thực nghiệm trực tiếp cho cơ chế bảo vệ tranh chấp đồng thời.
4. **Năm khác biệt cấu hình có chủ đích (`intentionalArchitecturalDiffs`, `0` `unintendedConfigDiffs`):**
   - `hasIdempotencyTable`: `false → true`
   - `idempotencyTtlStatus`: `null → ENABLED`
   - `esmFunctionResponseTypes`: `[] → ["ReportBatchItemFailures"]`
   - `stageThrottleBurst`: `null → 10`
   - `stageThrottleRate`: `null → 5.0`
   Do benchmark gửi ở `--rate-rps 2.0`, `--max-in-flight 2` (dưới ngưỡng `5/10`), không phát sinh throttle trên cả 4 lượt (`0` failed requests).
5. **Giới hạn của phép so sánh và phạm vi kết luận:**
   - **Cỡ mẫu & lặp lại:** mỗi nhóm chỉ chạy `1` lượt do giới hạn thời gian/ngân sách Learner Lab; mẫu nhỏ (`n=10`) chịu nhiễu lớn từ cold start và độ trễ mạng.
   - **Ảnh hưởng tiềm năng của Cold Start:** số cold start khác nhau giữa các lượt (`Consumer`: `4`/`5`/`4`/`0`). Tuy nhiên, đây chỉ là **một yếu tố có khả năng ảnh hưởng** song song với khác biệt kiến trúc, lập lịch AWS và dao động mạng trên lượt chạy đơn lẻ — chưa được kiểm chứng tách biến để kết luận là nguyên nhân chính duy nhất.
   - **Sai lệch timestamp (Clock Skew):** `End-to-End` đo từ `sentAtEpochMs` phía client đến `processedAt` do ứng dụng tạo trước khi DynamoDB xác nhận ghi thành công, nên có thể chịu sai lệch đồng hồ client–AWS.
   - **Khác biệt cấu hình có chủ đích:** `5` mục ở ý (4) phản ánh thay đổi kiến trúc hợp lệ giữa `v0.1.0-baseline` và `v0.2.0-reliable`, không phải lỗi đối chứng.
   - **Phạm vi kết luận idempotency:** chỉ đảm bảo **idempotent business processing** (mỗi `orderId` hợp lệ có `processingCount = 1`, `0` duplicate side effects trong phạm vi kiểm thử) trên SQS Standard *at-least-once*; **không** tuyên bố `exactly-once` delivery tuyệt đối.

## 4. Lệnh tái tạo bảng số liệu và biểu đồ

```powershell
# Tái tạo từ thư mục minh chứng sạch PII trong repo (dùng tham số backup đã ghi nhận):
py -3 scripts/generate_w4_02_charts.py

# Tái tạo kèm đọc trực tiếp *-resource-backup/ từ gói archive gốc:
py -3 scripts/generate_w4_02_charts.py `
  --archive "$env:USERPROFILE\Downloads\W4-01-final-evidence.tar.gz" `
  --expected-sha256 "a2313bb4993d0914d0cdd32fdc714583a3b7090665e96ac1c9f248919ffdc9b2"
```
