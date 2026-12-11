# Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools

**Đồ án môn Điện toán đám mây (Cloud Computing) — Nhóm đề tài Serverless**

| Thông tin | Nội dung |
|---|---|
| Sinh viên | Nguyễn Thị Như Ý |
| MSSV | 24110070 |
| Giảng viên hướng dẫn | Huỳnh Xuân Phụng |
| Học kỳ | HK1, năm học 2026–2027 — đợt 2 |

## Giới thiệu

Đồ án xây dựng hệ thống xử lý đơn hàng giả lập trên AWS theo mô hình Serverless, nhằm nghiên cứu khả năng chịu lỗi và tính nhất quán khi các yêu cầu được gửi lại nhiều lần. Hệ thống sử dụng AWS Lambda, API Gateway, Amazon SQS, Amazon DynamoDB và Amazon CloudWatch. AWS Lambda Powertools hỗ trợ triển khai Idempotency, xử lý lỗi theo từng message, ghi log có cấu trúc và thu thập chỉ số nghiệp vụ.

Hai phiên bản cơ sở (Baseline) và cải tiến (Improved) được thiết kế để so sánh bằng cùng dữ liệu và điều kiện kiểm thử, qua đó đánh giá tác động của các cơ chế chống xử lý trùng, retry/backoff và phục hồi lỗi. Kết quả đánh giá sẽ dựa trên minh chứng thực tế từ AWS Learner Lab.

## Theo dõi tiến độ và giờ công

| Tuần | Nội dung chính | Hạn báo cáo | Báo cáo / nhật ký |
|---|---|---|---|
| 1 | Nghiên cứu, thiết kế và chuẩn bị môi trường | 11/12/2026 | [Báo cáo](docs/reports/week-01.md) · [Worklog](docs/worklogs/week-01-y0unglewis.md) |
| 2 | Xây dựng và kiểm thử Baseline | 18/12/2026 | [Worklog](docs/worklogs/week-02-y0unglewis.md) |
| 3 | Tích hợp Powertools và xử lý lỗi | 25/12/2026 | [Worklog](docs/worklogs/week-03-y0unglewis.md) |
| 4 | Đánh giá, hoàn thiện báo cáo và demo | 01/01/2027 | [Worklog](docs/worklogs/week-04-y0unglewis.md) |

- [Danh sách nhiệm vụ (Issues)](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues) · [Tiến độ theo tuần (Milestones)](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/milestones)
- [Tổng hợp giờ công đã xác nhận](docs/worklogs/SUMMARY.md) · [Lịch báo cáo](docs/REPORT_SCHEDULE.md) · [Minh chứng tuần 1](evidence/week-01/learner-lab/)

Tuần 1: **550 phút (9 giờ 10 phút)** đã xác nhận. Giờ công được tổng hợp từ nhật ký thực tế; yêu cầu tối thiểu 8 giờ mỗi tuần. Trạng thái Issue và nhật ký được theo dõi riêng, không lấy số giờ dự kiến làm số giờ thực tế.

## Cấu trúc repository

```text
aws-lambda-powertools-order-processing/
├── .github/                 # Quy trình GitHub và CI
├── src/                     # Mã nguồn TypeScript
├── tests/                   # Kiểm thử
├── scripts/                 # Công cụ quản lý và tổng hợp Worklog
├── docs/
│   ├── architecture/        # Thiết kế hệ thống và dữ liệu kiểm thử
│   ├── knowledge/           # Ghi chú kiến thức AWS
│   ├── setup/               # Môi trường phát triển và Learner Lab
│   ├── worklogs/            # Nhật ký, tổng hợp giờ công
│   ├── ai-logs/             # Khai báo AI
│   └── reports/             # Báo cáo tiến độ
├── evidence/                # Ảnh, log và minh chứng theo tuần
├── AGENTS.md                # Quy định hỗ trợ bằng AI
└── README.md
```

## Tài liệu dành cho giảng viên

| Tài liệu | Nội dung |
|---|---|
| [Yêu cầu đồ án](docs/PROJECT_REQUIREMENTS.md) | Yêu cầu và tiêu chí nghiệm thu |
| [Kế hoạch thực hiện](docs/ROADMAP.md) | Lộ trình 4 tuần |
| [Danh sách nhiệm vụ](docs/TASK_BREAKDOWN.md) | Nhiệm vụ và tiêu chí hoàn thành |
| [Thiết kế kiến trúc](docs/architecture/ARCHITECTURE.md) | Luồng xử lý, API, dữ liệu và kịch bản kiểm thử |
| [Ghi chú kiến thức](docs/knowledge/README.md) | Tài liệu nghiên cứu tuần 1 |
| [Quy định Learner Lab](docs/AWS_LAB_RULES.md) | Quyền hạn, chi phí và dọn dẹp |
| [Khai báo sử dụng AI](docs/ai-logs/README.md) | Công cụ hỗ trợ và nhật ký đã duyệt |
| [Quy trình làm việc](CONTRIBUTING.md) | Quy trình Git và review |
