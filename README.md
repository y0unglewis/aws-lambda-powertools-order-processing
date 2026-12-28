# Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools

**Đồ án môn Điện toán đám mây (Cloud Computing) — Nhóm đề tài Serverless**

| Thông tin | Nội dung |
|---|---|
| Sinh viên | Nguyễn Thị Như Ý |
| MSSV | 24110070 |
| Giảng viên hướng dẫn | Huỳnh Xuân Phụng |
| Học kỳ | HK1, năm học 2026–2027 — đợt 2 |
| Phiên bản Baseline | [`v0.1.0-baseline`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/v0.1.0-baseline) (`976ae659`) |
| Phiên bản Improved | [`v0.2.0-reliable`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/v0.2.0-reliable) (`f7e79f46`) |
| Trạng thái hồ sơ | Sẵn sàng trước video demo W4-06 (chưa chốt phát hành `v1.0.0`) |

## Giới thiệu

Đồ án xây dựng hệ thống xử lý đơn hàng giả lập trên AWS theo mô hình Serverless, nhằm nghiên cứu khả năng chịu lỗi và tính nhất quán dữ liệu khi yêu cầu bị gửi lại nhiều lần hoặc xảy ra lỗi xử lý bất đồng bộ. Hệ thống sử dụng **AWS Lambda (`Node.js 22.x`)**, **Amazon API Gateway (HTTP API)**, **Amazon SQS Standard + DLQ**, **Amazon DynamoDB (On-Demand)**, **Amazon CloudWatch** và **AWS Lambda Powertools `v2.37.0`**.

Hai phiên bản **Baseline (`v0.1.0-baseline`)** và **Improved (`v0.2.0-reliable`)** được đối chứng trên cùng bộ dữ liệu, điều kiện kiểm thử và môi trường **AWS Learner Lab (`us-east-1`, Account `507796976785`)** để đánh giá: **Idempotency**, **retry/backoff**, **DLQ & Native SQS Redrive**, **Partial Batch Failure**, **Powertools Metrics / Dashboard / Alarms**, **bảo mật (`AWS_IAM` + TLS)** và **chi phí**.

## Hướng dẫn nhanh cho Giảng viên (8 hạng mục nộp cuối kỳ)

Bảng dưới đây ánh xạ trực tiếp tới 8 hạng mục bắt buộc trong [docs/PROJECT_REQUIREMENTS.md](docs/PROJECT_REQUIREMENTS.md):

