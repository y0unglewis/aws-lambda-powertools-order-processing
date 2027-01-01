# W4-01 — Hồ sơ thực nghiệm AWS, đối chiếu TC01–TC15 và bàn giao dọn dẹp

- **Issue:** [#27](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/27)
- **Nhánh:** `feature/w4-01-benchmark`
- **Account / Region:** `507796976785` / `us-east-1`
- **Thời điểm thực nghiệm AWS thật:** `2026-12-25` (`12:53–16:08` UTC, tức `19:53–23:08` UTC+7)
- **Gói archive gốc (bảo toàn ngoại tuyến, không ghi đè):** `W4-01-final-evidence.tar.gz` (`244376` bytes, SHA256 `a2313bb4993d0914d0cdd32fdc714583a3b7090665e96ac1c9f248919ffdc9b2`, `145` tệp).
- **Chỉ mục minh chứng:** [evidence/week-04/W4-01/README.md](../../evidence/week-04/W4-01/README.md) (`39` ảnh PNG gốc + `134` tệp trong `raw/` = `173` tệp; đã kiểm tra OCR `39/39` ảnh `0` secrets).
- **Trạng thái:** Đã hoàn tất thực nghiệm AWS, benchmark 10/100 events, tái kiểm chứng `TC01–TC15`, `timeout10s` (**PASS**), recovery sau `Runtime.ExitError` (**PASS**) và final cleanup (**PASS**, `totalReserved=0`). **Giới hạn mở:** xác minh tín hiệu `SIGKILL` cụ thể = **`INCONCLUSIVE`**, `OOM` = **`NOT_RUN`**.

---

## 1. Provenance — Phiên bản mã nguồn, Artifact Hash và Cấu hình AWS

> **Phân biệt bắt buộc:** Hai tag nghiệm thu `v0.1.0-baseline` và `v0.2.0-reliable` **được giữ nguyên, không chỉnh sửa**. Riêng kịch bản `timeout10s` và `hardcrash` sử dụng artifact fault-injection riêng (`w4-01-fault`), **không** phải mã nguồn đóng băng của tag `v0.2.0-reliable`.

| Nhóm thực nghiệm | Git Ref / SHA | API ZIP SHA256 Base64 | Consumer ZIP SHA256 Base64 | Cấu hình chính |
|---|---|---|---|---|
| **Baseline** (fresh deploy, E2E, benchmark 10/100) | `v0.1.0-baseline` (`976ae65987735a91f88fc9af0faf98704e255950`) | `UrWIrxsJLbIHA6qbxRjRsaZSPA7CsKfDxnw7EO6jjUo=` | `QrcIH84mZ0YU17wVE4eDcKQ7CH3zcBm0v79Kv7caTls=` | `nodejs22.x`, `256 MB`, timeout `10s`, reserved `2/5`, ESM `BatchSize=5`, `Window=0`, `MaxConc=5`, `FunctionResponseTypes=[]`, không Idempotency, không explicit stage throttling |
| **Improved** (fresh deploy, benchmark 10/100, TC05/08/09–12/14/15, `throttle429`) | `v0.2.0-reliable` (`f7e79f463904a652095f39be14683bdca53e35b0`) | `kAjFjFqsDTgp/p4f6E1VvB11IadQb+CsjcBAxmEVQNk=` | `44mrM+qLK73s9GTKqSUqclXhfqjxLeTkotmLTfwcjOA=` | Giống Baseline + `ReportBatchItemFailures`, bảng Idempotency (`TTL=ENABLED`), Powertools `v2.37.0`, stage throttling `rate=5.0`/`burst=10`, Dashboard + `2` Alarms |
| **Fault-injection** (`timeout10s`, `hardcrash`) | Worktree `feature/w4-01-benchmark` (`HEAD=f9b8f4d05bb7ea6cd68f31b40269422f7c8fd48f`, `worktreeDirty=true`, `dirtyBuildFiles=["src/config/fault-injection.ts", "src/handlers/consumer.handler.ts"]`, `sourceSnapshotSha256=6073161dbed068fd03a9a5686d13eb64f5e874493b490a6acfcb203c1bf864c4`) | `r5p9jJaXSEUh48gXR+B0OrepPdc/TIctgi2q9jFLHNY=` | `2ZWwYlcuCBIMoq1zr7fPkf5kTAMiizaglkUCbSzEoaQ=` | Deploy tại chỗ từ [fault-package-manifest.json](../../evidence/week-04/W4-01/raw/resilience/fault-package-manifest.json); bổ sung `post_write_timeout` và `post_write_hard_crash` |

### Danh sách Run ID và thời điểm thực nghiệm (UTC, `2026-12-25`)

| Giai đoạn / Kịch bản | Run ID | Thời điểm bắt đầu (UTC) | Trạng thái | Minh chứng |
|---|---|---|---|---|
| Fresh preflight (stack trống) | — | `12:53:37` | **PASS** (`totalReserved=0`) | [W4-01-fresh-preflight_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-fresh-preflight_logs.txt) |
| Fresh deploy Baseline | — | `12:57:47` | **PASS** | [W4-01-baseline-deploy_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-baseline-deploy_logs.txt) |
| Benchmark Baseline 10 | `W401-20261225130935` | `13:09` (verify `13:18:54`) | **PASS** (`runCompleted=true`) | [baseline-10/summary.json](../../evidence/week-04/W4-01/raw/baseline-10/summary.json) |
| Benchmark Baseline 100 | `W401-20261225132911` | `13:29` (verify `13:34:56`) | **PASS** (`runCompleted=true`) | [baseline-100/summary.json](../../evidence/week-04/W4-01/raw/baseline-100/summary.json) |
| Baseline E2E (TC01–04) | `W401-20261225134204` | `13:42:15` | **PASS** (`dup processingCount=3`) | [W4-01-baseline-e2e_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-baseline-e2e_logs.txt) |
| Full cleanup Baseline | — | `13:58:52` | **PASS** | [W4-01-baseline-full-cleanup_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-baseline-full-cleanup_logs.txt) |
| Fresh preflight + deploy Improved | — | `14:00:48` / `14:07:45` | **PASS** (`totalReserved=7`) | [W4-01-improved-deploy_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-improved-deploy_logs.txt) |
| Benchmark Improved 10 | `W401-20261225141117` | `14:11` (verify `14:15:04`) | **PASS** (`runCompleted=true`) | [improved-10/summary.json](../../evidence/week-04/W4-01/raw/improved-10/summary.json) |
| Benchmark Improved 100 | `W401-20261225142046` | `14:20` (verify `14:24:37`) | **PASS** (`runCompleted=true`) | [improved-100/summary.json](../../evidence/week-04/W4-01/raw/improved-100/summary.json) |
| TC15 (attempt01 / attempt02) | `W309-20261225143427` | `14:34:29` / verify `14:39:31` | Attempt01 `INCOMPLETE` (thiếu repo root khi scan); Attempt02 **PASS** | [verification-attempt02_logs.txt](../../evidence/week-04/W4-01/raw/tc15-improved/verification-attempt02_logs.txt) |
| TC05 (`client-retry`) | `W309-20261225143950` | `14:39:52` | **PASS (client-retry)** (`initial=2/10`, `final=10/10`, `retries=12`) | [verification_logs.txt](../../evidence/week-04/W4-01/raw/tc05-improved/verification_logs.txt) |
| TC08 (controlled exception) | `W309-20261225144135` | `14:41:37` | **PASS** (`processingCount=1`) | [verification_logs.txt](../../evidence/week-04/W4-01/raw/tc08-improved/verification_logs.txt) |
| Live HTTP `429` throttling | `W401-20261225144810` | `14:48:19` | **PASS** (`2`×`200`, `7`×`429`, `15`×`503` có `Throttles=15`) | [verification_logs.txt](../../evidence/week-04/W4-01/raw/throttle429/verification_logs.txt) |
| TC09 (transient retry) | `W303-20261225145353` | `14:54:09` | **PASS** (`attempts 1..3`, `59.358s`/`60.561s`) | [tc09-run_logs.txt](../../evidence/week-04/W4-01/raw/retry-dlq-redrive/tc09-run_logs.txt) |
| TC10 (persistent → DLQ) | `W304-20261225145649` | `14:57:08` | **PASS** (`attempts 1..5`, vào DLQ) | [tc10-run_logs.txt](../../evidence/week-04/W4-01/raw/retry-dlq-redrive/tc10-run_logs.txt) |
| TC11 (native SQS redrive) | `W304-20261225145649` | `15:03:52` | **PASS** (`Moved=1`, `processingCount=1`) | [tc11-run_logs.txt](../../evidence/week-04/W4-01/raw/retry-dlq-redrive/tc11-run_logs.txt) |
| TC12 (partial batch + recovery) | `W305-20261225152035` | `15:21:09` | **PASS** (`batchSize=2` chung `OK1`+`FAULT`) | [tc12_logs.txt](../../evidence/week-04/W4-01/raw/partial-batch/tc12_logs.txt) |
| TC14 (Powertools Metrics) | `W307-20261225153005` | `15:30:08` | **PASS** (`12/7/3/2/2/0`, `Conflicts=null`) | [verify_logs.txt](../../evidence/week-04/W4-01/raw/metrics/verify_logs.txt) |
| Fault deploy (`w4-01-fault`) | — | `15:38:19` | **PASS** | [resilience/deploy_logs.txt](../../evidence/week-04/W4-01/raw/resilience/deploy_logs.txt) |
| `timeout10s` (runtime timeout thật) | `W401-20261225153842` | `15:38:50` | **PASS** (`Task timed out after 10s`, `processingCount=1`) | [timeout10s/verify_logs.txt](../../evidence/week-04/W4-01/raw/resilience/timeout10s/verify_logs.txt) |
| `hardcrash` (`Runtime.ExitError`) | `W401-20261225154257` | `15:43:05` | **Recovery PASS** / **`SIGKILL` marker `INCONCLUSIVE`** | [hardcrash/verify_logs.txt](../../evidence/week-04/W4-01/raw/resilience/hardcrash/verify_logs.txt) |
| Final cleanup & post-cleanup | — | `16:07:15` / `16:08:13` | **PASS** (`inventory=[]`, `totalReserved=0`) | [W4-01-final-cleanup_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-final-cleanup_logs.txt), [W4-01-final-post-cleanup_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-final-post-cleanup_logs.txt) |

---

## 2. Ma trận đối chiếu nghiệm thu TC01–TC15 (phân biệt Week 4 và Week 2–3)

| TC | Nội dung | Kết quả lịch sử (Tuần 2–3) | Trạng thái W4 | Kết quả Tuần 4 (`2026-12-25`, AWS thật) | Minh chứng Tuần 4 |
|---|---|---|---|---|---|
| **TC01** | Đơn hợp lệ (`202` → `PROCESSED`) | `PASS` (W2-07/W2-11) | **`PASS`** | Baseline E2E + Improved TC15 | [W4-01-baseline-e2e_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-baseline-e2e_logs.txt), [tc15-improved/manifest.json](../../evidence/week-04/W4-01/raw/tc15-improved/manifest.json) |
| **TC02** | Input lỗi (`400`, không enqueue) | `PASS` (W2-07/W2-11) | **`PASS`** | Baseline & Improved | [W4-01-baseline-e2e_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-baseline-e2e_logs.txt), [tc15-improved/manifest.json](../../evidence/week-04/W4-01/raw/tc15-improved/manifest.json) |
| **TC03** | `GET /orders/{orderId}` (`200`/`404`) | `PASS` (W2-07/W2-11) | **`PASS`** | Baseline & Improved | [W4-01-baseline-e2e_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-baseline-e2e_logs.txt), [tc15-improved/manifest.json](../../evidence/week-04/W4-01/raw/tc15-improved/manifest.json) |
| **TC04** | Gửi trùng 3 lần | `PASS` (W2-10: `Base=3`, `Imp=1`) | **Baseline: `PASS` độc lập / Improved: `PASS` lịch sử (W2-10), đối chứng gián tiếp W4** | Baseline chạy lại kịch bản gửi trùng 3 lần (`processingCount=3`). Với Improved, không khẳng định đã chạy lại đúng kịch bản TC04 độc lập trong W4; được đối chứng gián tiếp qua benchmark `10`/`100` (`30%` duplicate → `0` duplicate side effects) và TC15 duplicate `202` → `processingCount=1` | [W4-01-baseline-e2e_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-baseline-e2e_logs.txt), [compare-100/comparison.json](../../evidence/week-04/W4-01/raw/compare-100/comparison.json), [tc15-improved/manifest.json](../../evidence/week-04/W4-01/raw/tc15-improved/manifest.json) |
| **TC05** | 10 yêu cầu trùng đồng thời | Strict **`FAIL`** (`2/10`); `client-retry` `PASS` (W3-09) | **`PASS` (`client-retry`)** / Strict **`FAIL`** *(lịch sử)* | `initialAccepted=2/10 (20%)`, `finalAccepted=10/10 (100%)`, `totalAttempts=22`, `totalRetries=12`, `inProgressRetriesObserved=3`, `executedCreated=1`, `processingCount=1` *(không đồng nghĩa `10/10` thành công ngay lần đầu)* | [tc05-improved/verification_logs.txt](../../evidence/week-04/W4-01/raw/tc05-improved/verification_logs.txt) |
| **TC06** | Nhiều `orderId` khác nhau | `PASS` (W2-10) | **`PASS`** | `7` unique ở benchmark `10`, `70` unique ở benchmark `100`, mọi đơn `PROCESSED` đúng fixture | [improved-10/summary.json](../../evidence/week-04/W4-01/raw/improved-10/summary.json), [improved-100/summary.json](../../evidence/week-04/W4-01/raw/improved-100/summary.json) |
| **TC07** | Cùng `orderId`, khác payload | `PASS` (W2-10) | **`PASS`** | Kiểm chứng qua direct conflict trong TC08 & TC15: `IdempotencyValidationError`, `nested_record_errors_verified`, `0` rò dữ liệu | [tc15-improved/manifest.json](../../evidence/week-04/W4-01/raw/tc15-improved/manifest.json) |
| **TC08a** | Lỗi sau write — controlled exception | `PASS` (W3-09) | **`PASS`** | `W309-20261225144135`: retry `EXECUTED(created=false)` → `SUCCESS`, `processingCount=1` | [tc08-improved/verification_logs.txt](../../evidence/week-04/W4-01/raw/tc08-improved/verification_logs.txt) |
| **TC08b** | Lỗi sau write — Lambda runtime timeout `10s` | `NOT_RUN` (mô phỏng local W3-05) | **`PASS`** | `W401-20261225153842`: `Task timed out after 10s` thật trên AWS, retry `processingCount=1` | [timeout10s/verify_logs.txt](../../evidence/week-04/W4-01/raw/resilience/timeout10s/verify_logs.txt) |
| **TC08c** | Lỗi sau write — hard crash (`Runtime.ExitError` / `SIGKILL`) | `NOT_RUN` (W3-09) | **Recovery `PASS` / Verifier `FAIL` / `SIGKILL` `INCONCLUSIVE`** | `W401-20261225154257`: có `Runtime.ExitError` + recovery `processingCount=1`, nhưng CloudWatch không in marker `SIGKILL` (bảo toàn verifier `FAIL`) | [hardcrash/verify_logs.txt](../../evidence/week-04/W4-01/raw/resilience/hardcrash/verify_logs.txt), [W4-01-hardcrash-diagnostics_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-hardcrash-diagnostics_logs.txt) |
| **TC08d** | Lỗi sau write — Out-of-Memory (`OOM`) | `NOT_RUN` | **`NOT_RUN`** | Chưa thực nghiệm OOM trên AWS (`hardcrash` chỉ dùng `100/256 MB`) | — |
| **TC09** | Lỗi tạm thời & retry/backoff | `PASS` (W3-03, `FunctionResponseTypes=[]`) | **`PASS`** | Trên `v0.2.0-reliable` **có bật `ReportBatchItemFailures`** (`attempts [1, 2, 3]`, khoảng cách `59.358s` và `60.561s`, `processingCount=1`) | [tc09-run_logs.txt](../../evidence/week-04/W4-01/raw/retry-dlq-redrive/tc09-run_logs.txt) |
| **TC10** | Lỗi kéo dài → DLQ | `PASS` (W3-04, `FunctionResponseTypes=[]`) | **`PASS`** | Trên `v0.2.0-reliable` **có bật `ReportBatchItemFailures`** (`attempts [1..5]`, khoảng cách `59.353s–60.100s`, `Orders=None`, vào DLQ `dlqReceiveCount=6`) | [tc10-run_logs.txt](../../evidence/week-04/W4-01/raw/retry-dlq-redrive/tc10-run_logs.txt) |
| **TC11** | Native SQS redrive từ DLQ | `PASS` (W3-04) | **`PASS`** | `COMPLETED`, `Moved=1`, `ToMove=1`, `preRedriveMessageId != postRedriveMessageId`, `processingCount=1`, queues rỗng | [tc11-run_logs.txt](../../evidence/week-04/W4-01/raw/retry-dlq-redrive/tc11-run_logs.txt) |
| **TC12** | Partial Batch Failure | `PASS` attempt02 (W3-05) | **`PASS`** | `batchSize=2` chung `requestId=0e856355-...` chứa `OK1` + `FAULT`; chỉ `FAULT` retry `1..5` → DLQ; `OK1`/`OK2` `processingCount=1`; native redrive recovery `PASS` | [tc12_logs.txt](../../evidence/week-04/W4-01/raw/partial-batch/tc12_logs.txt) |
| **TC13** | Structured logging & sanitize lỗi | `PASS` (W2-11/W3-09) | **`PASS`** | JSON có `orderId`/`messageId`/`runId`/`requestId`, `leakedSensitiveFields=[]`, `nested_record_errors_verified` | [tc15-improved/verification-attempt02_logs.txt](../../evidence/week-04/W4-01/raw/tc15-improved/verification-attempt02_logs.txt) |
| **TC14** | Powertools Metrics (EMF) | `PASS` (W3-07, `Avg=338.15 ms`) | **`PASS`** | `12/7/3/2/2/0`, CloudWatch `OrderConflicts=null`, `ProcessingDuration SampleCount=12, AverageMs=291.98` | [metrics/verify_logs.txt](../../evidence/week-04/W4-01/raw/metrics/verify_logs.txt) |
| **TC15** | Bảo mật, `AWS_IAM`, live `429` & fresh deploy | Security audit `PASS`; live `429` `NOT_RUN` (W3-09) | **`PASS`** (attempt01 **`FAIL`/`INCOMPLETE`** *lịch sử*) | attempt01 `INCOMPLETE` (thiếu repo root khi scan) bảo toàn nguyên trạng; attempt02 `findings=[]`, unsigned `403`/`403`, signed `200`/`400`/`202`/`404`/`200`/`202`, secret scan `267` files/`0` hits; **live `429` `PASS`**: `2`×`200`, `7`×`429` (`Too Many Requests`, `4xx=7`), `15`×`503` (`AWS/Lambda Throttles=15`) | [verification-attempt02_logs.txt](../../evidence/week-04/W4-01/raw/tc15-improved/verification-attempt02_logs.txt), [throttle429/verification_logs.txt](../../evidence/week-04/W4-01/raw/throttle429/verification_logs.txt) |

---

## 3. Kết quả phân tích `hardcrash` (`SIGKILL` vs `Runtime.ExitError`)

Trong run `W401-20261225154257` (artifact `w4-01-fault`):
- **Attempt 1 (`6a221bb9-d6f3-5377-8f80-781147a0d654`):** ghi thành công `Orders` (`outcome=EXECUTED`, `created=true`, `processingCount=1`), sau đó tiến trình Node.js bị ngắt (`Status: error`, `Error Type: Runtime.ExitError`, `Duration: 899.94 ms`, `Max Memory Used: 100 MB` — xác nhận **không** phải OOM vì giới hạn `256 MB`).
- **Retry (`attempt 2`):** cùng `messageId=da0b9484-...` trên `requestId` khác hoàn tất với `EXECUTED(created=false)` → `SUCCESS`, `Orders.processingCount=1`, `Idempotency` record `COMPLETED` (`order-processing#I6zNGR+QS9vLHckDOiCbnw==`), `sourceQueue=[0,0,0]`, `dlq=[0,0,0]`.
- **Lý do đánh dấu `SIGKILL` là `INCONCLUSIVE`:** CloudWatch Logs trên AWS Lambda Node.js 22.x chỉ ghi dòng `REPORT ... Status: error Error Type: Runtime.ExitError` (xem [W4-01-hardcrash-diagnostics_logs.txt](../../evidence/week-04/W4-01/raw/W4-01-hardcrash-diagnostics_logs.txt)), **không** in chuỗi `signal: killed` hay `SIGKILL`. Verifier `test_w4_01_resilience.py` đã từ chối đúng thiết kế (`genericOnly=1`, exit non-zero). Theo quy định, **không sửa test hay evidence để ép PASS**.

---

## 4. Kết quả Final Cleanup & Giới hạn bắt buộc

- **Final Cleanup (`2026-12-25T16:07:15 UTC`):** `W3-09 CLEANUP PASS` — đã xóa đúng tài nguyên trong manifest sau khi xác minh ownership và queue/DLQ rỗng (`[0,0,0]`).
- **Post-cleanup verification (`2026-12-25T16:08:13 UTC`):** `orders_table=false`, `idempotency_table=false`, `queue=false`, `dlq=false`, `api_fn=false`, `consumer_fn=false`, `http_api=false`, `log_groups=[]`, `dashboard=false`, `alarms=[]`, `totalReserved=0`, `accountUnreservedConcurrentExecutions=400`.
- **Các giới hạn bắt buộc giữ nguyên khi báo cáo:**
  1. Runtime timeout `10s`: **PASS**.
  2. Recovery sau `Runtime.ExitError`: **PASS**.
  3. Xác minh tín hiệu `SIGKILL` cụ thể: **`INCONCLUSIVE`**.
  4. Kiểm thử **OOM**: **`NOT_RUN`**.
  5. Không sửa test/evidence để ép PASS; bảo toàn nguyên trạng `tc15-improved/verification_logs.txt` (attempt01) và `resilience/hardcrash/verify_logs.txt`.
  6. Phân biệt rõ artifact `w4-01-fault` với tag `v0.2.0-reliable`.
  7. TC05 `client-retry` (`initial=2/10`, `final=10/10`) **không** đồng nghĩa `10/10` request thành công ngay lần đầu.
  8. **Không** tuyên bố `exactly-once` tuyệt đối trên SQS Standard.
  9. **Không** suy diễn giảm `100%` duplicate side effects thành giảm `100%` chi phí AWS (xem [W4-03-Cost-Analysis.md](W4-03-Cost-Analysis.md)).
  10. `processedAt` được sinh phía ứng dụng trước write-ack DynamoDB; cả Baseline (`if_not_exists(processedAt, :processedAt)`) và Improved (`PutCommand` conditional write) đều giữ `processedAt` của lần ghi đầu tiên.
