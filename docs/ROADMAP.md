# Kế hoạch — Giai đoạn 1

Thời gian: 04/12/2026–01/01/2027. Xem [lịch báo cáo](REPORT_SCHEDULE.md). Tối thiểu 8 giờ mỗi tuần. Tổng kế hoạch 45 giờ (10/18/8/9), không phải giờ công thực tế; điều chỉnh theo quyền Lab và công việc phát sinh.

| Tuần | Hạn báo cáo | Mục tiêu | Đầu ra |
|---|---|---|---|
| 1 | 11/12/2026 | Nghiên cứu và thiết kế | Kiến trúc, nền tảng local, kiểm tra quyền đọc Lab, worklog; GVHD đã duyệt |
| 2 | 18/12/2026 | Triển khai Baseline và Powertools | Đồng bộ tài liệu; kiểm chứng quyền tạo tài nguyên; API → SQS → Lambda → DynamoDB chạy thật; v0.1.0-baseline; tích hợp Idempotency và Logger, kiểm thử trên AWS; evidence và worklog |
| 3 | 25/12/2026 | Độ tin cậy, bảo mật và tự động hóa | Retry/backoff, DLQ recovery, partial batch, metrics, alarms/dashboard nếu được phép, kiểm thử nâng cao, tái triển khai bằng script/IaC; v0.2.0-reliable |
| 4 | 01/01/2027 | Đánh giá và hoàn thiện | So sánh trước/sau, Cost Explorer, cleanup, sơ đồ AWS Icons, báo cáo PDF/DOCX 15–30 trang, video <=10 phút, worklogs, AI declaration, Authorship Check, v1.0.0 khi nghiệm thu |

## Điều kiện nghiệm thu

- Tuần 1: giữ nguyên báo cáo và kết quả đã duyệt; quyền tạo tài nguyên chưa được kiểm chứng.
- Tuần 2: Baseline có retry/DLQ native, giữ tag bất biến trước khi tích hợp Powertools. Ứng dụng có Idempotency và Logger phải được triển khai và kiểm thử thật, không chỉ cài thư viện. Ghi blocker nếu bị từ chối quyền.
- Tuần 3: kiểm thử concurrent duplicate/crash, transient/persistent error, partial batch, log/metrics; kiểm chứng security và khả năng dựng lại toàn bộ hệ thống. Không tuyên bố exactly-once.
- Tuần 4: cùng fixtures và điều kiện so sánh, tải phù hợp giới hạn Lab; lưu kết quả gốc trước cleanup; đủ hồ sơ theo Rubric.
- Mỗi bước AWS: ảnh/log gốc có Account ID, Region, ngày giờ và kết quả; không crop/chỉnh sửa ảnh; không lưu credentials. Commit đều trong tuần, ghi giờ thực tế theo từng đầu việc.

P0: bắt buộc; P1: hỗ trợ (bao gồm ôn tập linh hoạt); P2: tùy chọn. Không mở rộng Phase 2/3 hoặc UI ngoài phạm vi khi chưa có thời gian và chấp thuận.

Chi tiết: [TASK_BREAKDOWN.md](TASK_BREAKDOWN.md). Nhật ký: [WORKLOG_TEMPLATE.md](WORKLOG_TEMPLATE.md).
