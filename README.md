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

## Giới thiệu

Đồ án xây dựng hệ thống xử lý đơn hàng giả lập trên AWS theo mô hình Serverless, nhằm nghiên cứu khả năng chịu lỗi và tính nhất quán dữ liệu khi yêu cầu bị gửi lại nhiều lần hoặc xảy ra lỗi xử lý bất đồng bộ. Hệ thống sử dụng **AWS Lambda (`Node.js 22.x`)**, **Amazon API Gateway (HTTP API)**, **Amazon SQS Standard + DLQ**, **Amazon DynamoDB (On-Demand)**, **Amazon CloudWatch** và **AWS Lambda Powertools `v2.37.0`**.

Hai phiên bản **Baseline (`v0.1.0-baseline`)** và **Improved (`v0.2.0-reliable`)** được đối chứng trên cùng bộ dữ liệu và môi trường **AWS Learner Lab (`us-east-1`, Account `507796976785`)** để đánh giá: **Idempotency**, **retry/backoff**, **DLQ & Native SQS Redrive**, **Partial Batch Failure**, **Powertools Metrics / Dashboard / Alarms**, **bảo mật (`AWS_IAM` + TLS)** và **chi phí**.

## Sơ đồ kiến trúc (As-Built — W4-08)

Tài liệu chi tiết, trust boundary và lý do lựa chọn dịch vụ: [W4-08-Architecture-Diagrams.md](docs/architecture/W4-08-Architecture-Diagrams.md).

### Baseline Architecture (`v0.1.0-baseline`)

[Mở file nguồn `.drawio`](docs/architecture/baseline-architecture.drawio) · [Bản vector `.pdf`](docs/architecture/baseline-architecture.pdf) · [Ảnh `.png`](docs/architecture/baseline-architecture.png)

![Baseline Architecture v0.1.0](docs/architecture/baseline-architecture.png)

### Improved Architecture (`v0.2.0-reliable`)

[Mở file nguồn `.drawio`](docs/architecture/improved-architecture.drawio) · [Bản vector `.pdf`](docs/architecture/improved-architecture.pdf) · [Ảnh `.png`](docs/architecture/improved-architecture.png)

![Improved Architecture v0.2.0](docs/architecture/improved-architecture.png)

## Tổng hợp giờ công

| Tuần | Giờ công đã xác nhận | Nhật ký |
|---|---:|---|
| 1 | 550 phút (9h10p) | [Worklog](docs/worklogs/week-01-y0unglewis.md) |
| 2 | 805 phút (13h25p) | [Worklog](docs/worklogs/week-02-y0unglewis.md) |
| 3 | 980 phút (16h20p) | [Worklog](docs/worklogs/week-03-y0unglewis.md) |
| 4 | 850 phút (14h10p) | [Worklog](docs/worklogs/week-04-y0unglewis.md) |
| **Tổng (4/4 tuần đạt ≥ 480 phút)** | **3.185 phút (53h05p)** | [SUMMARY](docs/worklogs/SUMMARY.md) |

## Cấu trúc repository

```text
aws-lambda-powertools-order-processing/
├── .github/                 # GitHub Actions CI
├── src/                     # Mã nguồn TypeScript (API Lambda, Consumer Lambda, Powertools)
├── tests/                   # 10 bộ Jest unit tests, 1 integration test, 12 bộ Python regression tests
├── scripts/                 # Đóng gói, deploy/cleanup, kiểm thử AWS, benchmark, biểu đồ và worklog
├── docs/
│   ├── architecture/        # Thiết kế hệ thống, sơ đồ Baseline/Improved (.drawio/.png/.pdf), fixtures
│   ├── knowledge/           # Tài liệu nghiên cứu W1, W3-03..09 và phân tích W4-01..03
│   ├── setup/               # Hướng dẫn môi trường phát triển và Learner Lab
│   ├── worklogs/            # Nhật ký giờ công tuần 1–4, SUMMARY.md
│   ├── ai-logs/             # Khai báo sử dụng AI tuần 1–4
│   └── reports/             # Báo cáo tiến độ Markdown hằng tuần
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
| [Tổng hợp giờ công](docs/worklogs/SUMMARY.md) | Giờ công thực tế đã xác nhận trong 4 tuần |
| [Khai báo sử dụng AI](docs/ai-logs/README.md) | Quy tắc và nhật ký sử dụng AI tuần 1–4 |
| [Quy định Learner Lab](docs/AWS_LAB_RULES.md) | Quyền hạn, chi phí, an toàn và dọn dẹp |
| [Quy trình đóng góp](CONTRIBUTING.md) | Quy trình Git, branch, PR và tag phát hành |
| [Bảo mật](SECURITY.md) | Quy tắc xử lý thông tin nhạy cảm và secrets |