| # | Hạng mục bắt buộc | Trạng thái hiện tại | Đường dẫn trực tiếp |
|---:|---|---|---|
| 1 | Báo cáo cuối kỳ (`15–30` trang, PDF/DOCX) | **Đang hoàn thiện trước video** (bản nháp DOCX cục bộ `30` trang vật lý / `29` trang đánh số; sẽ cập nhật sau W4-06 và xuất PDF chính thức) | [docs/reports/](docs/reports/) · [Báo cáo tuần 1](docs/reports/week-01.md) · [tuần 2](docs/reports/week-02.md) · [tuần 3](docs/reports/week-03.md) |
| 2 | Sơ đồ kiến trúc AWS (Baseline & Improved, AWS Icons + file nguồn) | **Hoàn tất** (`PNG`, `PDF`, `.drawio`) | [W4-08](docs/architecture/W4-08-Architecture-Diagrams.md) · [Baseline `.drawio`](docs/architecture/baseline-architecture.drawio) · [Improved `.drawio`](docs/architecture/improved-architecture.drawio) |
| 3 | Mã nguồn, script triển khai/kiểm thử/dọn dẹp & CI | **Hoàn tất** (`103/103` Jest, `117/117` Python, `secret-scan` PASS) | [src/](src/) · [scripts/](scripts/) · [tests/](tests/) · [CI Workflow](.github/workflows/ci.yml) |
| 4 | Minh chứng thực nghiệm AWS thực tế (`us-east-1`) | **Hoàn tất tuần 1–4** (giữ nguyên cả lịch sử FAIL/diagnostics) | [Tuần 1](evidence/week-01/learner-lab/) · [Tuần 2](evidence/week-02/) · [Tuần 3](evidence/week-03/) · [Tuần 4](evidence/week-04/) · [W4-01](docs/knowledge/W4-01-Benchmark-And-Verification.md) · [W4-02](docs/knowledge/W4-02-Metrics-And-Charts.md) |
| 5 | Video demo cuối kỳ (`<= 10` phút, `W4-06`) | **Chưa quay** ([Issue #32](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/32) đang mở; giữ sẵn quy trình tái triển khai `v0.2.0-reliable`) | [Issue #32](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/32) |
| 6 | Nhật ký giờ công 4 tuần | **Đã xác nhận `2.335` phút (`32` phiên, `3/4` tuần `>= 480` phút)**; chờ chốt `pending-007` (`60`p) & `pending-008` (`200`p ước tính tạm W4-04) | [SUMMARY.md](docs/worklogs/SUMMARY.md) · [Tuần 1](docs/worklogs/week-01-y0unglewis.md) · [Tuần 2](docs/worklogs/week-02-y0unglewis.md) · [Tuần 3](docs/worklogs/week-03-y0unglewis.md) · [Tuần 4](docs/worklogs/week-04-y0unglewis.md) · [PENDING.md](docs/worklogs/PENDING.md) |
| 7 | Khai báo sử dụng AI | **Tuần 1–3 & `AI-01`, `AI-02` tuần 4 đã `APPROVED`**; chờ duyệt `AI-03` (W4-04) và chữ ký cuối kỳ | [docs/ai-logs/README.md](docs/ai-logs/README.md) · [week-01](docs/ai-logs/week-01.md) · [week-02](docs/ai-logs/week-02.md) · [week-03](docs/ai-logs/week-03.md) · [week-04](docs/ai-logs/week-04.md) |
| 8 | Phân tích chi phí & minh chứng dọn dẹp tài nguyên | **Hoàn tất ước tính & full cleanup** (`totalReserved = 0`; `Cost Explorer` chưa thu thập được) | [W4-03](docs/knowledge/W4-03-Cost-Analysis.md) · [Final cleanup log](evidence/week-04/W4-01/raw/W4-01-final-cleanup_logs.txt) · [Post-cleanup verification](evidence/week-04/W4-01/raw/W4-01-final-post-cleanup_logs.txt) |

> **Lưu ý về kế hoạch:** Nhiệm vụ slide `W4-05` đã được loại bỏ khỏi kế hoạch và đóng trạng thái `NOT_PLANNED` tại [Issue #31](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/31) vì buổi Authorship Check chỉ thực hiện hỏi đáp. Báo cáo Markdown tiến độ tuần 4 (`docs/reports/week-04.md`, hạn `01/01/2027` theo [REPORT_SCHEDULE.md](docs/REPORT_SCHEDULE.md)) đang chờ hoàn tất sau video `W4-06`.

## Sơ đồ kiến trúc (As-Built — W4-08)

Tài liệu chi tiết, trust boundary và lý do lựa chọn dịch vụ: [W4-08-Architecture-Diagrams.md](docs/architecture/W4-08-Architecture-Diagrams.md).

### Baseline Architecture (`v0.1.0-baseline`)

[Mở file nguồn `.drawio`](docs/architecture/baseline-architecture.drawio) · [Bản vector `.pdf`](docs/architecture/baseline-architecture.pdf) · [Ảnh `.png`](docs/architecture/baseline-architecture.png)

![Baseline Architecture v0.1.0](docs/architecture/baseline-architecture.png)

### Improved Architecture (`v0.2.0-reliable`)

[Mở file nguồn `.drawio`](docs/architecture/improved-architecture.drawio) · [Bản vector `.pdf`](docs/architecture/improved-architecture.pdf) · [Ảnh `.png`](docs/architecture/improved-architecture.png)

![Improved Architecture v0.2.0](docs/architecture/improved-architecture.png)

## So sánh Before / After (Thực nghiệm tuần 4 — `25/12/2026`, `us-east-1`)

Nguồn số liệu chính thức: [W4-02-Metrics-And-Charts.md](docs/knowledge/W4-02-Metrics-And-Charts.md), [W4-03-Cost-Analysis.md](docs/knowledge/W4-03-Cost-Analysis.md) và 5 biểu đồ tại [evidence/week-04/W4-02/](evidence/week-04/W4-02/).

| Chỉ số | Baseline (`v0.1.0-baseline`) | Improved (`v0.2.0-reliable`) | Chênh lệch / Ghi chú |
|---|---|---|---|
| **Workload `10` events** (`7` unique, `3` dup) — Duplicate side effects | `3` | **`0`** | **`-100%`** (orders `processingCount > 1`: `2 → 0`) |
| **Workload `10` events** — Consumer Duration Mean / P95 (theo invocation) | `223.66` / `528.58 ms` | **`465.22` / `935.32 ms`** | `+108.0%` / `+77.0%` (gồm cold start & `1` retry tranh chấp) |
| **Workload `10` events** — Biến phí ước tính (trước Free Tier) | `$0.00005814` | **`$0.00008860`** | **`+52.4%`** (do `Idempotency` WRU + JSON/EMF logs) |
| **Workload `100` events** (`70` unique, `30` dup) — Duplicate side effects | `30` | **`0`** | **`-100%`** (orders `processingCount > 1`: `22 → 0`) |
| **Workload `100` events** — Consumer Duration Mean / P95 (theo invocation) | `33.96` / `56.30 ms` | **`44.93` / `103.08 ms`** | `+32.3%` / `+83.1%` (warm billed mean `14.14 → 45.40 ms`) |
| **Workload `100` events** — Biến phí ước tính (trước Free Tier) | `$0.00039139` | **`$0.00051431`** | **`+31.4%`** (DynamoDB `$0.0000625 → $0.000150`) |
| **Mô phỏng tháng (`30%` dup, warm, trước Free Tier)** — `10K` / `100K` / `1M` | `$0.0379` / `$0.3791` / `$3.7909` | **`$0.0525` / `$0.5254` / `$5.2540`** | Biến phí **`+38.6%`** + định phí CloudWatch **`$5.30/tháng`** (`7` metrics `$2.10` + `1` dashboard `$3.00` + `2` alarms `$0.20`) |
| **Xử lý lỗi batch (`ReportBatchItemFailures`)** | Tắt (`[]`) | **Bật** | Cô lập record lỗi (`TC12` PASS; timeout/crash vẫn có thể giao lại cả batch) |
| **Observability** | `console.log` cơ bản | JSON + EMF (`OrderProcessing`), `1` Dashboard, `2` Alarms (no SNS) | Alarms theo dõi trực tiếp CloudWatch metrics |

> **Phạm vi kết luận bắt buộc:** SQS Standard đảm bảo **at-least-once**; Improved đạt *idempotent business processing* (`processingCount = 1` trong phạm vi kiểm thử), **không** tuyên bố `exactly-once` tuyệt đối. Giảm `100%` duplicate side effects **không** đồng nghĩa giảm `100%` chi phí hạ tầng AWS. `Consumer Duration` là độ trễ theo từng Lambda invocation, khác với `EMF ProcessingDuration` theo record. `Cost Explorer` chưa được thu thập trong phiên ngày `25/12/2026` (ngân sách đầu phiên hiển thị `Used $0.1 of $50`).

### Phân biệt phiên bản mã nguồn & artifact (Provenance)

| Nhóm thực nghiệm | Git Ref / Snapshot | Mục đích sử dụng |
|---|---|---|
| **Baseline** | `v0.1.0-baseline` (`976ae65987735a91f88fc9af0faf98704e255950`) | Fresh deploy, E2E (`TC01–04`), benchmark `10`/`100` events |
| **Improved (nghiệm thu)** | `v0.2.0-reliable` (`f7e79f463904a652095f39be14683bdca53e35b0`) | Fresh deploy, benchmark `10`/`100`, `TC05`/`08a`/`09–12`/`14`/`15`, live HTTP `429`, **dùng để tái triển khai quay video `W4-06`** |
| **Fault-injection (`w4-01-fault`)** | Snapshot worktree (`sourceSnapshotSha256=6073161dbed068fd03a9a5686d13eb64f5e874493b490a6acfcb203c1bf864c4`) | Chỉ dùng riêng cho kịch bản `timeout10s` và `hardcrash` tại `W4-01`; **không** nằm trong tag đóng băng `v0.2.0-reliable` |

## Theo dõi tiến độ 4 tuần và giờ công

| Tuần | Nội dung chính | Hạn báo cáo | Giờ công đã xác nhận | Báo cáo / nhật ký |
|---|---|---|---:|---|
| 1 | Nghiên cứu, thiết kế và chuẩn bị môi trường | 11/12/2026 | `550` phút (`9h10p`) | [Báo cáo](docs/reports/week-01.md) · [Worklog](docs/worklogs/week-01-y0unglewis.md) |
| 2 | Triển khai Baseline, Idempotency và Logger; kiểm thử E2E | 18/12/2026 | `805` phút (`13h25p`) | [Báo cáo](docs/reports/week-02.md) · [Worklog](docs/worklogs/week-02-y0unglewis.md) |
| 3 | Retry, DLQ, Partial Batch, Metrics, bảo mật và tự động hóa (gồm phiên thực nghiệm AWS `25/12/2026` — `180`p `w03-y0unglewis-007`) | 25/12/2026 | `980` phút (`16h20p`) | [Báo cáo](docs/reports/week-03.md) · [Worklog](docs/worklogs/week-03-y0unglewis.md) |
| 4 | Benchmark `10`/`100`, sơ đồ AWS, chi phí, báo cáo cuối kỳ và video demo | 01/01/2027 | `0` phút *(chờ xác nhận)* | [Worklog](docs/worklogs/week-04-y0unglewis.md) · [PENDING](docs/worklogs/PENDING.md) |
| **Tổng** | **32 phiên đã xác nhận · `3/4` tuần đạt mốc `>= 480` phút** | — | **`2.335` phút (`38h55p`)** | [SUMMARY.md](docs/worklogs/SUMMARY.md) |

*(Chưa cộng vào tổng: `pending-007` = `60` phút trao đổi AI/nghiệm thu `25–27/12/2026` và `pending-008` = `200` phút ước tính tạm thời cho W4-04; thời gian quay video `W4-06` chưa phát sinh.)*

[Issues](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues) · [Milestones](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/milestones) · [Lịch báo cáo](docs/REPORT_SCHEDULE.md) · [Bảng phân rã nhiệm vụ](docs/TASK_BREAKDOWN.md)

## Tóm tắt kết quả theo tuần và ma trận kiểm thử

### Tuần 2 (lịch sử đã duyệt)

- Triển khai [Baseline `v0.1.0-baseline`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/v0.1.0-baseline) và Improved trên Learner Lab; gửi trùng đơn hàng 3 lần qua API Gateway giảm `processingCount` từ `3` xuống `1`.
- Minh chứng: [Baseline](evidence/week-02/W2-08/BASELINE.md) · [Improved E2E](evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt) · [CI tuần 2](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/49737882102).

### Tuần 3 (lịch sử đã duyệt — PR `#59`–`#65`, phát hành `v0.2.0-reliable`)

- Hoàn thành 6 nhiệm vụ (`W3-03`, `W3-04`, `W3-05`, `W3-07`, `W3-08`, `W3-09`); tại thời điểm kết thúc báo cáo tuần 3 ghi nhận `800` phút (sau đó cộng thêm phiên thực nghiệm `w03-y0unglewis-007` = `180` phút ngày `25/12/2026` thành `980` phút theo [REPORT_SCHEDULE.md](docs/REPORT_SCHEDULE.md)).
- Kết quả lịch sử tuần 3: `TC09`, `TC10–11`, `TC12 attempt02`, `TC14`, Dashboard (`8` widgets) & `2` Alarms (`ALARM → OK`), `TC05 client-retry`, `TC08` (controlled exception), `TC15 security-audit` và full cleanup đều **PASS**; giữ nguyên bằng chứng FAIL lịch sử (`TC05 attempt01 strict`, `TC08 attempt01`, `TC12 attempt01`).
- Tại ngày `21/12/2026` (`W3-09`), fresh deployment từ stack trống, live HTTP `429`, runtime timeout `10s` thật và hard crash còn `NOT_RUN`; **sau đó đã được thực nghiệm ở tuần 4 (ngày `25/12/2026`) và gắn tag chính thức `v0.2.0-reliable`**.
- Lưu ý quyền riêng tư lịch sử tuần 3: `88/100` ảnh PNG lịch sử (PR `#59`–`#63`) hiển thị email phiên Lab ở thanh tài khoản; chủ repository đã xác nhận cho phép công khai thông tin cá nhân của chính mình trong phạm vi đồ án (`0` credentials/secrets). Minh chứng: [Báo cáo tuần 3](docs/reports/week-03.md) · [W3-09 (58 tệp)](evidence/week-03/W3-09/README.md).

### Tuần 4 (`25/12/2026` — `W4-01`, `W4-02`, `W4-03`, `W4-08`)

- **Kiểm thử cục bộ hiện tại:** `103/103` Jest unit tests (`10/10` suites), `117/117` Python regression tests, `secret-scan` **PASS**.
- **PASS trên AWS thật (`us-east-1`):**
  - Fresh deployment từ stack trống (`Baseline` & `Improved`, `totalReserved = 0 → 7`).
  - Benchmark `10` & `100` events (`4` lượt đều `runCompleted = true`, `0` unintended config diffs).
  - `TC01–03`, `TC04` Baseline, `TC06`, `TC07`, `TC08a` (controlled post-write exception), `TC08b` (Lambda runtime timeout `10s` thật), `TC09` (`ReportBatchItemFailures` ON), `TC10–11` (DLQ & native redrive), `TC12` (mixed invocation `batchSize=2`), `TC13`, `TC14` (`12/7/3/2/2/0`, `Avg=291.98 ms`), `TC15 attempt02` & **live HTTP `429`** (`2×200`, `7×429`, `15×503` kèm `AWS/Lambda Throttles=15`).
  - Recovery sau `Runtime.ExitError` (`processingCount = 1`, queues rỗng).
  - Final cleanup **PASS** (`2026-12-25T16:08:13 UTC`: inventory rỗng, `totalReserved = 0`, `accountUnreservedConcurrentExecutions = 400`).
- **Giới hạn & trạng thái giữ trung thực (không ép PASS):**
  - `TC04` Improved: **`PASS` lịch sử (`W2-10`)**, đối chứng gián tiếp ở tuần 4 qua benchmark `10`/`100` và `TC15`.
  - `TC05`: `strict` **`FAIL` lịch sử** (`2/10` do `API reservedConcurrency = 2`); `client-retry` **`PASS`** (`initial 2/10`, `final 10/10`, `1` side effect — không đồng nghĩa `10/10` thành công ngay lần đầu).
  - `TC08c` (`hardcrash`): recovery **`PASS`**, verifier giữ **`FAIL`** và xác minh tín hiệu **`SIGKILL` cụ thể = `INCONCLUSIVE`** (CloudWatch chỉ ghi `Runtime.ExitError`, không in chuỗi `SIGKILL`).
  - `TC08d` (`OOM`): **`NOT_RUN`** (`hardcrash` chỉ dùng `100/256 MB`).
  - `TC15 attempt01`: **`INCOMPLETE`** lịch sử (thiếu repo root khi scan).
  - Hạ tầng Learner Lab: dùng chung `LabRole` (giới hạn least privilege), không dùng X-Ray, không có SNS actions cho Alarms, `Cost Explorer` chưa thu thập được.
- Chi tiết: [W4-01](docs/knowledge/W4-01-Benchmark-And-Verification.md) · [W4-02](docs/knowledge/W4-02-Metrics-And-Charts.md) · [W4-03](docs/knowledge/W4-03-Cost-Analysis.md) · [W4-08](docs/architecture/W4-08-Architecture-Diagrams.md) · [Chỉ mục minh chứng W4-01](evidence/week-04/W4-01/README.md).

## Thiết lập, đóng gói, triển khai, kiểm thử và dọn dẹp

Hướng dẫn môi trường: [docs/setup/ENVIRONMENT.md](docs/setup/ENVIRONMENT.md) · Quy định AWS Learner Lab: [docs/AWS_LAB_RULES.md](docs/AWS_LAB_RULES.md).

### 1. Kiểm thử cục bộ

```powershell
npm ci
npm run check
py -3 -m unittest discover -s tests -p "test_*.py" -v
py -3 scripts/summarize_worklogs.py --check
```

### 2. Đóng gói từ tag sạch & quét secret

Tham số `--variant` chỉ đổi tên gói xuất ra, **không** tự chuyển đổi mã nguồn; luôn truyền `--git-ref` tương ứng để đóng gói đúng phiên bản đóng băng:

```bash
# Baseline (v0.1.0-baseline)
python3 scripts/package_baseline.py --variant baseline --git-ref v0.1.0-baseline

# Improved (v0.2.0-reliable — cũng là phiên bản dùng để tái triển khai quay video W4-06)
python3 scripts/package_baseline.py --variant improved --git-ref v0.2.0-reliable

# Quét secret offline (source + evidence + nội dung ZIP)
python3 scripts/improved_aws.py --phase secret-scan --repo-root . --artifacts artifacts/improved
```

### 3. Triển khai, xác minh và kiểm thử AWS (mặc định dry-run)

```bash
# Kiểm tra chỉ đọc trước khi triển khai
python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase preflight
python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase security-audit \
  --api-zip-sha256-base64 <API_SHA_B64> --consumer-zip-sha256-base64 <CONSUMER_SHA_B64>

# Triển khai stack Improved (chỉ thay đổi AWS khi thêm --apply)
python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase deploy \
  --git-sha <40_HEX_SHA> --artifacts artifacts/improved \
  --api-zip-sha256-base64 <API_SHA_B64> --consumer-zip-sha256-base64 <CONSUMER_SHA_B64> \
  [--apply --allow-existing-update]

# Xác minh cấu hình sau deploy
python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase verify \
  --api-zip-sha256-base64 <API_SHA_B64> --consumer-zip-sha256-base64 <CONSUMER_SHA_B64>

# Kiểm thử tích hợp TC05 / TC08 / TC15
python3 scripts/test_w3_09_integration.py --account <ACCOUNT_ID> --region us-east-1 \
  --run-id W309-<yyyyMMddHHmmss> --git-sha <40_HEX_SHA> \
  --api-zip-sha256-base64 <API_SHA_B64> --zip-sha256-base64 <CONSUMER_SHA_B64> \
  --case tc05|tc08|tc15 [--tc05-mode strict|client-retry] --phase preflight|run|verify|cleanup [--apply]
```

- **Baseline E2E / deploy / cleanup:** [scripts/baseline_aws.py](scripts/baseline_aws.py) · [scripts/test_baseline_e2e.py](scripts/test_baseline_e2e.py).
- **Dashboard & Alarms (W3-08):** [scripts/manage_cloudwatch_monitoring.py](scripts/manage_cloudwatch_monitoring.py).
- **Benchmark & biểu đồ (W4-01/W4-02):** [scripts/benchmark_w4_01.py](scripts/benchmark_w4_01.py) · [scripts/generate_w4_02_charts.py](scripts/generate_w4_02_charts.py).

### 4. Dọn dẹp tài nguyên sau khi hoàn tất thực nghiệm / quay video

```bash
python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase cleanup \
  --manifest <MANIFEST_PATH> [--apply --confirm-data-destruction --evidence-saved-ref <EVIDENCE_PATH>]
```

Không chạy `cleanup --apply` khi chưa xác minh phạm vi, chưa lưu minh chứng và chưa quay/kiểm tra xong video demo. Script không gọi `purge_queue` và chỉ xóa queue khi rỗng ổn định; nếu phạm vi xóa gồm bảng DynamoDB `Orders`/`Idempotency`, bắt buộc truyền đồng thời `--confirm-data-destruction` và `--evidence-saved-ref`.

## Cấu trúc repository

```text
aws-lambda-powertools-order-processing/
├── .github/                 # ISSUE/PR templates và GitHub Actions CI
├── src/                     # Mã nguồn TypeScript (API Lambda, Consumer Lambda, Powertools)
├── tests/                   # 10 bộ Jest unit tests, 1 integration test, 12 bộ Python regression tests
├── scripts/                 # Đóng gói, deploy/cleanup, kiểm thử AWS, benchmark, biểu đồ và worklog
├── docs/
│   ├── architecture/        # Thiết kế hệ thống, sơ đồ Baseline/Improved (.drawio/.png/.pdf), fixtures
│   ├── knowledge/           # Tài liệu nghiên cứu W1, W3-03..09 và phân tích W4-01..03
│   ├── setup/               # Hướng dẫn môi trường phát triển và Learner Lab
│   ├── worklogs/            # Nhật ký giờ công tuần 1–4, SUMMARY.md và PENDING.md
│   ├── ai-logs/             # Khai báo sử dụng AI tuần 1–4
│   └── reports/             # Báo cáo tiến độ Markdown hằng tuần và báo cáo cuối kỳ (khi chốt)
├── evidence/                # Minh chứng thực nghiệm AWS thực tế theo tuần (week-01..week-04)
├── AGENTS.md                # Quy định hỗ trợ bằng AI trong repository
└── README.md                # Tài liệu bàn giao và hướng dẫn tái lập
```

## Tài liệu dành cho giảng viên

| Tài liệu | Nội dung |
|---|---|
| [Yêu cầu đồ án](docs/PROJECT_REQUIREMENTS.md) | Yêu cầu chính thức và tiêu chí nghiệm thu |
| [Kế hoạch thực hiện](docs/ROADMAP.md) | Lộ trình 4 tuần |
| [Danh sách nhiệm vụ](docs/TASK_BREAKDOWN.md) | Chi tiết từng task và tiêu chí hoàn thành |
| [Thiết kế kiến trúc (tuần 1)](docs/architecture/ARCHITECTURE.md) | Luồng xử lý, API, mô hình dữ liệu và thiết kế kiểm thử |
| [Sơ đồ kiến trúc As-Built (W4-08)](docs/architecture/W4-08-Architecture-Diagrams.md) | Sơ đồ AWS Icons Baseline/Improved, trust boundary và đối chiếu cấu hình |
| [Thực nghiệm & ma trận TC01–15 (W4-01)](docs/knowledge/W4-01-Benchmark-And-Verification.md) | Provenance, Run ID, kết quả fresh deploy, live `429`, `timeout10s`, `hardcrash`, cleanup |
| [Số liệu & biểu đồ (W4-02)](docs/knowledge/W4-02-Metrics-And-Charts.md) | So sánh 10/100 events, trade-off latency và 5 biểu đồ học thuật |
| [Phân tích chi phí (W4-03)](docs/knowledge/W4-03-Cost-Analysis.md) | Đơn giá `us-east-1`, chi phí ước tính, mô phỏng tháng và đề xuất tối ưu |
| [Tổng hợp giờ công](docs/worklogs/SUMMARY.md) | Giờ công thực tế 4 tuần (`PENDING.md` tách riêng) |
| [Khai báo sử dụng AI](docs/ai-logs/README.md) | Quy tắc và nhật ký sử dụng AI tuần 1–4 |
| [Quy định Learner Lab](docs/AWS_LAB_RULES.md) | Quyền hạn, chi phí, an toàn và dọn dẹp |
| [Quy trình đóng góp](CONTRIBUTING.md) | Quy trình Git, branch, PR và tag phát hành |
| [Bảo mật](SECURITY.md) | Quy tắc xử lý thông tin nhạy cảm và secrets |
