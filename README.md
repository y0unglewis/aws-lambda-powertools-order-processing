# Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools

**Đồ án môn Điện toán đám mây (Cloud Computing) — Nhóm đề tài Serverless**

| Thông tin | Nội dung |
|---|---|
| Sinh viên | Nguyễn Thị Như Ý |
| MSSV | 24110070 |
| Giảng viên hướng dẫn | Huỳnh Xuân Phụng |
| Học kỳ | HK1, năm học 2026–2027 — đợt 2 |

## Giới thiệu

Đồ án xây dựng hệ thống xử lý đơn hàng giả lập trên AWS theo mô hình Serverless, nhằm nghiên cứu khả năng chịu lỗi và tính nhất quán khi các yêu cầu được gửi lại nhiều lần. Hệ thống sử dụng AWS Lambda, API Gateway, Amazon SQS, Amazon DynamoDB, Amazon CloudWatch và AWS Lambda Powertools.

Hai phiên bản Baseline và Improved được so sánh bằng cùng dữ liệu và điều kiện kiểm thử để đánh giá Idempotency, retry/backoff, xử lý lỗi và phục hồi message.

## Theo dõi tiến độ

| Tuần | Nội dung chính | Hạn báo cáo | Báo cáo / nhật ký |
|---|---|---|---|
| 1 | Nghiên cứu, thiết kế và chuẩn bị môi trường | 11/12/2026 | [Báo cáo](docs/reports/week-01.md) · [Worklog](docs/worklogs/week-01-y0unglewis.md) |
| 2 | Triển khai Baseline, Idempotency và Logger; kiểm thử E2E | 18/12/2026 | [Báo cáo](docs/reports/week-02.md) · [Worklog](docs/worklogs/week-02-y0unglewis.md) |
| 3 | Retry, DLQ, Partial Batch, Metrics, bảo mật và tự động hóa | 25/12/2026 | [Worklog](docs/worklogs/week-03-y0unglewis.md) |
| 4 | Đánh giá, sơ đồ AWS, chi phí, báo cáo và demo | 01/01/2027 | [Worklog](docs/worklogs/week-04-y0unglewis.md) |

[Issues](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues) · [Milestones](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/milestones) · [Tổng hợp giờ công](docs/worklogs/SUMMARY.md) · [Lịch báo cáo](docs/REPORT_SCHEDULE.md)

## Kết quả tuần 2

- [Baseline v0.1.0-baseline](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/v0.1.0-baseline) và Improved đã được triển khai, kiểm thử trên Learner Lab.
- Gửi trùng đơn hàng ba lần qua API Gateway: processingCount giảm từ 3 xuống 1 trong kịch bản kiểm thử. Không suy ra mức giảm chi phí hoặc exactly-once toàn hệ thống.
- 61/61 unit test và 8/8 test suite PASS; [CI](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/49737882102).
- [Minh chứng tuần 1](evidence/week-01/learner-lab/) · [Minh chứng tuần 2](evidence/week-02/) · [Baseline](evidence/week-02/W2-08/BASELINE.md) · [Improved E2E](evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt).

## Thiết lập, triển khai và dọn dẹp

- [Môi trường phát triển và kiểm thử local](docs/setup/ENVIRONMENT.md).
- [Script đóng gói](scripts/package_baseline.py), [deploy/verify/cleanup Baseline](scripts/baseline_aws.py), [script E2E](scripts/test_baseline_e2e.py).
- Khi đóng gói Baseline, dùng mã nguồn từ tag v0.1.0-baseline; tham số --variant chỉ thay đổi tên gói, không tự chuyển mã nguồn.
- [Cấu hình và minh chứng triển khai Improved](evidence/week-02/W2-11/) · [Quy định Learner Lab](docs/AWS_LAB_RULES.md).

Cuối tuần 2, Event Source Mapping đã được vô hiệu hóa; tài nguyên được giữ lại cho tuần 3. Cleanup dry-run PASS, chưa full cleanup. Script tự động hóa hiện tại chưa quản lý toàn bộ tài nguyên Improved; sẽ hoàn thiện ở W3-09. Không chạy cleanup --apply khi chưa xác minh phạm vi, lưu minh chứng và được phép.

## Cấu trúc repository

```text
aws-lambda-powertools-order-processing/
├── .github/                 # Quy trình GitHub và CI
├── src/                     # Mã nguồn TypeScript
├── tests/                   # Kiểm thử unit và integration
├── scripts/                 # Đóng gói, triển khai, kiểm thử AWS và Worklog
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
| [Thiết kế kiến trúc](docs/architecture/ARCHITECTURE.md) | Luồng xử lý, API, dữ liệu và kiểm thử |
| [Ghi chú kiến thức](docs/knowledge/README.md) | Tài liệu nghiên cứu |
| [Quy định Learner Lab](docs/AWS_LAB_RULES.md) | Quyền hạn, chi phí và dọn dẹp |
| [Khai báo sử dụng AI](docs/ai-logs/README.md) | Công cụ hỗ trợ và nhật ký |
| [Quy trình làm việc](CONTRIBUTING.md) | Quy trình Git và review |
