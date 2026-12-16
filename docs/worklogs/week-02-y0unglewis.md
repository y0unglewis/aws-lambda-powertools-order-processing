# Nhật ký công việc — Tuần 2

- Khoảng ngày ghi nhật ký (UTC+7, quy ước nội bộ): 12/12/2026–18/12/2026
- Hạn báo cáo: 18/12/2026
- Mục tiêu tuần: Đồng bộ tài liệu, triển khai Baseline và Powertools trên AWS.

## Phiên làm việc

| Mã phiên | Ngày | Mã nhiệm vụ | Phút thực tế | Công việc | Minh chứng |
|---|---|---|---:|---|---|
| w02-y0unglewis-001 | 2026-12-12 | W2-00 | 90 | Đọc Rubric, rà soát và điều chỉnh kế hoạch tuần 2–4, đồng bộ Issues và tài liệu dự án | [Issue #43](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/43) |
| w02-y0unglewis-002 | 2026-12-15 | W2-12 | 60 | Ôn tập IAM, LabRole, PassRole, TypeScript và AWS SDK v3; thực hiện hai bài kiểm tra kiến thức (8/8 và 12/12) | Bài kiểm tra kiến thức |
| w02-y0unglewis-003 | 2026-12-15 | W2-01 | 70 | Chuẩn bị môi trường lập trình, xây dựng model đơn hàng, kiểm thử local, kiểm tra Learner Lab, LabRole, Lambda Account Limits, Cost Explorer và kết thúc phiên Lab | [Issue #10](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/10), [Minh chứng](../../evidence/week-02/W2-01/) |
| w02-y0unglewis-004 | 2026-12-15 | W2-12 | 30 | Tìm hiểu DynamoDB, Partition Key, Atomic Counter, Conditional Write và thực hiện bài kiểm tra kiến thức (8/12) | Bài kiểm tra kiến thức |
| w02-y0unglewis-005 | 2026-12-15 | W2-02 | 120 | Xây dựng và đọc hiểu Order Service, Order Repository, sửa lỗi ESLint và Jest, kiểm thử local, triển khai DynamoDB Orders, kiểm thử CLI và SDK, kiểm tra ghi đồng thời, payload conflict và cleanup dữ liệu thử nghiệm | [Issue #11](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/11), [Minh chứng](../../evidence/week-02/W2-02/) |
| w02-y0unglewis-006 | 2026-12-15 | W2-12 | 10 | Tìm hiểu SQS Standard, FIFO, Visibility Timeout, Batch Size, DLQ và thực hiện bài kiểm tra kiến thức (6/8) | Bài kiểm tra kiến thức |
| w02-y0unglewis-007 | 2026-12-15 | W2-03 | 20 | Triển khai SQS Standard và DLQ, cấu hình encryption, tags, redrive policy, kiểm thử SendMessage, ReceiveMessage và DeleteMessage bằng AWS CLI | [Issue #12](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/12), [Minh chứng](../../evidence/week-02/W2-03/) |
| w02-y0unglewis-008 | 2026-12-15 | W2-04 | 45 | Tìm hiểu Lambda Handler, xây dựng Order Validator, SQS Service và Lambda API Handler, sửa lỗi ESLint, thực hiện 37 unit test, đóng gói và triển khai Lambda Node.js 22 bằng LabRole, kiểm thử invocation, kiểm tra CloudWatch Logs và cleanup dữ liệu thử nghiệm | [Issue #13](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/13), [Minh chứng](../../evidence/week-02/W2-04/) |
| w02-y0unglewis-009 | 2026-12-15 | W2-05 | 45 | Xây dựng Order Event Validator và Lambda Consumer Handler, thực hiện 48 unit test, triển khai Lambda bằng LabRole, cấu hình SQS Event Source Mapping, sửa lỗi script CLI, kiểm thử tích hợp, xác minh CloudWatch Logs và cleanup dữ liệu thử nghiệm | [Issue #14](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/14), [Minh chứng](../../evidence/week-02/W2-05/) |
| w02-y0unglewis-010 | 2026-12-15 | W2-06 | 70 | Triển khai API Gateway HTTP API, cấu hình Routes, Lambda Integration và IAM Authentication, kiểm thử HTTP API, xây dựng script tự động hóa triển khai Baseline, xác minh cấu hình tài nguyên AWS, kiểm tra kế hoạch cleanup và đóng gói Baseline trên môi trường local | [Issue #15](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/15), [Minh chứng](../../evidence/week-02/W2-06/) |
| w02-y0unglewis-011 | 2026-12-15 | W2-07 | 40 | Xây dựng và thực hiện script kiểm thử end-to-end Baseline trên AWS, kích hoạt SQS Event Source Mapping, khắc phục lỗi GIT_SHA, kiểm thử TC01–03 và gửi trùng đơn hàng, xác minh processingCount (NORMAL: 1, DUP: 3), đối chiếu CloudWatch Logs và kiểm tra Orders Queue, DLQ không còn message | [Issue #16](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/16), [Minh chứng](../../evidence/week-02/W2-07/) |
| w02-y0unglewis-012 | 2026-12-16 | W2-08 | 40 | Kiểm tra mã nguồn Baseline, xác minh cấu hình AWS sau khi khởi động lại Learner Lab, xử lý lỗi Event Source Mapping, đối chiếu Lambda CodeSHA256, lưu dữ liệu kiểm thử và chuẩn bị Git tag, xây dựng phương án cô lập dữ liệu bằng Run ID | [Issue #17](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/17), [Minh chứng](../../evidence/week-02/W2-08/) |
| w02-y0unglewis-013 | 2026-12-16 | W2-09 | 45 | Cài đặt AWS Lambda Powertools Idempotency và Logger, cập nhật dependencies và lockfile, xây dựng cấu hình Idempotency theo orderId với TTL 24 giờ và kiểm tra payload, chuẩn bị Logger và biến môi trường, bổ sung 5 unit test và kiểm thử toàn bộ dự án với 53/53 unit test thành công | [Issue #18](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/18), src/config/powertools.ts, tests/unit/powertools.test.cjs |
| w02-y0unglewis-014 | 2026-12-16 | W2-10 | 60 | Tích hợp Powertools Idempotency và Conditional Write, bổ sung unit test, đóng gói và triển khai Lambda Consumer trên AWS Learner Lab, tạo bảng DynamoDB Idempotency, xác minh TTL, encryption và tags, kiểm thử TC04, TC06, TC07, đối chiếu dữ liệu DynamoDB và CloudWatch Logs, khắc phục lỗi kiểm thử, thu thập minh chứng và kích hoạt lại Event Source Mapping | [Issue #19](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/19), [Minh chứng](../../evidence/week-02/W2-10/) |

Tính thời gian thực tế dành cho nghiên cứu, thảo luận với AI, soạn và điều chỉnh yêu cầu, đọc hiểu, rà soát, kiểm thử, sửa mã, nghiệm thu và hợp nhất PR. Chỉ loại trừ thời gian AI tự thực thi khi không trực tiếp tham gia và thời gian nghỉ. Không tính trùng, không lấy thời gian CI/commit làm giờ công; chỉ cộng số phút đã xác nhận. Chỉ ghi phút thực tế đã xác nhận (số nguyên dương). Mã phiên duy nhất, ví dụ `w01-login-001`. Ngày ISO YYYY-MM-DD; không dùng ký tự `|` trong ô. Nếu thiếu ngày/giờ, ghi tạm tại [PENDING.md](PENDING.md), không điền giả. Ghi theo **tuần thực tế thực hiện**, không mặc định theo mã nhiệm vụ. Tổng giờ tự động tính qua script; mục tiêu >=480 phút/tuần/sinh viên.

## Ghi chú thực hiện

Ghi rõ dịch vụ/tài nguyên AWS, lỗi gặp phải và cách xử lý trong từng phiên hoặc ghi chú tương ứng với mã phiên. Dẫn link ảnh/log, PR/commit và AI Log khi có; không lặp lại bảng kiểm thử hay khai báo AI. Minh chứng AWS có Account ID, Region, ngày giờ, kết quả; ảnh gốc không crop/chỉnh sửa; không chứa credentials.

## Vướng mắc và kế hoạch tiếp theo

- Vấn đề:
- Cách xử lý:
- Nhiệm vụ tiếp theo:

Lưu nhật ký theo từng tuần tại docs/worklogs/week-01-<github-login>.md. Xem hướng dẫn docs/worklogs/README.md.
