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
| Trạng thái hồ sơ | W4-06 đã hoàn thành video. Final cleanup sau demo **PASS**. W4-04 chờ duyệt và `v1.0.0` chờ nghiệm thu. |

## Giới thiệu

Đồ án xây dựng hệ thống xử lý đơn hàng giả lập trên AWS theo mô hình Serverless, nhằm nghiên cứu khả năng chịu lỗi và tính nhất quán dữ liệu khi yêu cầu bị gửi lại nhiều lần hoặc xảy ra lỗi xử lý bất đồng bộ. Hệ thống sử dụng **AWS Lambda (`Node.js 22.x`)**, **Amazon API Gateway (HTTP API)**, **Amazon SQS Standard + DLQ**, **Amazon DynamoDB (On-Demand)**, **Amazon CloudWatch** và **AWS Lambda Powertools `v2.37.0`**.

Hai phiên bản **Baseline (`v0.1.0-baseline`)** và **Improved (`v0.2.0-reliable`)** được đối chứng trên cùng bộ dữ liệu, điều kiện kiểm thử và môi trường **AWS Learner Lab (`us-east-1`, Account `507796976785`)** để đánh giá: **Idempotency**, **retry/backoff**, **DLQ & Native SQS Redrive**, **Partial Batch Failure**, **Powertools Metrics / Dashboard / Alarms**, **bảo mật (`AWS_IAM` + TLS)** và **chi phí**.

## Hướng dẫn nhanh cho Giảng viên (8 hạng mục nộp cuối kỳ)

Bảng dưới đây ánh xạ trực tiếp tới 8 hạng mục bắt buộc trong [docs/PROJECT_REQUIREMENTS.md](docs/PROJECT_REQUIREMENTS.md):

