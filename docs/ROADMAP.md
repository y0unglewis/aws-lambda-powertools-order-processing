# Kế hoạch — Giai đoạn 1

Bắt đầu 04/12/2026. Xem [lịch báo cáo](REPORT_SCHEDULE.md) và các mốc phản biện, hội đồng. Tối thiểu 8 giờ/tuần theo yêu cầu giảng viên. Thời gian dự kiến 40 giờ (10/10/12/8); không phải số giờ đã thực hiện.

| Tuần | Hạn báo cáo | Mục tiêu | Điều kiện nghiệm thu / đầu ra |
|---|---|---|---|
| 1 | 11/12/2026 | Nền tảng | Repo rules, kiến thức, architecture/data contracts, quyền/budget lab, tags, worklog |
| 2 | 18/12/2026 | Phiên bản cơ sở | API -> SQS -> Lambda -> DynamoDB chạy trên AWS; fixtures, baseline tag v0.1.0-baseline, evidence |
| 3 | 25/12/2026 | Xử lý lỗi và độ tin cậy | Powertools Idempotency, retry/backoff, DLQ, batch, logger/metrics, security, tests; v0.2.0-reliable |
| 4 | 01/01/2027 | Đánh giá và nộp bài | Before/After, số liệu, cost, cleanup, report/diagram, worklogs, video <=10 phút, v1.0.0 |

## Điều kiện nghiệm thu từng tuần

- Tuần 1: nếu lab chưa cấp, hoàn thành thiết kế/local; đánh dấu AWS BLOCKED.
- Tuần 2: giữ baseline bằng tag bất biến; không coi SQS mặc định không có retry. Baseline chỉ dùng dữ liệu giả lập và phạm vi lab.
- Tuần 3: test duplicate/concurrent/conflict/crash, transient/persistent error, partial batch, log/metrics. Không tuyên bố exactly-once.
- Tuần 4: chạy cùng fixtures và điều kiện so sánh; lưu kết quả gốc trước cleanup. Chỉ release khi đủ bằng chứng hoặc ghi rõ giới hạn chưa đạt.

P0: yêu cầu GVHD. P1: unit tests, script tái lập, IaC, dashboard/alarms theo quyền/budget. P2: UI nếu dư thời gian. Không làm Phase 2/3 trong 4 tuần.

Chi tiết công việc, điều kiện phụ thuộc: [TASK_BREAKDOWN.md](TASK_BREAKDOWN.md). Nhật ký: [WORKLOG_TEMPLATE.md](WORKLOG_TEMPLATE.md).
