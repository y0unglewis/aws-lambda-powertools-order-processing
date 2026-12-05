# Roadmap — Phase 1

4 tuần tính từ ngày bắt đầu do GVHD xác nhận. Mỗi sinh viên >=8h/tuần. Ước tính solo 40h (10/10/12/8); không phải worklog. Nếu 2 người, mỗi người vẫn phải đạt tối thiểu 32h và có đóng góp riêng.

| Tuần | Mục tiêu | Gate / đầu ra |
|---|---|---|
| 1 | Foundation | Repo rules, kiến thức, architecture/data contracts, quyền/budget lab, tags, worklog |
| 2 | Baseline | API -> SQS -> Lambda -> DynamoDB chạy trên AWS; fixtures, baseline tag v0.1.0-baseline, evidence |
| 3 | Reliability | Powertools Idempotency, retry/backoff, DLQ, batch, logger/metrics, security, tests; v0.2.0-reliable |
| 4 | Evaluation | Before/After, số liệu, cost, cleanup, report/diagram, worklogs, video <=10 phút, v1.0.0 |

## Gate rules

- Tuần 1: nếu lab chưa cấp, hoàn thành thiết kế/local; đánh dấu AWS BLOCKED.
- Tuần 2: giữ baseline bằng tag bất biến; không coi SQS mặc định không có retry. Baseline chỉ dùng dữ liệu giả lập và phạm vi lab.
- Tuần 3: test duplicate/concurrent/conflict/crash, transient/persistent error, partial batch, log/metrics. Không tuyên bố exactly-once.
- Tuần 4: chạy cùng fixtures và điều kiện so sánh; lưu kết quả gốc trước cleanup. Chỉ release khi đủ bằng chứng hoặc ghi rõ giới hạn chưa đạt.

P0: yêu cầu GVHD. P1: unit tests, script tái lập, IaC, dashboard/alarms theo quyền/budget. P2: UI nếu dư thời gian. Không làm Phase 2/3 trong 4 tuần.

Chi tiết công việc, dependency và ownership: [TASK_BREAKDOWN.md](TASK_BREAKDOWN.md). Worklog: [WORKLOG_TEMPLATE.md](WORKLOG_TEMPLATE.md).