| # | Hạng mục bắt buộc | Trạng thái hiện tại | Đường dẫn trực tiếp |
|---:|---|---|---|
| 1 | Báo cáo cuối kỳ (PDF/DOCX) | **W4-04 đang rà soát** bản thảo. | [Issue #30](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/30) |
| 2 | Sơ đồ kiến trúc AWS (Baseline & Improved, AWS Icons + file nguồn) | **Hoàn tất** (`PNG`, `PDF`, `.drawio`) | [W4-08](docs/architecture/W4-08-Architecture-Diagrams.md) · [Baseline `.drawio`](docs/architecture/baseline-architecture.drawio) · [Improved `.drawio`](docs/architecture/improved-architecture.drawio) |
| 3 | Mã nguồn, script triển khai/kiểm thử/dọn dẹp & CI | Kiểm thử local theo workflow | [src/](src/) · [scripts/](scripts/) · [tests/](tests/) · [CI](.github/workflows/ci.yml) |
| 4 | Minh chứng thực nghiệm AWS tại us-east-1 | **Đã tổng hợp benchmark và demo**, giữ các log `FAIL`, `INCONCLUSIVE`, `NOT_RUN` và diagnostics. | [Lịch sử tuần 1](evidence/week-01/) · [Tuần 2](evidence/week-02/) · [Tuần 3](evidence/week-03/) · [Benchmark](evidence/week-04/W4-01/README.md) · [Demo](evidence/week-04/W4-06/README.md) |
| 5 | Video demo cuối kỳ (tối đa 10 phút) | **Đã kiểm thử và ghi hình trên AWS ngày 31/12/2026** và đã hoàn thành video. | [Issue #32](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/32) · [Minh chứng demo](evidence/week-04/W4-06/README.md) · [Video demo](https://youtu.be/Zi709KuhsOo) |
| 6 | Nhật ký giờ công 4 tuần | **3.185 phút đã xác nhận, 4/4 tuần đạt tối thiểu 480 phút**. SUMMARY đã tính đủ 120 phút liên nhiệm vụ trong nhóm `MULTI-TASK`. | [Worklog tuần 4](docs/worklogs/week-04-y0unglewis.md) · [SUMMARY](docs/worklogs/SUMMARY.md) |
| 7 | Khai báo sử dụng AI | **Tuần 1–3 và toàn bộ AI-01 đến AI-05 của tuần 4 đã được duyệt**. Chữ ký cuối kỳ còn chờ xác nhận. | [docs/ai-logs/README.md](docs/ai-logs/README.md) · [week-01](docs/ai-logs/week-01.md) · [week-02](docs/ai-logs/week-02.md) · [week-03](docs/ai-logs/week-03.md) · [week-04](docs/ai-logs/week-04.md) |
| 8 | Phân tích chi phí và cleanup | **W4-03 đã thu thập Cost Explorer và ngân sách Learner Lab** ngày 01/01/2027. Final cleanup sau demo **PASS** ngày 01/01/2027, inventory đồ án rỗng, `totalReserved = 0`. Ngân sách Learner Lab hiển thị **$0.10 / $50 (0,2%)**. | [Chi phí](docs/knowledge/W4-03-Cost-Analysis.md) · [CSV và ảnh](evidence/week-04/W4-03/README.md) · [Final cleanup](evidence/week-04/W4-07/README.md) |

> **Lưu ý về kế hoạch:** Nhiệm vụ slide `W4-05` đã được loại bỏ khỏi kế hoạch và đóng trạng thái `NOT_PLANNED` tại [Issue #31](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/31) vì buổi Authorship Check chỉ thực hiện hỏi đáp.

## Sơ đồ kiến trúc (As-Built — W4-08)

Tài liệu chi tiết, trust boundary và lý do lựa chọn dịch vụ: [W4-08-Architecture-Diagrams.md](docs/architecture/W4-08-Architecture-Diagrams.md).

### Baseline Architecture (`v0.1.0-baseline`)

[Mở file nguồn `.drawio`](docs/architecture/baseline-architecture.drawio) · [Bản vector `.pdf`](docs/architecture/baseline-architecture.pdf) · [Ảnh `.png`](docs/architecture/baseline-architecture.png)

![Baseline Architecture v0.1.0](docs/architecture/baseline-architecture.png)

### Improved Architecture (`v0.2.0-reliable`)

[Mở file nguồn `.drawio`](docs/architecture/improved-architecture.drawio) · [Bản vector `.pdf`](docs/architecture/improved-architecture.pdf) · [Ảnh `.png`](docs/architecture/improved-architecture.png)

![Improved Architecture v0.2.0](docs/architecture/improved-architecture.png)


## Theo dõi tiến độ 4 tuần và giờ công

| Tuần | Nội dung chính | Hạn báo cáo | Giờ công đã xác nhận | Báo cáo / nhật ký |
|---|---|---|---:|---|
| 1 | Nghiên cứu, thiết kế và chuẩn bị môi trường | 11/12/2026 | `550` phút (`9h10p`) | [Báo cáo](docs/reports/week-01.md) · [Worklog](docs/worklogs/week-01-y0unglewis.md) |
| 2 | Triển khai Baseline, Idempotency và Logger; kiểm thử E2E | 18/12/2026 | `805` phút (`13h25p`) | [Báo cáo](docs/reports/week-02.md) · [Worklog](docs/worklogs/week-02-y0unglewis.md) |
| 3 | Retry, DLQ, Partial Batch, Metrics, bảo mật và tự động hóa (gồm phiên thực nghiệm AWS `25/12/2026` — `180`p `w03-y0unglewis-007`) | 25/12/2026 | `980` phút (`16h20p`) | [Báo cáo](docs/reports/week-03.md) · [Worklog](docs/worklogs/week-03-y0unglewis.md) |
| 4 | Benchmark, sơ đồ AWS, chi phí, báo cáo cuối kỳ và quay video | 01/01/2027 | **850 phút (14 giờ 10 phút)** | [Worklog](docs/worklogs/week-04-y0unglewis.md) |
| **Tổng** | **4/4 tuần đạt ít nhất 480 phút** | — | **3.185 phút (53 giờ 05 phút)** | [SUMMARY](docs/worklogs/SUMMARY.md) |

[Issues](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues) · [Milestones](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/milestones) · [Lịch báo cáo](docs/REPORT_SCHEDULE.md) · [Bảng phân rã nhiệm vụ](docs/TASK_BREAKDOWN.md)

## Tóm tắt kết quả theo tuần

### Tuần 2

- Triển khai [Baseline `v0.1.0-baseline`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/v0.1.0-baseline) và Improved trên Learner Lab; gửi trùng đơn hàng 3 lần qua API Gateway giảm `processingCount` từ `3` xuống `1`.
- Minh chứng: [Baseline](evidence/week-02/W2-08/BASELINE.md) · [Improved E2E](evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt) · [CI tuần 2](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/49737882102).

### Tuần 3 (PR `#59`–`#65`, phát hành `v0.2.0-reliable`)

- Hoàn thành 6 nhiệm vụ (`W3-03`, `W3-04`, `W3-05`, `W3-07`, `W3-08`, `W3-09`); tại thời điểm kết thúc báo cáo tuần 3 ghi nhận `800` phút (sau đó cộng thêm phiên thực nghiệm `w03-y0unglewis-007` = `180` phút ngày `25/12/2026` thành `980` phút theo [REPORT_SCHEDULE.md](docs/REPORT_SCHEDULE.md)).
- Kết quả lịch sử tuần 3: `TC09`, `TC10–11`, `TC12 attempt02`, `TC14`, Dashboard (`8` widgets) & `2` Alarms (`ALARM → OK`), `TC05 client-retry`, `TC08` (controlled exception), `TC15 security-audit` và full cleanup đều **PASS**; giữ nguyên bằng chứng FAIL lịch sử (`TC05 attempt01 strict`, `TC08 attempt01`, `TC12 attempt01`).
- Tại ngày `21/12/2026` (`W3-09`), fresh deployment từ stack trống, live HTTP `429`, runtime timeout `10s` thật và hard crash còn `NOT_RUN`; sau đó được kiểm tra ngày 25/12/2026. Runtime timeout và hard crash dùng artifact fault injection riêng.
- Lưu ý quyền riêng tư lịch sử tuần 3: `88/100` ảnh PNG lịch sử (PR `#59`–`#63`) hiển thị email phiên Lab ở thanh tài khoản; chủ repository đã xác nhận cho phép công khai thông tin cá nhân của chính mình trong phạm vi đồ án (`0` credentials/secrets). Minh chứng: [Báo cáo tuần 3](docs/reports/week-03.md) · [W3-09 (58 tệp)](evidence/week-03/W3-09/README.md).

### Tuần 4 (`25/12/2026` — `W4-01`, `W4-02`, `W4-03`, `W4-08`)

- Workflow kiểm thử local có trong [CI](.github/workflows/ci.yml).
- **PASS trên AWS thật (`us-east-1`):**
  - Fresh deployment từ stack trống (`Baseline` & `Improved`, `totalReserved = 0 → 7`).
  - Benchmark `10` & `100` events (`4` lượt đều `runCompleted = true`, `0` unintended config diffs).
  - `TC01–03`, `TC04` Baseline, `TC06`, `TC07`, `TC08a` (controlled post-write exception), `TC08b` (Lambda runtime timeout `10s` thật), `TC09` (`ReportBatchItemFailures` ON), `TC10–11` (DLQ & native redrive), `TC12` (mixed invocation `batchSize=2`), `TC13`, `TC14` (`12/7/3/2/2/0`, `Avg=291.98 ms`), `TC15 attempt02` & **live HTTP `429`** (`2×200`, `7×429`, `15×503` kèm `AWS/Lambda Throttles=15`).
  - Recovery sau `Runtime.ExitError` (`processingCount = 1`, queues rỗng).
  - Cleanup sau benchmark **PASS** (`2026-12-25T16:08:13 UTC`: inventory rỗng, `totalReserved = 0`, `accountUnreservedConcurrentExecutions = 400`).
- **Giới hạn & trạng thái giữ trung thực (không ép PASS):**
  - `TC04` Improved: **`PASS` lịch sử (`W2-10`)**, đối chứng gián tiếp ở tuần 4 qua benchmark `10`/`100` và `TC15`.
  - `TC05`: `strict` **`FAIL` lịch sử** (`2/10` do `API reservedConcurrency = 2`); `client-retry` **`PASS`** (`initial 2/10`, `final 10/10`, `1` side effect — không đồng nghĩa `10/10` thành công ngay lần đầu).
  - `TC08c` (`hardcrash`): recovery **`PASS`**, verifier giữ **`FAIL`** và xác minh tín hiệu **`SIGKILL` cụ thể = `INCONCLUSIVE`** (CloudWatch chỉ ghi `Runtime.ExitError`, không in chuỗi `SIGKILL`).
  - `TC08d` (`OOM`): **`NOT_RUN`** (`hardcrash` chỉ dùng `100/256 MB`).
  - `TC15 attempt01`: **`INCOMPLETE`** lịch sử (thiếu repo root khi scan).
  - Hạ tầng Learner Lab: dùng chung `LabRole` (giới hạn least privilege), không dùng X-Ray, không có SNS actions cho Alarms.
- Chi tiết: [W4-01](docs/knowledge/W4-01-Benchmark-And-Verification.md) · [W4-02](docs/knowledge/W4-02-Metrics-And-Charts.md) · [W4-03](docs/knowledge/W4-03-Cost-Analysis.md) · [W4-08](docs/architecture/W4-08-Architecture-Diagrams.md) · [Chỉ mục minh chứng W4-01](evidence/week-04/W4-01/README.md).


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
