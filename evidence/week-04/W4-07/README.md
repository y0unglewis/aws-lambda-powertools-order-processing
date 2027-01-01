# W4-07 — Final cleanup và ngân sách

Final cleanup ngày 01/01/2027 **PASS**. Kiểm kê lúc **07:39:58 UTC (14:39:58 UTC+7)** trên Learner Lab `507796976785`, `us-east-1`, xác nhận inventory đồ án rỗng, `totalReserved = 0`, account concurrent/unreserved `400/400`.

| Bước | Giờ UTC | Quan sát | Log gốc | Ảnh gốc |
|---|---|---|---|---|
| Preflight | 07:29:38 | Xác minh tài khoản, Region, checksum, mapping đã tắt và quota 400/393. | [Log](W4-07-cleanup-preflight_logs.txt) | [Ảnh](W4-07-01-cleanup-preflight.png) |
| Kiểm tra queue | 07:32:54 | Source queue và DLQ đều có visible/in-flight/delayed bằng 0. | [Log](W4-07-queue-check_logs.txt) | [Ảnh](W4-07-02-queue-check.png) |
| Dry run | 07:35:04 | Đối chiếu tài nguyên cần xóa với manifest. | [Log](W4-07-cleanup-dry-run_logs.txt) | [Ảnh](W4-07-03-cleanup-dry-run.png) |
| Cleanup và kiểm kê | 07:38:58–07:39:58 | Cleanup PASS. Kiểm kê rỗng, reserved 0, concurrent/unreserved 400/400. | [Log](W4-07-final-cleanup_logs.txt) | [Ảnh](W4-07-04-final-cleanup.png.png) |
| Ngân sách sau cleanup | Ảnh 01/01/2027 | Used $0.10 of $50 (0,2%), số tích lũy cấp Learner Lab. | — | [Ảnh](W4-07-05-final-budget.png) |

Bốn log khớp nguyên byte với bản trong Downloads. Đã rà soát trực quan năm ảnh gốc và quét mẫu credentials trong log. Các ảnh có thể hiển thị định danh của sinh viên theo chính sách evidence.

W4-07 còn chờ nghiệm thu hồ sơ và phát hành `v1.0.0`. [Issue #33](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/33).
