# Nhật ký công việc — Tuần 3

- Khoảng ngày ghi nhật ký (UTC+7, quy ước nội bộ): 19/12/2026–25/12/2026
- Hạn báo cáo: 25/12/2026
- Mục tiêu tuần: Hoàn thiện retry/DLQ/batch/metrics, security, automation và kiểm thử nâng cao.

## Phiên làm việc

| Mã phiên | Ngày | Mã nhiệm vụ | Phút thực tế | Công việc | Minh chứng |
|---|---|---|---:|---|---|
| w03-y0unglewis-001 | 2026-12-19 | W3-03 | 180 | Triển khai cơ chế giả lập lỗi có kiểm soát (transient/persistent fault injection theo orderId qua biến môi trường), viết tài liệu W3-03-Retry-Backoff, bổ sung unit test (76/76 PASS, 9/9 suites), đóng gói và triển khai Lambda Consumer Improved trên AWS Learner Lab, chạy preflight và kiểm thử TC09 (xác minh 3 lần nhận với khoảng cách 59.427s và 60.612s, processingCount=1), thu thập minh chứng và khôi phục cấu hình cuối phiên | [Issue #20](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/20), commit `9760db8`, [Minh chứng](../../evidence/week-03/W3-03/) |

Tính thời gian thực tế dành cho nghiên cứu, thảo luận với AI, soạn và điều chỉnh yêu cầu, đọc hiểu, rà soát, kiểm thử, sửa mã, nghiệm thu và hợp nhất PR. Chỉ loại trừ thời gian AI tự thực thi khi không trực tiếp tham gia và thời gian nghỉ. Không tính trùng, không lấy thời gian CI/commit làm giờ công; chỉ cộng số phút đã xác nhận. Chỉ ghi phút thực tế đã xác nhận (số nguyên dương). Mã phiên duy nhất, ví dụ `w01-login-001`. Ngày ISO YYYY-MM-DD; không dùng ký tự `|` trong ô. Nếu thiếu ngày/giờ, ghi tạm tại [PENDING.md](PENDING.md), không điền giả. Ghi theo **tuần thực tế thực hiện**, không mặc định theo mã nhiệm vụ. Tổng giờ tự động tính qua script; mục tiêu >=480 phút/tuần/sinh viên.

## Ghi chú thực hiện

Ghi rõ dịch vụ/tài nguyên AWS, lỗi gặp phải và cách xử lý trong từng phiên hoặc ghi chú tương ứng với mã phiên. Dẫn link ảnh/log, PR/commit và AI Log khi có; không lặp lại bảng kiểm thử hay khai báo AI. Minh chứng AWS có Account ID, Region, ngày giờ, kết quả; ảnh gốc không crop/chỉnh sửa; không chứa credentials.

## Vướng mắc và kế hoạch tiếp theo

- Vấn đề:
- Cách xử lý:
- Nhiệm vụ tiếp theo:

Lưu nhật ký theo từng tuần tại docs/worklogs/week-01-<github-login>.md. Xem hướng dẫn docs/worklogs/README.md.
