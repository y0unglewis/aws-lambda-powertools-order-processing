# Chỉ mục minh chứng W4-01 — Benchmark 10/100 events và tái kiểm chứng TC01–TC15

- **Issue:** [#27](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/27)
- **Account / Region:** `507796976785` / `us-east-1`
- **Ngày thực nghiệm AWS:** `2026-12-25` (`12:53–16:08` UTC, tức `19:53–23:08` UTC+7)
- **Gói archive gốc (lưu ngoại tuyến, không ghi đè):** `W4-01-final-evidence.tar.gz` (`244376` bytes, SHA256 `a2313bb4993d0914d0cdd32fdc714583a3b7090665e96ac1c9f248919ffdc9b2`, `145` tệp, `0` tệp rỗng, `0` secrets).
- **Minh chứng công khai W4-01:** **`173` tệp** gồm **`39` ảnh PNG gốc** (`01-w4-01-lab-budget.png` đến `35-w4-01-final-cleanup.png`, nguyên bản không crop/chỉnh sửa) và **`134` tệp** JSON, CSV, manifest, TXT tại `raw/` (trích xuất nguyên trạng từ `W4-01-final-evidence.tar.gz`, giữ nguyên cấu trúc tương đối bên trong `evidence/` của archive).

## 1. Chính sách quyền riêng tư, xác minh an toàn 39 ảnh gốc và dữ liệu ngoại tuyến

- **Xác nhận của chủ repository (`AGENTS.md`, `SECURITY.md`, `docs/AWS_LAB_RULES.md`):** Chủ repository cho phép công khai thông tin cá nhân của chính mình xuất hiện trong evidence học thuật phục vụ đồ án (họ tên, MSSV, email sinh viên, AWS Account ID, Learner Lab username, thông tin khóa học, IP nội bộ và đường dẫn máy cá nhân của chủ repo).
- **Kiểm tra an toàn (`39/39` ảnh PNG gốc):** Đã quét OCR toàn bộ `39` ảnh bằng WinRT OCR (`0` hits AWS credentials, `AKIA`/`ASIA`, `SecretAccessKey`, `SessionToken`, password, cookie, private key) và kiểm tra trực quan các ảnh tiêu biểu. Không vô hiệu hóa `secret-scan`.
- **Khôi phục đầy đủ `39` ảnh PNG gốc:** Đã gỡ quy tắc chặn `evidence/week-04/W4-01/*.png` khỏi `.gitignore` để công khai đầy đủ `39` ảnh nguyên bản cùng `134` tệp trong `raw/`.
- **Dữ liệu giữ ngoại tuyến (KHÔNG commit):**
  - Gói backup ZIP riêng tư `week-04-w4-01-private-pii-backup-20261225.zip` (`6,077,184` bytes, SHA256 `C094230ED7C34A6AE82A31BE47D8E0BB4D0589FB6C062511F3A26C81EBD0C827`) vẫn được lưu ngoại tuyến.
  - **`11` tệp raw dump dung lượng lớn được giữ ngoại tuyến trong `W4-01-final-evidence.tar.gz` (không đưa vào `raw/`):**
    - `baseline-resource-backup/` (`3` tệp): `api-cloudwatch-full.json` (`361` events), `consumer-cloudwatch-full.json` (`465` events), `orders-full.json` (`79` items).
    - `improved-resource-backup/` (`8` tệp): `api-cloudwatch-full.json` (`399` events), `consumer-cloudwatch-full.json` (`932` events), `orders-full.json` (`94` items), `idempotency-full.json` (`94` items), `dashboard.json`, `alarms.json`, `event-source-mapping.json`, `deployment-manifest.json`.

### 1.1. Chỉ mục 39 ảnh PNG gốc (`evidence/week-04/W4-01/`)

| Nhóm | Tệp ảnh PNG | Nội dung minh chứng |
|---|---|---|
| Ngân sách & Preflight | [01-w4-01-lab-budget.png](01-w4-01-lab-budget.png), [02-w4-01-fresh-preflight.png](02-w4-01-fresh-preflight.png) | Budget đầu phiên (`Used $0.1 of $50`); preflight stack trống (`totalReserved=0`) |
| Fresh Deploy Baseline | [03-w4-01-baseline-deploy.png](03-w4-01-baseline-deploy.png), [04-w4-01-baseline-stack-verification.png](04-w4-01-baseline-stack-verification.png) | Deploy Baseline (`v0.1.0-baseline`) và xác minh cấu hình stack |
| Benchmark Baseline 10 | [05-w4-01-baseline-10-preflight.png](05-w4-01-baseline-10-preflight.png), [06-w4-01-baseline-10-run.png](06-w4-01-baseline-10-run.png), [07-w4-01-baseline-10-verification.png](07-w4-01-baseline-10-verification.png), [08-w4-01-baseline-10-summary.png](08-w4-01-baseline-10-summary.png) | Preflight, run, verify và summary `baseline-10` |
| Benchmark Baseline 100 | [09-w4-01-baseline-100-preflight.png](09-w4-01-baseline-100-preflight.png), [10-w4-01-baseline-100-run.png](10-w4-01-baseline-100-run.png), [11-w4-01-baseline-100-verification.png](11-w4-01-baseline-100-verification.png), [12-w4-01-baseline-100-summary.png](12-w4-01-baseline-100-summary.png) | Preflight, run, verify và summary `baseline-100` |
| E2E & Cleanup Baseline | [13-w4-01-baseline-e2e.png](13-w4-01-baseline-e2e.png), [14-w4-01-baseline-benchmark-cleanup.png](14-w4-01-baseline-benchmark-cleanup.png), [15-w4-01-baseline-resource-backup.png](15-w4-01-baseline-resource-backup.png), [16-w4-01-baseline-cleanup-dry-run.png](16-w4-01-baseline-cleanup-dry-run.png), [17-w4-01-baseline-full-cleanup.png](17-w4-01-baseline-full-cleanup.png) | E2E Baseline (`TC01–04`), sao lưu và full cleanup Baseline |
| Fresh Deploy Improved | [18-w4-01-improved-fresh-preflight.png](18-w4-01-improved-fresh-preflight.png), [19-w4-01-improved-artifact-verification.png](19-w4-01-improved-artifact-verification.png), [20-w4-01-improved-deploy-dry-run.png](20-w4-01-improved-deploy-dry-run.png), [21-w4-01-improved-deploy.png](21-w4-01-improved-deploy.png), [22-w4-01-improved-stack-verification.png](22-w4-01-improved-stack-verification.png) | Preflight, artifact SHA256 `v0.2.0-reliable`, dry-run, deploy và verify stack |
| Benchmark Improved 10 | [23-w4-01-improved-10-preflight.png](23-w4-01-improved-10-preflight.png), [24-w4-01-improved-10-run.png](24-w4-01-improved-10-run.png), [25-w4-01-improved-10-verification.png](25-w4-01-improved-10-verification.png), [26-w4-01-improved-10-summary.png](26-w4-01-improved-10-summary.png), [27-w4-01-improved-10-error-diagnostics.png](27-w4-01-improved-10-error-diagnostics.png) | Preflight, run, verify, summary và chẩn đoán `IdempotencyAlreadyInProgressError` |
| Improved 100 & Compare | [28-w4-01-improved-100-and-comparison.png](28-w4-01-improved-100-and-comparison.png) | Run/verify `improved-100`, `compare-10` và `compare-100` |
| TC05, TC08, TC15 & Live 429 | [29a-w4-01-tc15-audit-incomplete.png](29a-w4-01-tc15-audit-incomplete.png), [29b-w4-01-improved-integration-summary.png](29b-w4-01-improved-integration-summary.png), [30-w4-01-live-throttle429.png](30-w4-01-live-throttle429.png) | TC15 attempt01 `INCOMPLETE`, TC05/08/15 PASS, Live HTTP `429` (`7×429`, `15×503`) |
| TC09–12 & TC14 | [31-w4-01-retry-dlq-redrive-summary.png](31-w4-01-retry-dlq-redrive-summary.png), [31b-w4-01-post-redrive-cleanup.png](31b-w4-01-post-redrive-cleanup.png), [32-w4-01-partial-batch-metrics-summary.png](32-w4-01-partial-batch-metrics-summary.png) | TC09, TC10, TC11, cleanup post-redrive, TC12 và TC14 |
| Resilience (`timeout10s`, `hardcrash`) | [33-w4-01-resilience-summary.png](33-w4-01-resilience-summary.png), [33b-w4-01-resilience-completed.png](33b-w4-01-resilience-completed.png), [33c-w4-01-hardcrash-diagnostics.png](33c-w4-01-hardcrash-diagnostics.png) | `timeout10s` PASS, `hardcrash` recovery PASS, `Runtime.ExitError` (thiếu `SIGKILL` marker) |
| Backup & Final Cleanup | [34-w4-01-final-evidence-backup.png](34-w4-01-final-evidence-backup.png), [35-w4-01-final-cleanup.png](35-w4-01-final-cleanup.png) | Sao lưu trước cleanup, `W3-09 CLEANUP PASS` (`totalReserved=0`) |

## 2. Provenance của 3 bộ mã nguồn/artifact trong phiên W4-01

| Phiên bản / Mục đích | Git Ref / SHA | API ZIP SHA256 Base64 | Consumer ZIP SHA256 Base64 |
|---|---|---|---|
| **Baseline** (fresh deploy, E2E, benchmark 10/100) | `v0.1.0-baseline` (`976ae65987735a91f88fc9af0faf98704e255950`) | `UrWIrxsJLbIHA6qbxRjRsaZSPA7CsKfDxnw7EO6jjUo=` | `QrcIH84mZ0YU17wVE4eDcKQ7CH3zcBm0v79Kv7caTls=` |
| **Improved** (fresh deploy, benchmark 10/100, TC05/08/09–12/14/15, `throttle429`) | `v0.2.0-reliable` (`f7e79f463904a652095f39be14683bdca53e35b0`) | `kAjFjFqsDTgp/p4f6E1VvB11IadQb+CsjcBAxmEVQNk=` | `44mrM+qLK73s9GTKqSUqclXhfqjxLeTkotmLTfwcjOA=` |
| **Fault-injection** (`timeout10s`, `hardcrash` — **không** phải `v0.2.0-reliable`) | Worktree `feature/w4-01-benchmark` (`HEAD=f9b8f4d05bb7ea6cd68f31b40269422f7c8fd48f`, `worktreeDirty=true`, `sourceSnapshotSha256=6073161dbed068fd03a9a5686d13eb64f5e874493b490a6acfcb203c1bf864c4`) | `r5p9jJaXSEUh48gXR+B0OrepPdc/TIctgi2q9jFLHNY=` | `2ZWwYlcuCBIMoq1zr7fPkf5kTAMiizaglkUCbSzEoaQ=` |

## 3. Chỉ mục minh chứng sạch PII (`raw/`)

### 3.1. Fresh Deploy, Stack Verification và Final Cleanup

| Nhóm | Tệp tiêu biểu | Nội dung chứng minh |
|---|---|---|
| Preflight & Deploy Baseline | [W4-01-fresh-preflight_logs.txt](raw/W4-01-fresh-preflight_logs.txt), [W4-01-baseline-deploy_logs.txt](raw/W4-01-baseline-deploy_logs.txt), [W4-01-baseline-stack-verification_logs.txt](raw/W4-01-baseline-stack-verification_logs.txt) | Stack trống (`totalReserved=0`), fresh deploy Baseline thành công (`j5ox5ta9wl`), ESM Disabled → Enabled |
| Cleanup Baseline | [W4-01-baseline-benchmark-cleanup_logs.txt](raw/W4-01-baseline-benchmark-cleanup_logs.txt), [W4-01-baseline-backup_logs.txt](raw/W4-01-baseline-backup_logs.txt), [W4-01-baseline-cleanup-dry-run_logs.txt](raw/W4-01-baseline-cleanup-dry-run_logs.txt), [W4-01-baseline-full-cleanup_logs.txt](raw/W4-01-baseline-full-cleanup_logs.txt) | Backup xong và xóa sạch toàn bộ tài nguyên Baseline |
| Preflight & Deploy Improved | [W4-01-improved-fresh-preflight_logs.txt](raw/W4-01-improved-fresh-preflight_logs.txt), [W4-01-improved-artifact-verification_logs.txt](raw/W4-01-improved-artifact-verification_logs.txt), [W4-01-improved-deploy-dry-run_logs.txt](raw/W4-01-improved-deploy-dry-run_logs.txt), [W4-01-improved-deploy_logs.txt](raw/W4-01-improved-deploy_logs.txt), [W4-01-improved-stack-verification_logs.txt](raw/W4-01-improved-stack-verification_logs.txt), [improved-deployment-manifest.json](raw/improved-deployment-manifest.json) | Xác minh SHA256 artifact `v0.2.0-reliable`, fresh deploy Improved (`totalReserved=7 <= 10`) |
| Final Cleanup & Post-Cleanup | [W4-01-improved-backup_logs.txt](raw/W4-01-improved-backup_logs.txt), [W4-01-final-cleanup-dry-run_logs.txt](raw/W4-01-final-cleanup-dry-run_logs.txt), [W4-01-final-cleanup_logs.txt](raw/W4-01-final-cleanup_logs.txt), [W4-01-final-post-cleanup_logs.txt](raw/W4-01-final-post-cleanup_logs.txt), [fault-deployment-manifest.json](raw/fault-deployment-manifest.json) | `W3-09 CLEANUP PASS`, inventory rỗng hoàn toàn, `totalReserved=0`, manifest `CLEANED` |
| Bundle hashes | [W4-01-audit-source-hash_logs.txt](raw/W4-01-audit-source-hash_logs.txt), [W4-01-resilience-bundle-hash_logs.txt](raw/W4-01-resilience-bundle-hash_logs.txt) | SHA256 của các gói source/script upload lên CloudShell |

### 3.2. Bốn nhóm Benchmark & hai Compare (`W4-02` sử dụng trực tiếp)

| Nhóm | Run ID | Thư mục / Tệp chính |
|---|---|---|
| Baseline 10 events | `W401-20261225130935` | [summary.json](raw/baseline-10/summary.json), [cloudwatch_metrics.json](raw/baseline-10/cloudwatch_metrics.json), [requests.csv](raw/baseline-10/requests.csv), [orders.csv](raw/baseline-10/orders.csv), [invocations.csv](raw/baseline-10/invocations.csv), [verification_logs.txt](raw/baseline-10/verification_logs.txt) |
| Improved 10 events | `W401-20261225141117` | [summary.json](raw/improved-10/summary.json), [cloudwatch_metrics.json](raw/improved-10/cloudwatch_metrics.json), [consumer-diagnostics.json](raw/improved-10/consumer-diagnostics.json), [requests.csv](raw/improved-10/requests.csv), [orders.csv](raw/improved-10/orders.csv), [invocations.csv](raw/improved-10/invocations.csv), [verification_logs.txt](raw/improved-10/verification_logs.txt) |
| Baseline 100 events | `W401-20261225132911` | [summary.json](raw/baseline-100/summary.json), [cloudwatch_metrics.json](raw/baseline-100/cloudwatch_metrics.json), [requests.csv](raw/baseline-100/requests.csv), [orders.csv](raw/baseline-100/orders.csv), [invocations.csv](raw/baseline-100/invocations.csv), [verification_logs.txt](raw/baseline-100/verification_logs.txt) |
| Improved 100 events | `W401-20261225142046` | [summary.json](raw/improved-100/summary.json), [cloudwatch_metrics.json](raw/improved-100/cloudwatch_metrics.json), [requests.csv](raw/improved-100/requests.csv), [orders.csv](raw/improved-100/orders.csv), [invocations.csv](raw/improved-100/invocations.csv), [verification_logs.txt](raw/improved-100/verification_logs.txt) |
| Compare 10 events | — | [comparison.json](raw/compare-10/comparison.json), [comparison.csv](raw/compare-10/comparison.csv), [comparison_logs.txt](raw/compare-10/comparison_logs.txt) |
| Compare 100 events | — | [comparison.json](raw/compare-100/comparison.json), [comparison.csv](raw/compare-100/comparison.csv), [comparison_logs.txt](raw/compare-100/comparison_logs.txt) |

### 3.3. Tái kiểm chứng TC01–TC15 & Resilience

| Kịch bản | Run ID | Minh chứng chính |
|---|---|---|
| Baseline E2E (TC01–04) | `W401-20261225134204` | [W4-01-baseline-e2e_logs.txt](raw/W4-01-baseline-e2e_logs.txt) |
| TC05 (`client-retry`) | `W309-20261225143950` | [run_logs.txt](raw/tc05-improved/run_logs.txt), [verification_logs.txt](raw/tc05-improved/verification_logs.txt), [manifest.json](raw/tc05-improved/manifest.json), [cleanup_logs.txt](raw/tc05-improved/cleanup_logs.txt) |
| TC08 (controlled exception) | `W309-20261225144135` | [run_logs.txt](raw/tc08-improved/run_logs.txt), [verification_logs.txt](raw/tc08-improved/verification_logs.txt), [manifest.json](raw/tc08-improved/manifest.json), [cleanup_logs.txt](raw/tc08-improved/cleanup_logs.txt) |
| TC15 (security audit & E2E) | `W309-20261225143427` | [verification_logs.txt](raw/tc15-improved/verification_logs.txt) *(attempt01 INCOMPLETE bảo toàn nguyên trạng)*, [verification-attempt02_logs.txt](raw/tc15-improved/verification-attempt02_logs.txt) *(PASS)*, [manifest.json](raw/tc15-improved/manifest.json) |
| Live HTTP 429 | `W401-20261225144810` | [run_logs.txt](raw/throttle429/run_logs.txt), [verification_logs.txt](raw/throttle429/verification_logs.txt), [manifest.json](raw/throttle429/manifest.json), [cleanup_logs.txt](raw/throttle429/cleanup_logs.txt) |
| TC09 (transient retry) | `W303-20261225145353` | [tc09-run_logs.txt](raw/retry-dlq-redrive/tc09-run_logs.txt), [tc09-preflight_logs.txt](raw/retry-dlq-redrive/tc09-preflight_logs.txt), [tc09-cleanup_logs.txt](raw/retry-dlq-redrive/tc09-cleanup_logs.txt) |
| TC10 & TC11 (DLQ & native redrive) | `W304-20261225145649` | [tc10-run_logs.txt](raw/retry-dlq-redrive/tc10-run_logs.txt), [tc11-run_logs.txt](raw/retry-dlq-redrive/tc11-run_logs.txt), [tc11-cleanup_logs.txt](raw/retry-dlq-redrive/tc11-cleanup_logs.txt) |
| TC12 (partial batch + recovery) | `W305-20261225152035` | [tc12_logs.txt](raw/partial-batch/tc12_logs.txt), [state.json](raw/partial-batch/state.json) |
| TC14 (Powertools Metrics) | `W307-20261225153005` | [verify_logs.txt](raw/metrics/verify_logs.txt), [run_logs.txt](raw/metrics/run_logs.txt), [W307-20261225153005.json](raw/metrics/W307-20261225153005.json), [cleanup_logs.txt](raw/metrics/cleanup_logs.txt) |
| Resilience `timeout10s` | `W401-20261225153842` | [fault-package-manifest.json](raw/resilience/fault-package-manifest.json), [deploy_logs.txt](raw/resilience/deploy_logs.txt), [verify_logs.txt](raw/resilience/timeout10s/verify_logs.txt), [cleanup-retry_logs.txt](raw/resilience/timeout10s/cleanup-retry_logs.txt) |
| Resilience `hardcrash` (`Runtime.ExitError`) | `W401-20261225154257` | [verify_logs.txt](raw/resilience/hardcrash/verify_logs.txt) *(bảo toàn verifier FAIL do thiếu `SIGKILL` marker)*, [runtime-raw.json](raw/resilience/hardcrash/runtime-raw.json), [W4-01-hardcrash-diagnostics_logs.txt](raw/W4-01-hardcrash-diagnostics_logs.txt), [cleanup_logs.txt](raw/resilience/hardcrash/cleanup_logs.txt) |

Xem tổng hợp đối chiếu chi tiết tại [docs/knowledge/W4-01-Benchmark-And-Verification.md](../../../docs/knowledge/W4-01-Benchmark-And-Verification.md).
