# Chỉ mục minh chứng công khai W3-09 — Bảo mật, tích hợp, tái triển khai và dọn dẹp

- **Issue:** [#26](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/26)
- **Account / Region:** `507796976785` / `us-east-1`
- **Ngày thực nghiệm AWS:** `2026-12-21` (UTC `02:21–04:00`, tức `09:20–11:01` UTC+7)
- **Tổng số tệp minh chứng công khai sạch PII trong thư mục này (không tính tệp README này):** **58 tệp** gồm **2 ảnh PNG**, **52 tệp log TXT** và **4 tệp JSON manifest** (`0` tệp rỗng, `0` secrets, `0` PII).

## Rà soát quyền riêng tư (Privacy Review) và minh chứng lưu riêng tư

Repository này là **public** (theo `SECURITY.md` và `AGENTS.md`). Toàn bộ minh chứng đã được rà soát PII độc lập trước khi công khai, **không crop và không chỉnh sửa ảnh gốc**:

- **46 tệp chứa địa chỉ email sinh viên được giữ nguyên bản trong backup riêng tư (không đưa lên GitHub public):**
  1. **45 ảnh PNG AWS Console / CloudShell (`02` đến `29`):** Góc trên bên phải thanh tài khoản AWS Console hiển thị tên phiên Learner Lab chứa địa chỉ email sinh viên (`voclabs/<user>=<email>`). Không crop/sửa ảnh gốc; toàn bộ 45 ảnh nguyên bản được lưu trong gói riêng tư `W3-09.zip` (`SHA256: 045A086C9248337C8C64D06BFE68C292000259EF1833EE2EC38A524D531C740A`) để nộp riêng cho GVHD khi cần, và được thay thế công khai bằng các tệp log CLI/CloudShell và manifest sạch PII tương ứng bên dưới.
  2. **1 tệp log (`W3-09-preflight-attempt01-failed_logs.txt`):** Thông báo `AccessDeniedException` từ AWS STS có chứa địa chỉ email sinh viên trong assumed-role ARN (`voclabs/<user>=<email>`). Bản gốc giữ trong backup riêng tư; sự kiện blocker `Pvoclabs1` trên `RoleCreationFunction` được đối chiếu công khai qua [W3-09-hotfix-verification_logs.txt](W3-09-hotfix-verification_logs.txt) (Hotfix01 `5e301acf`) và [W3-09-preflight_logs.txt](W3-09-preflight_logs.txt).
- **2 tệp trùng đã loại:**
  1. `12g-w3-09-tc05-attempt02-preflight.png` — trùng `12e-w3-09-tc05-attempt01-cleanup.png`; thay bằng [W3-09-TC05-attempt02-preflight_logs.txt](W3-09-TC05-attempt02-preflight_logs.txt).
  2. `W3-09-TC08-verification_logs.txt` — trùng [W3-09-TC08-attempt01-failed_logs.txt](W3-09-TC08-attempt01-failed_logs.txt).
- **Bảo toàn lịch sử provenance:** Giữ cả [W3-09-deployment-manifest-before-hotfix02.json](W3-09-deployment-manifest-before-hotfix02.json) và [W3-09-deployment-manifest-before-hotfix03.json](W3-09-deployment-manifest-before-hotfix03.json).
- **Thiếu ảnh chụp số 28 (full cleanup):** Không tạo ảnh giả; bước full cleanup được chứng minh đầy đủ bằng [W3-09-cleanup_logs.txt](W3-09-cleanup_logs.txt), [W3-09-final-deployment-manifest.json](W3-09-final-deployment-manifest.json) (`CLEANED`), [W3-09-final-monitoring-manifest.json](W3-09-final-monitoring-manifest.json) (`CLEANED`) và [W3-09-post-cleanup-inventory_logs.txt](W3-09-post-cleanup-inventory_logs.txt).
- **Gói sao lưu trước cleanup (lưu ngoại tuyến, không đưa lên public repo):** `W3-09-evidence-before-cleanup.tar.gz` (`SHA256: 4EDEED2A50DD42714A0A0819BBA51B0E3DCA775B952E6A38164961D868335D5F`, 68 tệp; gồm 198 API log events, 613 Consumer log events, 30 Orders records, 14 Idempotency records).

## Bảng chỉ mục 58 tệp minh chứng công khai

### 1. Ngân sách, artifacts, preflight, secret scan, migration và triển khai ban đầu (14 tệp)

| Tệp minh chứng | Loại | Giai đoạn / Test case | Nội dung chứng minh |
|---|---|---|---|
| [01-w3-09-lab-budget.png](01-w3-09-lab-budget.png) | PNG | Chuẩn bị phiên | Ngân sách Learner Lab hiển thị đầu phiên `$0 of $50` (`2026-12-21 09:20` UTC+7, không chứa PII) |
| [W3-09-artifact-verification_logs.txt](W3-09-artifact-verification_logs.txt) | TXT | Provenance / Artifacts | Đối chiếu Git SHA và checksum Base64 của `improved-api.zip` (`FLxO0GVH...`) và `improved-consumer.zip` (`L+udhldx...`) |
| [W3-09-hotfix-verification_logs.txt](W3-09-hotfix-verification_logs.txt) | TXT | Hotfix01 (`5e301acf`) | Xác minh cập nhật Hotfix01 chuyển sang `lambda:GetAccountSettings` sau blocker `Pvoclabs1` trên `RoleCreationFunction` |
| [W3-09-preflight_logs.txt](W3-09-preflight_logs.txt) | TXT | Preflight PASS | Log preflight chỉ đọc PASS (`Exit code: 0`), `totalReserved=7 <= 10`, phát hiện 2 legacy log groups |
| [W3-09-secret-scan_logs.txt](W3-09-secret-scan_logs.txt) | TXT | Security / Secret scan | Log `W3-09 SECRET SCAN PASS` (`209` files, `2` ZIPs, `7812` members, `hits=[]`, `gitEnumeration=UNAVAILABLE`) |
| [W3-09-log-migration-dry-run_logs.txt](W3-09-log-migration-dry-run_logs.txt) | TXT | Log migration dry-run | Log `W3-09 MIGRATE-LOGS DRY-RUN` (chỉ đọc, chưa thay đổi AWS) |
| [W3-09-log-migration_logs.txt](W3-09-log-migration_logs.txt) | TXT | Log migration apply | Log `W3-09 MIGRATE-LOGS PASS` — chỉ gắn ownership tags, giữ nguyên retention và dữ liệu log |
| [W3-09-deploy-dry-run_logs.txt](W3-09-deploy-dry-run_logs.txt) | TXT | Deploy dry-run | Log `W3-09 DEPLOY DRY-RUN` (`Exit code: 0`) |
| [W3-09-deploy_logs.txt](W3-09-deploy_logs.txt) | TXT | Deploy apply | Log `W3-09 DEPLOY PASS` cập nhật tại chỗ stack Improved (`5e301acf`, `Exit code: 0`) |
| [W3-09-verification_logs.txt](W3-09-verification_logs.txt) | TXT | Stack verification | Log `W3-09 VERIFY PASS` toàn bộ cấu hình stack (`Exit code: 0`) |
| [W3-09-security-audit_logs.txt](W3-09-security-audit_logs.txt) | TXT | Security audit | Log `W3-09 SECURITY AUDIT PASS` (`findings=[]`, `AWS_IAM`, throttling `5/10`, `liveThrottling429Test=NOT_RUN`) |
| [W3-09-deployment-manifest-before-hotfix02.json](W3-09-deployment-manifest-before-hotfix02.json) | JSON | Provenance | Snapshot manifest `COMPLETE` trước Hotfix02 (`5e301acf`) |
| [W3-09-deployment-manifest-before-hotfix03.json](W3-09-deployment-manifest-before-hotfix03.json) | JSON | Provenance | Snapshot manifest `COMPLETE` trước Hotfix03 (`5e301acf`) |
| [30-w3-09-final-budget.png](30-w3-09-final-budget.png) | PNG | Ngân sách cuối phiên | Ảnh Learner Lab hiển thị `$0 of $50` cuối phiên (`2026-12-21 11:01` UTC+7, không chứa PII; không khẳng định chi phí thực tế bằng 0) |

### 2. TC05 — Concurrent Duplicate (17 tệp)

| Tệp minh chứng | Loại | Giai đoạn / Test case | Nội dung chứng minh |
|---|---|---|---|
| [W3-09-TC05-preflight_logs.txt](W3-09-TC05-preflight_logs.txt) | TXT | TC05 attempt01 preflight | Preflight chỉ đọc cho `W309-20261221024345` PASS |
| [W3-09-TC05-run_logs.txt](W3-09-TC05-run_logs.txt) | TXT | TC05 attempt01 run | 10 POST đồng thời `strict`: `[503, 503, 503, 503, 503, 202, 202, 503, 503, 503]` |
| [W3-09-TC05-attempt01-verification-failed_logs.txt](W3-09-TC05-attempt01-verification-failed_logs.txt) | TXT | TC05 attempt01 verify (FAIL) | Log verify `strict` FAIL (`Exit code: 1`), bảo toàn đầy đủ 8 HTTP `503` |
| [W3-09-TC05-api-diagnostics_logs.txt](W3-09-TC05-api-diagnostics_logs.txt) | TXT | TC05 attempt01 diagnostics | Chẩn đoán CloudWatch Logs API Lambda trong attempt01 |
| [W3-09-TC05-api-Invocations-diagnostics_logs.txt](W3-09-TC05-api-Invocations-diagnostics_logs.txt) | TXT | TC05 attempt01 diagnostics | Metric `AWS/Lambda Invocations` của API Lambda |
| [W3-09-TC05-api-Throttles-diagnostics_logs.txt](W3-09-TC05-api-Throttles-diagnostics_logs.txt) | TXT | TC05 attempt01 diagnostics | Metric `AWS/Lambda Throttles` xác nhận `503` do `API reservedConcurrency=2` |
| [W3-09-TC05-api-Errors-diagnostics_logs.txt](W3-09-TC05-api-Errors-diagnostics_logs.txt) | TXT | TC05 attempt01 diagnostics | Metric `AWS/Lambda Errors` của API Lambda |
| [W3-09-TC05-attempt01-dynamodb_logs.txt](W3-09-TC05-attempt01-dynamodb_logs.txt) | TXT | TC05 attempt01 diagnostics | `GetItem` xác nhận `W309-20261221024345-DUP10` có `processingCount=1`, `totalAmount=300000` |
| [W3-09-TC05-attempt01-consumer-diagnostics_logs.txt](W3-09-TC05-attempt01-consumer-diagnostics_logs.txt) | TXT | TC05 attempt01 diagnostics | Log Consumer cho attempt01 |
| [W3-09-TC05-attempt01-cleanup_logs.txt](W3-09-TC05-attempt01-cleanup_logs.txt) | TXT | TC05 attempt01 cleanup | Log `W3-09 TC05 CLEANUP PASS` (`Exit code: 0`) |
| [W3-09-hotfix02-verification_logs.txt](W3-09-hotfix02-verification_logs.txt) | TXT | Hotfix02 (`3e549cab`) | Xác minh script Hotfix02 bổ sung biến thể `client-retry` |
| [W3-09-hotfix02-secret-scan_logs.txt](W3-09-hotfix02-secret-scan_logs.txt) | TXT | Hotfix02 (`3e549cab`) | Log `secret-scan` PASS sau Hotfix02 |
| [W3-09-hotfix02-stack-verification_logs.txt](W3-09-hotfix02-stack-verification_logs.txt) | TXT | Hotfix02 (`3e549cab`) | Log verify stack PASS sau Hotfix02 |
| [W3-09-TC05-attempt02-preflight_logs.txt](W3-09-TC05-attempt02-preflight_logs.txt) | TXT | TC05 attempt02 preflight | Preflight PASS cho `W309-20261221025633` (thay thế ảnh trùng `12g`) |
| [W3-09-TC05-attempt02-run_logs.txt](W3-09-TC05-attempt02-run_logs.txt) | TXT | TC05 attempt02 run | `client-retry`: `initialAccepted=2/10 (20%)`, `finalAccepted=10/10 (100%)`, `totalAttempts=29`, `totalRetries=19` |
| [W3-09-TC05-attempt02-verification_logs.txt](W3-09-TC05-attempt02-verification_logs.txt) | TXT | TC05 attempt02 verify (PASS) | `W3-09 TC05 (CLIENT-RETRY) VERIFY PASS`: `10` distinct SUCCESS, `executedCreated=1`, `processingCount=1`, queues rỗng |
| [W3-09-TC05-attempt02-cleanup_logs.txt](W3-09-TC05-attempt02-cleanup_logs.txt) | TXT | TC05 attempt02 cleanup | Log `W3-09 TC05 CLEANUP PASS` (`Exit code: 0`) |

### 3. TC08 — Controlled Post-Write Exception (12 tệp)

| Tệp minh chứng | Loại | Giai đoạn / Test case | Nội dung chứng minh |
|---|---|---|---|
| [W3-09-TC08-preflight_logs.txt](W3-09-TC08-preflight_logs.txt) | TXT | TC08 attempt01 preflight | Preflight chỉ đọc cho `W309-20261221030258` PASS |
| [W3-09-TC08-run_logs.txt](W3-09-TC08-run_logs.txt) | TXT | TC08 attempt01 run | Gửi đơn `W309-20261221030258-FAULT` và thực thi conflict check |
| [W3-09-TC08-attempt01-failed_logs.txt](W3-09-TC08-attempt01-failed_logs.txt) | TXT | TC08 attempt01 verify (FAIL) | Log verify FAIL (`Exit code: 1`) do verifier cũ không xử lý generic `FullBatchFailureError` envelope của Node.js 22.x |
| [W3-09-TC08-attempt01-conflict-diagnostics_logs.txt](W3-09-TC08-attempt01-conflict-diagnostics_logs.txt) | TXT | TC08 attempt01 diagnostics | CloudWatch Logs `requestId=b5686a11-...` xác nhận runtime `Invoke Error` có `recordErrors` sanitized `"Order processing failed."` |
| [W3-09-TC08-attempt01-dynamodb_logs.txt](W3-09-TC08-attempt01-dynamodb_logs.txt) | TXT | TC08 attempt01 diagnostics | `GetItem` xác nhận `processingCount=1`, payload không bị ghi đè |
| [W3-09-TC08-attempt01-consumer-diagnostics_logs.txt](W3-09-TC08-attempt01-consumer-diagnostics_logs.txt) | TXT | TC08 attempt01 diagnostics | Log Consumer xác nhận chuỗi post-write exception và retry |
| [W3-09-TC08-attempt01-cleanup_logs.txt](W3-09-TC08-attempt01-cleanup_logs.txt) | TXT | TC08 attempt01 cleanup | Log `W3-09 TC08 CLEANUP PASS` (`Exit code: 0`) |
| [W3-09-hotfix03-verification_logs.txt](W3-09-hotfix03-verification_logs.txt) | TXT | Hotfix03 (`58699ad6`) | Xác minh Hotfix03 cập nhật verifier `FullBatchFailureError` |
| [W3-09-TC08-attempt02-preflight_logs.txt](W3-09-TC08-attempt02-preflight_logs.txt) | TXT | TC08 attempt02 preflight | Preflight PASS cho `W309-20261221032505` |
| [W3-09-TC08-attempt02-run_logs.txt](W3-09-TC08-attempt02-run_logs.txt) | TXT | TC08 attempt02 run | Run TC08 attempt02 PASS (`Exit code: 0`) |
| [W3-09-TC08-attempt02-verification_logs.txt](W3-09-TC08-attempt02-verification_logs.txt) | TXT | TC08 attempt02 verify (PASS) | `W3-09 TC08 VERIFY PASS`: `EXECUTED(created=true)` → `SimulatedPostWriteCrashError` → retry `attempt=2` `EXECUTED(created=false)` → `SUCCESS`, `processingCount=1`, `nested_record_errors_verified` (`runtime_log`), `0` leaks |
| [W3-09-TC08-attempt02-cleanup_logs.txt](W3-09-TC08-attempt02-cleanup_logs.txt) | TXT | TC08 attempt02 cleanup | Log `W3-09 TC08 CLEANUP PASS` (`Exit code: 0`) |

### 4. TC15 — Tích hợp toàn hệ thống và bảo mật (4 tệp)

| Tệp minh chứng | Loại | Giai đoạn / Test case | Nội dung chứng minh |
|---|---|---|---|
| [W3-09-TC15-preflight_logs.txt](W3-09-TC15-preflight_logs.txt) | TXT | TC15 preflight | Preflight PASS cho `W309-20261221033144` |
| [W3-09-TC15-run_logs.txt](W3-09-TC15-run_logs.txt) | TXT | TC15 run | Hoàn tất workload tích hợp TC15 (`Exit code: 0`) |
| [W3-09-TC15-verification_logs.txt](W3-09-TC15-verification_logs.txt) | TXT | TC15 verify (PASS) | `W3-09 TC15 VERIFY PASS`: unsigned `403`/`403`, signed `200`/`400`/`202`/`404`/`200`/`202`, `processingCount=1`, conflict `nested_record_errors_verified` (`runtime_log`), 7 EMF metrics, `SECURITY AUDIT PASS`, `liveThrottling429Test=NOT_RUN` |
| [W3-09-TC15-cleanup_logs.txt](W3-09-TC15-cleanup_logs.txt) | TXT | TC15 cleanup | Log `W3-09 TC15 CLEANUP PASS` (`Exit code: 0`) |

### 5. Redeploy tại chỗ, nghiệm thu cuối và Cleanup toàn bộ tài nguyên (11 tệp)

| Tệp minh chứng | Loại | Giai đoạn / Test case | Nội dung chứng minh |
|---|---|---|---|
| [W3-09-redeploy-dry-run_logs.txt](W3-09-redeploy-dry-run_logs.txt) | TXT | Redeploy dry-run | Log `W3-09 DEPLOY DRY-RUN` cập nhật tại chỗ với SHA `58699ad6` |
| [W3-09-redeploy_logs.txt](W3-09-redeploy_logs.txt) | TXT | Redeploy apply | Log `W3-09 DEPLOY PASS` (`Exit code: 0`) |
| [W3-09-final-verification_logs.txt](W3-09-final-verification_logs.txt) | TXT | Final verification | Log `W3-09 VERIFY PASS` sau redeploy (`Exit code: 0`) |
| [W3-09-final-security-audit_logs.txt](W3-09-final-security-audit_logs.txt) | TXT | Final security audit | Log `W3-09 SECURITY AUDIT PASS` (`findings=[]`, `totalReserved=7 <= 10`, `liveThrottling429Test=NOT_RUN`) |
| [W3-09-monitoring-cleanup-dry-run_logs.txt](W3-09-monitoring-cleanup-dry-run_logs.txt) | TXT | Monitoring cleanup dry-run | Log dry-run xóa Dashboard và 2 Alarms W3-08 |
| [W3-09-monitoring-cleanup_logs.txt](W3-09-monitoring-cleanup_logs.txt) | TXT | Monitoring cleanup apply | Log `W3-08 CLEANUP PASS` (`Exit code: 0`) |
| [W3-09-final-monitoring-manifest.json](W3-09-final-monitoring-manifest.json) | JSON | Monitoring cleanup | Final monitoring manifest xác nhận `status: CLEANED` (`2026-12-21T03:57:52Z`) |
| [W3-09-cleanup-dry-run_logs.txt](W3-09-cleanup-dry-run_logs.txt) | TXT | Full cleanup dry-run | Log `W3-09 CLEANUP DRY-RUN` xác nhận source queue và DLQ đều rỗng |
| [W3-09-cleanup_logs.txt](W3-09-cleanup_logs.txt) | TXT | Full cleanup apply | Log `W3-09 CLEANUP PASS` (`Exit code: 0`), không `purge_queue`, xóa toàn bộ tài nguyên trong manifest |
| [W3-09-final-deployment-manifest.json](W3-09-final-deployment-manifest.json) | JSON | Full cleanup | Final deployment manifest xác nhận `status: CLEANED` (`2026-12-21T03:59:40Z`) |
| [W3-09-post-cleanup-inventory_logs.txt](W3-09-post-cleanup-inventory_logs.txt) | TXT | Post-cleanup inventory | Toàn bộ tài nguyên project `false`/rỗng, `totalReserved=0`, `Exit code: 0` |
