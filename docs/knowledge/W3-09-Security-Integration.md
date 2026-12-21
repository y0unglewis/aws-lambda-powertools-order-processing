# W3-09 — Bảo mật, tích hợp, tái triển khai và dọn dẹp phiên bản cải tiến

- **Issue:** [#26](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/26)
- **Branch:** `feature/w3-09-security-integration`
- **Account / Region thực nghiệm:** `507796976785` / `us-east-1`
- **Ngày nghiệm thu AWS Learner Lab:** `2026-12-21` (UTC `02:21–04:00`)
- **Minh chứng công khai (sạch PII):** [Chỉ mục minh chứng W3-09](../../evidence/week-03/W3-09/README.md) (`2` PNG + `52` TXT + `4` JSON = **`58` tệp công khai**, `0` tệp rỗng, `0` secrets, `0` PII). **46 tệp nguyên bản chứa email phiên Lab** (`45` ảnh AWS Console/CloudShell `02`–`29` hiển thị `voclabs/<user>=<email>` ở thanh tài khoản góc trên bên phải và `W3-09-preflight-attempt01-failed_logs.txt`) được giữ nguyên không crop/sửa trong gói backup riêng tư, không đưa lên GitHub public.
- **Gói sao lưu trước cleanup (lưu ngoại tuyến, không đưa lên public repo):** `W3-09-evidence-before-cleanup.tar.gz` (`SHA256: 4EDEED2A50DD42714A0A0819BBA51B0E3DCA775B952E6A38164961D868335D5F`, 68 tệp; gồm 198 API log events, 613 Consumer log events, 30 Orders records và 14 Idempotency records).
- **Tag phát hành `v0.2.0-reliable`:** **Chưa tạo** — thực hiện theo quy trình `CONTRIBUTING.md` (`feature` → `develop` → release PR `develop` → `main` → tạo annotated tag trên commit phát hành đã nghiệm thu).

## 1. Mục tiêu, phạm vi và Provenance

- Kiểm tra bảo mật chỉ đọc toàn hệ thống Improved (`scripts/improved_aws.py --phase security-audit`).
- Tự động hóa `preflight`, `migrate-logs`, `deploy`, `verify` và `cleanup` cho toàn bộ 10 thành phần Improved (API Gateway, API Lambda, Consumer Lambda, SQS source queue & DLQ, DynamoDB Orders & Idempotency, Event Source Mapping, CloudWatch Log Groups, Dashboard và 2 Alarms).
- Thực nghiệm trên AWS Learner Lab cho **TC05** (concurrent duplicate), **TC08** (controlled post-write exception sau ghi `Orders`) và **TC15** (tích hợp toàn hệ thống và kiểm soát truy cập).
- Giữ nguyên Baseline `v0.1.0-baseline`, không tạo IAM role/policy mới, không sử dụng X-Ray.

### Chuỗi commit và artifact hashes

| Mốc | Git SHA (40 hex) | Mục đích | Thay đổi Lambda ZIP? |
|---|---|---|---|
| Initial W3-09 | `dd81db9908d4d5b6141e0d35cbbb1ec18abd5947` | Triển khai `post_write_crash`, `improved_aws.py`, `test_w3_09_integration.py`, unit & regression tests | Có (đóng gói 2 ZIP Improved) |
| Hotfix01 | `5e301acfc3c7a70709615d89b687a5208461855b` | Chuyển kiểm tra concurrency sang `lambda:GetAccountSettings` để không truy vấn `RoleCreationFunction` (bị policy `Pvoclabs1` từ chối) | Không |
| Hotfix02 | `3e549cab110327a45b03eca96249e334adcddc0a` | Giữ nguyên TC05 `strict`, bổ sung biến thể `--tc05-mode client-retry` (bounded exponential backoff + jitter, báo riêng initial/final acceptance rate) | Không |
| Hotfix03 | `58699ad6a7c21e202bcd7d9333a3ae352ad00b33` | Sửa verifier `FullBatchFailureError` phù hợp Lambda `nodejs22.x` + Powertools 2.37.0 (đọc `recordErrors` trong runtime `Invoke Error` log và polling CloudWatch theo `requestId`) | Không |

- **`improved-api.zip`:** `3,820,209 bytes`, SHA256 Base64 `FLxO0GVHl8p6FQ/zzYTvP6ljaFrfZpygrrSyq5fEfQQ=`
- **`improved-consumer.zip`:** `3,820,214 bytes`, SHA256 Base64 `L+udhldxvs8zi7dG+y4MMa0D5IVnEdDAIxKT/RwTxmA=`

## 2. Cấu hình, migration và giới hạn bảo mật

1. **Migration 2 CloudWatch Log Groups W2:** Hai log groups `/aws/lambda/lambda-powertools-baseline-api` và `/aws/lambda/lambda-powertools-baseline-consumer` từ W2 chưa có ownership tags và chưa đặt `retentionInDays`. Đã thực hiện `--phase migrate-logs` dry-run ([W3-09-log-migration-dry-run_logs.txt](../../evidence/week-03/W3-09/W3-09-log-migration-dry-run_logs.txt)) rồi `--apply` ([W3-09-log-migration_logs.txt](../../evidence/week-03/W3-09/W3-09-log-migration_logs.txt)) chỉ gắn ownership tags, giữ nguyên không đặt `retentionInDays` trước cleanup nhằm bảo toàn evidence lịch sử.
2. **Stage throttling và API Gateway:** Cả 3 routes (`GET /health`, `POST /orders`, `GET /orders/{orderId}`) dùng `AuthorizationType = AWS_IAM`, 1 integration `AWS_PROXY` 2.0 trỏ đúng API Lambda, TLS `https://`, stage `$default` cấu hình `ThrottlingRateLimit = 5.0`, `ThrottlingBurstLimit = 10`, không có `RouteSettings` override vượt mức ([W3-09-security-audit_logs.txt](../../evidence/week-03/W3-09/W3-09-security-audit_logs.txt), [W3-09-final-security-audit_logs.txt](../../evidence/week-03/W3-09/W3-09-final-security-audit_logs.txt); ảnh Console `21`, `22` lưu nguyên bản trong backup riêng tư do hiển thị email phiên Lab).
3. **Concurrency và giới hạn Learner Lab:** API `reservedConcurrency = 2`, Consumer `reservedConcurrency = 5`, ESM `MaximumConcurrency = 5`, tổng account reserved `= 7 <= 10` (tính qua `lambda:GetAccountSettings`: `ConcurrentExecutions = 400`, `UnreservedConcurrentExecutions = 393`, `otherFunctionsReserved = 0`).
4. **Security audit và Secret scan:**
   - [W3-09-security-audit_logs.txt](../../evidence/week-03/W3-09/W3-09-security-audit_logs.txt) và [W3-09-final-security-audit_logs.txt](../../evidence/week-03/W3-09/W3-09-final-security-audit_logs.txt): **`W3-09 SECURITY AUDIT PASS`**, `findings = []`, `liveThrottling429Test = "NOT_RUN"`.
   - Secret scan trên CloudShell ([W3-09-secret-scan_logs.txt](../../evidence/week-03/W3-09/W3-09-secret-scan_logs.txt)): **`PASS`**, `scannedFiles = 209`, `scannedZips = 2`, `scannedZipMembers = 7812`, `hits = []`; ghi nhận giới hạn `gitEnumeration = "UNAVAILABLE"` vì thư mục giải nén trên CloudShell là source archive không có `.git` (trên repository Git local chạy với `gitEnumeration = "OK"`, `hits = []`).
   - **Giới hạn least privilege của `LabRole`:** AWS Learner Lab bắt buộc dùng chung `LabRole` và cấm tạo/sửa IAM user/role/policy, nên không thể tách hai execution role least-privilege riêng cho API Lambda và Consumer Lambda. Rủi ro được giảm thiểu bằng `AWS_IAM` trên HTTP API, không bật Function URL, validate input/schema, conditional write `attribute_not_exists(orderId)`, sanitize lỗi và giới hạn concurrency.

## 3. Kết quả thực nghiệm AWS Learner Lab (21/12/2026)

### 3.1. TC05 — Concurrent Duplicate (10 yêu cầu đồng thời)

| Lượt | Run ID | Chế độ | Git SHA | Kết quả | Chi tiết thực tế |
|---|---|---|---|---|---|
| Attempt01 | `W309-20261221024345` | `strict` | `5e301acf` | **FAIL** (`Exit code: 1`) | 10 POST đồng thời nhận `2` HTTP `202` và `8` HTTP `503 Service Unavailable` do API Lambda `reservedConcurrency = 2` (xác nhận qua `AWS/Lambda Throttles`, **không** đánh đồng với HTTP `429`); DynamoDB `processingCount = 1`, `totalAmount = 300000`; giữ nguyên evidence FAIL; cleanup **PASS** |
| Attempt02 | `W309-20261221025633` | `client-retry` | `3e549cab` | **PASS** (`Exit code: 0`) | 10 logical requests đồng thời: `initialAccepted = 2/10 (20%)`, `finalAccepted = 10/10 (100%)`, `totalAttempts = 29`, `totalRetries = 19`, `distinctSuccessMessageIds = 10`, `executedCreated = 1`, `inProgressRetriesObserved = 2`, `processingCount = 1`, `totalAmount = 300000`, source queue & DLQ rỗng; cleanup **PASS** |

- **Lưu ý diễn giải:** **Không** đánh đồng `TC05 client-retry PASS` với `TC05 strict concurrent PASS` (10/10 chấp nhận ngay lần đầu). Ở giới hạn `reservedConcurrency = 2` của API Lambda theo thiết kế Learner Lab, kết quả `initialAccepted = 2/10` phản ánh đúng giới hạn đồng thời ở tầng ingress, trong khi lớp xử lý bất đồng bộ + Idempotency đảm bảo 10/10 duplicate sau bounded retry chỉ tạo đúng **1** business side effect.
- Minh chứng chính: [W3-09-TC05-attempt01-verification-failed_logs.txt](../../evidence/week-03/W3-09/W3-09-TC05-attempt01-verification-failed_logs.txt), [W3-09-TC05-api-Throttles-diagnostics_logs.txt](../../evidence/week-03/W3-09/W3-09-TC05-api-Throttles-diagnostics_logs.txt), [W3-09-TC05-attempt01-dynamodb_logs.txt](../../evidence/week-03/W3-09/W3-09-TC05-attempt01-dynamodb_logs.txt), [W3-09-TC05-attempt02-run_logs.txt](../../evidence/week-03/W3-09/W3-09-TC05-attempt02-run_logs.txt), [W3-09-TC05-attempt02-verification_logs.txt](../../evidence/week-03/W3-09/W3-09-TC05-attempt02-verification_logs.txt).

### 3.2. TC08 — Controlled Post-Write Exception sau ghi `Orders`

| Lượt | Run ID | Git SHA | Kết quả | Chi tiết thực tế |
|---|---|---|---|---|
| Attempt01 | `W309-20261221030258` | `3e549cab` | **VERIFY FAIL** (`Exit code: 1`) | Verifier cũ đòi `recordErrors` trong Lambda Invoke response payload, trong khi Lambda `nodejs22.x` chỉ trả generic `FullBatchFailureError` envelope ở payload và ghi `recordErrors` sanitized trong CloudWatch runtime `Invoke Error` ([W3-09-TC08-attempt01-conflict-diagnostics_logs.txt](../../evidence/week-03/W3-09/W3-09-TC08-attempt01-conflict-diagnostics_logs.txt)); giữ nguyên kết quả lịch sử FAIL; cleanup **PASS** |
| Attempt02 | `W309-20261221032505` | `58699ad6` | **PREFLIGHT / RUN / VERIFY / CLEANUP PASS** | Cùng `messageId = 13c3af30-868b-4221-a68e-28d944516270`: attempt 1 (`requestId = acc39062-...`) ghi `EXECUTED(created=true)` → `FAILED(SimulatedPostWriteCrashError)`; retry attempt 2 (`requestId = ce0d1aa7-...`) chạy `EXECUTED(created=false)` → `SUCCESS`; `processingCount = 1`, `payloadFingerprint` giữ nguyên; direct conflict (`requestId = 8aad17c9-...`) bị chặn (`IdempotencyValidationError`), `verificationMode = nested_record_errors_verified`, `nestedRecordErrorsPresent = true`, `nestedRecordErrorsVerified = true`, `nestedRecordErrorsSource = runtime_log`, `leakedSensitiveFields = []`; queues rỗng |

- **Phân biệt rõ:** TC08 thực nghiệm **controlled post-write exception** (`SimulatedPostWriteCrashError` ngay sau `saveOnceWithOutcome`), **không** phải hard runtime crash (`SIGKILL` hoặc `OOM`).
- Minh chứng chính: [W3-09-TC08-attempt01-failed_logs.txt](../../evidence/week-03/W3-09/W3-09-TC08-attempt01-failed_logs.txt), [W3-09-TC08-attempt01-conflict-diagnostics_logs.txt](../../evidence/week-03/W3-09/W3-09-TC08-attempt01-conflict-diagnostics_logs.txt), [W3-09-TC08-attempt01-dynamodb_logs.txt](../../evidence/week-03/W3-09/W3-09-TC08-attempt01-dynamodb_logs.txt), [W3-09-TC08-attempt02-verification_logs.txt](../../evidence/week-03/W3-09/W3-09-TC08-attempt02-verification_logs.txt).

### 3.3. TC15 — Integration và Security

- **Run ID:** `W309-20261221033144` (Git SHA `58699ad6`) — **PREFLIGHT, RUN, VERIFY và CLEANUP đều PASS** (`Exit code: 0`).
- **Kết quả HTTP và nghiệp vụ:**
  - Unsigned `GET /health` và `POST /orders`: **HTTP `403`** (bị từ chối bởi `AWS_IAM`).
  - Signed `GET /health`: **HTTP `200`**.
  - Invalid `POST /orders` (`quantity = 0`): **HTTP `400`** (không lưu vào DynamoDB).
  - Valid `POST /orders` (`W309-20261221033144-E2E`): **HTTP `202`**.
  - Missing `GET /orders/W309-20261221033144-MISSING`: **HTTP `404`**.
  - Valid `GET /orders/W309-20261221033144-E2E`: **HTTP `200`** (`PROCESSED`).
  - Duplicate `POST /orders`: **HTTP `202`**, DynamoDB giữ `processingCount = 1`, `payloadFingerprint` không đổi.
  - Direct conflict (`requestId = 974e01c6-...`): bị chặn (`IdempotencyValidationError`), `nested_record_errors_verified` (`nestedRecordErrorsSource = runtime_log`), `0` trường nhạy cảm bị rò.
  - **7 EMF metrics quan sát được trên log stream của workload (`2026/12/21/[$LATEST]de604815...`):** `DuplicateOrders`, `OrderConflicts`, `OrderErrors`, `OrderRetries`, `OrdersProcessed`, `OrdersReceived`, `ProcessingDuration`.
  - Source queue & DLQ rỗng; `SECURITY AUDIT PASS`; `liveThrottling429Test = "NOT_RUN"`.
- **Phân biệt với evidence lịch sử:** Retry/backoff (`evidence/week-03/W3-03/`), DLQ & native redrive (`evidence/week-03/W3-04/`), Partial Batch Failure (`evidence/week-03/W3-05/`), Metrics (`evidence/week-03/W3-07/`) và Dashboard/Alarms (`evidence/week-03/W3-08/`) là evidence lịch sử tái sử dụng tham chiếu; TC15 trên đây là kết quả thực nghiệm mới ngày `2026-12-21`.
- Minh chứng chính: [W3-09-TC15-preflight_logs.txt](../../evidence/week-03/W3-09/W3-09-TC15-preflight_logs.txt), [W3-09-TC15-run_logs.txt](../../evidence/week-03/W3-09/W3-09-TC15-run_logs.txt), [W3-09-TC15-verification_logs.txt](../../evidence/week-03/W3-09/W3-09-TC15-verification_logs.txt), [W3-09-TC15-cleanup_logs.txt](../../evidence/week-03/W3-09/W3-09-TC15-cleanup_logs.txt).

## 4. Redeploy tại chỗ và Cleanup cuối phiên

### 4.1. Redeploy tại chỗ

- Redeploy dry-run ([W3-09-redeploy-dry-run_logs.txt](../../evidence/week-03/W3-09/W3-09-redeploy-dry-run_logs.txt)), redeploy apply ([W3-09-redeploy_logs.txt](../../evidence/week-03/W3-09/W3-09-redeploy_logs.txt)), final verification ([W3-09-final-verification_logs.txt](../../evidence/week-03/W3-09/W3-09-final-verification_logs.txt)) và final security audit ([W3-09-final-security-audit_logs.txt](../../evidence/week-03/W3-09/W3-09-final-security-audit_logs.txt)) với Git SHA `58699ad6` đều **PASS** (`Exit code: 0`).
- **Phân biệt phạm vi:** Phép thử redeploy trên là **cập nhật idempotent tại chỗ** (`--allow-existing-update`) trên stack hiện hữu; **chưa thực hiện fresh deployment từ trạng thái AWS trống hoàn toàn** sau khi cleanup (`NOT_RUN` trên AWS; đường tạo mới đã có regression test mock tại `tests/test_improved_aws.py`).

### 4.2. Cleanup toàn bộ tài nguyên dự án

- **W3-08 monitoring cleanup:** dry-run ([W3-09-monitoring-cleanup-dry-run_logs.txt](../../evidence/week-03/W3-09/W3-09-monitoring-cleanup-dry-run_logs.txt)) và apply ([W3-09-monitoring-cleanup_logs.txt](../../evidence/week-03/W3-09/W3-09-monitoring-cleanup_logs.txt)) **PASS**; [W3-09-final-monitoring-manifest.json](../../evidence/week-03/W3-09/W3-09-final-monitoring-manifest.json) ghi `status: CLEANED`.
- **W3-09 full cleanup:** dry-run ([W3-09-cleanup-dry-run_logs.txt](../../evidence/week-03/W3-09/W3-09-cleanup-dry-run_logs.txt)) và apply ([W3-09-cleanup_logs.txt](../../evidence/week-03/W3-09/W3-09-cleanup_logs.txt)) **PASS**; [W3-09-final-deployment-manifest.json](../../evidence/week-03/W3-09/W3-09-final-deployment-manifest.json) ghi `status: CLEANED`.
- **Kiểm kê sau cleanup:** [W3-09-post-cleanup-inventory_logs.txt](../../evidence/week-03/W3-09/W3-09-post-cleanup-inventory_logs.txt) xác nhận toàn bộ API Gateway, API/Consumer Lambda, SQS/DLQ, DynamoDB Orders/Idempotency, ESM, CloudWatch Log Groups, Dashboard và Alarms đã được xóa (`false` / rỗng), source queue và DLQ rỗng trước khi xóa (không `purge_queue`), `totalReserved = 0`.
- **Ngân sách hiển thị:** [01-w3-09-lab-budget.png](../../evidence/week-03/W3-09/01-w3-09-lab-budget.png) và [30-w3-09-final-budget.png](../../evidence/week-03/W3-09/30-w3-09-final-budget.png) hiển thị `$0 of $50` đầu/cuối phiên; không khẳng định chi phí AWS thực tế tuyệt đối bằng `0` do độ trễ cập nhật thanh toán Learner Lab.

## 5. Rà soát mã nguồn Hotfix03 và hạn chế còn lại

- Đã rà soát độc lập `scripts/test_w3_09_integration.py` và `tests/test_w3_09_integration.py`:
  - Hỗ trợ đúng generic `FullBatchFailureError` của Lambda `nodejs22.x` mà không nới lỏng bảo mật; trích xuất và xác minh `recordErrors` từ runtime `Invoke Error` log; tự động polling CloudWatch theo `requestId` khi `Tail` thiếu bằng chứng; từ chối unsanitized error, nhạy cảm, sai `requestId`/`runId`, thiếu `FunctionError`, lỗi không phải conflict và thiếu bằng chứng (`INCONCLUSIVE/FAIL`).
- **Hạn chế còn lại:**
  1. `liveThrottling429Test = NOT_RUN` (chỉ kiểm tra cấu hình `rate=5, burst=10`, không flood API).
  2. Fresh deployment từ trạng thái AWS hoàn toàn trống sau cleanup: `NOT_RUN` trên AWS (đã kiểm thử in-place redeploy trên AWS và mock fresh deploy).
  3. TC05 `strict` (không retry) `FAIL` ở giới hạn `reservedConcurrency = 2` của API Lambda (`2/10` HTTP `202`, `8/10` HTTP `503`); biến thể `client-retry` đạt `10/10` cuối cùng với đúng `1` side effect.
  4. TC08 kiểm thử controlled post-write exception, không phải hard runtime crash (`SIGKILL`/`OOM`).
  5. Secret scan trên CloudShell có `gitEnumeration = UNAVAILABLE` do giải nén source archive không kèm `.git`.
  6. 45 ảnh Console/CloudShell và `W3-09-preflight-attempt01-failed_logs.txt` chứa email phiên Learner Lab nên giữ riêng tư trong backup (không push công khai); thiếu ảnh chụp số 28 (bù bằng cleanup log, final manifests `CLEANED` và log post-cleanup inventory).

## 6. Ma trận tiêu chí nghiệm thu Issue #26 (đối chiếu `docs/TASK_BREAKDOWN.md`)

| Tiêu chí gốc của Issue #26 / `TASK_BREAKDOWN.md` | Trạng thái | Căn cứ |
|---|---|---|
| Kiểm soát quyền (`LabRole`, `AWS_IAM`), throttling config (`5/10`), encryption SQS/DynamoDB, concurrency (`7 <= 10`), không secrets, giải thích giới hạn least privilege | **PASS** *(live HTTP 429: `NOT_RUN`)* | `W3-09-final-security-audit_logs.txt`, `W3-09-secret-scan_logs.txt` |
| Script tái triển khai & cleanup toàn bộ Improved + README có hướng dẫn; thực nghiệm trên Learner Lab | **PASS** *(in-place redeploy & full cleanup `CLEANED`; fresh deploy sau xóa: `NOT_RUN`)* | `W3-09-redeploy_logs.txt`, `W3-09-cleanup_logs.txt`, `W3-09-post-cleanup-inventory_logs.txt`, `README.md` |
| TC05 — 10 yêu cầu trùng đồng thời chỉ tạo 1 side effect | **PASS (`client-retry`)**; `strict`: **FAIL** do `API reservedConcurrency=2` | `W3-09-TC05-attempt01-verification-failed_logs.txt`, `W3-09-TC05-attempt02-verification_logs.txt` |
| TC08 — Crash sau write không lặp side effect khi retry | **PASS (controlled post-write exception)**; hard crash: **`NOT_RUN`** | `W3-09-TC08-attempt02-verification_logs.txt`, `W3-09-TC08-attempt01-conflict-diagnostics_logs.txt` |
| TC15 — Tích hợp toàn hệ thống & bảo mật | **PASS** | `W3-09-TC15-verification_logs.txt` |
| Evidence, worklog và AI disclosure | **PASS** (`180` phút, `58` tệp công khai sạch PII + `46` tệp giữ riêng tư; AI disclosure `AI-11`/`AI-12`: **`APPROVED`**, 21/12/2026) | `evidence/week-03/W3-09/README.md`, `docs/worklogs/week-03-y0unglewis.md`, `docs/ai-logs/week-03.md` |
| Cố định tag `v0.2.0-reliable` | **PENDING** (sau PR `feature` → `develop` → release PR `develop` → `main` theo `CONTRIBUTING.md`) | Chờ sinh viên hoàn tất PR và quy trình release lên `main` |
