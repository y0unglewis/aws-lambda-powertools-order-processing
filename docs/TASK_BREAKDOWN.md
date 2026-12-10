# Danh sách nhiệm vụ — Giai đoạn 1

Kế hoạch chi tiết, chưa phải tiến độ thực tế. Mỗi dòng là một task có thể chuyển thành GitHub Issue. Tất cả bắt đầu TODO; chỉ chuyển DONE khi đạt acceptance criteria và lưu minh chứng. Không tự tạo issue hoặc assign tài khoản khi chưa được yêu cầu.

## Cách theo dõi

- Trạng thái: TODO / IN PROGRESS / BLOCKED / REVIEW / DONE. P0 bắt buộc, P1 hỗ trợ, P2 tùy chọn. Ưu tiên hoàn thành P0.
- Thời gian dự kiến chỉ để lên kế hoạch, không phải giờ công đã thực hiện. Ghi giờ thực tế theo nhật ký.
- Điều kiện phụ thuộc là mã nhiệm vụ cần hoàn thành trước khi nghiệm thu; có thể chuẩn bị trên máy cá nhân song song.

## Tuần 1 — Nền tảng (10 giờ dự kiến)

| Mã | Nhiệm vụ | Ưu tiên | Giờ dự kiến | Phụ thuộc | Tiêu chí nghiệm thu / minh chứng |
|---|---|---|---:|---|---|
| W1-01 | Thiết lập quy định repository, nhánh Git và danh sách nhiệm vụ | P0 | 1 | — | 10 Markdown được review; task IDs thống nhất; không tạo branch/issue trái phép |
| W1-02 | Tìm hiểu Lambda, API Gateway và serverless | P0 | 1 | — | Ghi chú giải thích trigger, async order submission, 202 |
| W1-03 | Tìm hiểu SQS, Visibility Timeout, DLQ và gửi lại message | P0 | 1.5 | — | Ghi chú at-least-once, receipt/message ID, retry/backoff |
| W1-04 | Tìm hiểu DynamoDB, thiết kế khóa và CloudWatch | P0 | 1.5 | — | Thiết kế Orders/Idempotency keys, TTL, log/metric |
| W1-05 | Tìm hiểu Powertools và phân loại lỗi | P0 | 1.5 | W1-03 | Ghi chú lỗi trùng lặp, transient/permanent, partial batch; không X-Ray |
| W1-06 | Thiết lập Node.js, TypeScript, CLI và công cụ kiểm thử | P0 | 1 | W1-01 | Ghi phiên bản đã kiểm tra, runtime tương thích, local chạy được; không commit credentials |
| W1-07 | Thiết kế sơ đồ, định dạng API/sự kiện và dữ liệu kiểm thử | P0 | 1 | W1-02,W1-03,W1-04,W1-05 | Sơ đồ; POST/GET/health contract, orderId và payload conflict, synthetic fixtures |
| W1-08 | Kiểm tra quyền, ngân sách và nhãn tài nguyên trên Learner Lab | P0 | 1.5 | W1-07 | Kiểm tra LabRole/PassRole và 5 dịch vụ; evidence account/region/time lưu riêng; blocker nếu chưa có lab |

Điều kiện nghiệm thu: diagram/contract + môi trường local + kiểm tra quyền hoặc BLOCKED có lý do + worklog.

## Tuần 2 — Phiên bản cơ sở (10 giờ dự kiến)

| Mã | Nhiệm vụ | Ưu tiên | Giờ dự kiến | Phụ thuộc | Tiêu chí nghiệm thu / minh chứng |
|---|---|---|---:|---|---|
| W2-01 | Khởi tạo dự án TypeScript và cấu hình kiểm thử | P0 | 1 | W1-06,W1-07 | package lock, strict TS, .gitignore, build/test commands |
| W2-02 | Thiết kế DynamoDB và nghiệp vụ phiên bản cơ sở | P0 | 1 | W2-01,W1-08 | Orders/Idempotency schema; fixture reset; baseline có processing count/audit thật để nhận ra side effect lặp, không dựa vào số row ghi đè |
| W2-03 | Thiết lập hàng đợi SQS Standard | P0 | 1 | W1-08,W2-01 | Queue cùng region; visibility và batch config được ghi; tags; smoke test |
| W2-04 | Xây dựng Lambda tiếp nhận đơn hàng | P0 | 1.5 | W2-01,W2-03 | Kiểm tra dữ liệu, gửi vào SQS, 202 khi send thành công, 400 khi invalid; GET đơn đã xử lý/health |
| W2-05 | Xây dựng Lambda xử lý đơn hàng phiên bản cơ sở | P0 | 2 | W2-02,W2-03 | Đọc từng bản ghi, ghi nghiệp vụ và count; lỗi được báo thật; chưa bật partial batch/idempotency |
| W2-06 | Cấu hình API Gateway và mẫu triển khai | P0 | 1 | W2-04,W1-08 | Tuyến API và tích hợp, kiểm soát truy cập, template hoặc script tái lập; không IAM role mới |
| W2-07 | Kiểm thử toàn bộ luồng phiên bản cơ sở trên AWS | P0 | 1.5 | W2-05,W2-06 | POST -> SQS -> consumer -> DynamoDB, GET; evidence thật, log config/region |
| W2-08 | Cố định phiên bản cơ sở và dữ liệu kiểm thử | P0 | 1 | W2-07 | Git tag v0.1.0-baseline; lưu cấu hình/fixtures, evidence; cleanup; worklog |

Điều kiện nghiệm thu: baseline chạy thật; default SQS retry vẫn tồn tại, không mô tả là không có retry.

## Tuần 3 — Độ tin cậy (12 giờ dự kiến)

| Mã | Nhiệm vụ | Ưu tiên | Giờ dự kiến | Phụ thuộc | Tiêu chí nghiệm thu / minh chứng |
|---|---|---|---:|---|---|
| W3-01 | Cài đặt các thư viện Powertools | P0 | 1 | W2-08 | Idempotency, batch, logger, metrics; lockfile; không tracer/X-Ray |
| W3-02 | Xử lý trùng lặp theo từng đơn hàng (Idempotency) | P0 | 2 | W3-01,W2-02 | Khóa orderId, kiểm tra dữ liệu, TTL, conditional/atomic write bảo vệ crash sau ghi; TC04–08 |
| W3-03 | Thử lại, backoff và giả lập lỗi có kiểm soát | P0 | 1.5 | W2-08 | Phân loại lỗi tạm thời/kéo dài; test-only faults, bounded retry; ghi cơ chế AWS native riêng với app retry; TC09 |
| W3-04 | Cấu hình DLQ và phục hồi | P0 | 1 | W3-03 | Redrive policy maxReceiveCount, retention; persistent fail vào DLQ; sau sửa lỗi redrive có kiểm soát, TC10–11 |
| W3-05 | Xử lý lỗi từng phần của batch | P0 | 2 | W3-01,W3-03 | Xử lý từng bản ghi; ReportBatchItemFailures; đúng IDs, test batch local + AWS quan sát batch thật; TC12 |
| W3-06 | Ghi nhật ký có cấu trúc | P0 | 1 | W3-01 | JSON log orderId/messageId/runId, attempt, outcome; không PII; TC13 |
| W3-07 | Thu thập chỉ số tùy chỉnh | P0 | 1 | W3-06,W3-02 | OrdersReceived/Processed, duplicates, processing errors/retries/duration; không dimension high-cardinality; TC14 |
| W3-08 | Tạo CloudWatch Dashboard và cảnh báo | P1 | 1 | W3-07,W3-04 | Dashboard/log queries + DLQ alarm nếu lab cho phép; ghi cost |
| W3-09 | Bảo mật, tích hợp và cố định phiên bản cải tiến | P0 | 1.5 | W3-02,W3-04,W3-05,W3-06,W3-07 | Kiểm thử liên quan PASS hoặc blocker; TC15; tag v0.2.0-reliable; lưu evidence và worklog, cleanup |

Điều kiện nghiệm thu: improved chạy AWS thật, đủ patterns; không tuyên bố exactly-once. Nếu P1 không khả thi, dùng logs/metrics chính thức làm evidence.

## Tuần 4 — Đánh giá và nộp bài (8 giờ dự kiến)

| Mã | Nhiệm vụ | Ưu tiên | Giờ dự kiến | Phụ thuộc | Tiêu chí nghiệm thu / minh chứng |
|---|---|---|---:|---|---|
| W4-01 | Chạy TC01–15 và so sánh trước/sau | P0 | 2 | W2-08,W3-09 | Cùng fixtures/run config; 10/100 events, 1000 nếu được phép; ghi raw results, retry thí nghiệm riêng |
| W4-02 | Tổng hợp số liệu và biểu đồ | P0 | 1 | W4-01 | Input/unique, attempts, side effects, duplicate, errors, DLQ, latency mean/P95; không bịa số liệu |
| W4-03 | Đánh giá chi phí | P0 | 0.5 | W4-01 | Số liệu lab có thời điểm; ước tính tách riêng; pending nếu chưa cập nhật |
| W4-04 | Viết báo cáo và sơ đồ kiến trúc | P0 | 2 | W4-02,W4-03 | Lý thuyết, implementation, evidence, before/after, limitations, AI disclosure, worklogs |
| W4-05 | Chuẩn bị slide và vấn đáp | P0 | 1 | W4-04 | Giải thích được cấu hình, mã nguồn và kiến trúc chung |
| W4-06 | Quay video demo | P0 | 1 | W4-04 | <=10 phút, normal/duplicate/retry/DLQ/batch/CloudWatch; dùng đoạn ghi thật trước nếu chờ retry lâu; không giả lập kết quả |
| W4-07 | Dọn dẹp tài nguyên, kiểm tra repository và phát hành | P0 | 0.5 | W4-06 | Evidence cleanup, cost cuối đợt (hoặc pending có lý do), no secrets, đủ gói nộp, tag v1.0.0 khi nghiệm thu |

Tổng thời gian dự kiến 40 giờ; dự phòng thêm thời gian cho lỗi quyền/deploy, không cam kết đủ trong 40h.

## Danh sách kiểm thử (kết quả kỳ vọng, chưa chạy)

| Mã | Tình huống | Kết quả kỳ vọng của phiên bản cải tiến |
|---|---|---|
| TC01 | Đơn hợp lệ | 202 rồi lưu đơn thành công |
| TC02 | Input lỗi | 400, không enqueue |
| TC03 | GET | Đúng dữ liệu/404 khi chưa tồn tại |
| TC04 | Cùng đơn 3 lần | Một side effect |
| TC05 | 10 yêu cầu trùng đồng thời | Một side effect |
| TC06 | ID khác nhau | Các đơn hợp lệ đều xử lý |
| TC07 | Cùng ID, payload khác | Reject/conflict có log; không ghi đè |
| TC08 | Crash sau write | Retry không lặp side effect |
| TC09 | Lỗi tạm thời | Phục hồi và đo attempts/backoff |
| TC10 | Lỗi kéo dài | Vào DLQ sau redrive threshold |
| TC11 | Phục hồi từ DLQ | Sau fix, redrive có kiểm soát; đúng nghiệp vụ |
| TC12 | Batch có bản ghi lỗi | Chỉ record lỗi retry; xác minh batch AWS thực nhận |
| TC13 | Nhật ký | Structured JSON, correlation, không secret |
| TC14 | Chỉ số | Counts phù hợp với run và định nghĩa metric |
| TC15 | Bảo mật | Access control/throttling phù hợp, không lộ secret; lab limits tuân thủ |

## Quy trình thực nghiệm

Gắn run ID, Git SHA/tag, region, timestamps, config, seed/fixtures, duplicate/fault rate. Reset/namespace dữ liệu từng run để không nhiễu; giữ cùng workload, runtime, memory, timeout và batch settings ngoại trừ biến đang kiểm thử. Chạy nhiều lượt nếu budget cho phép. Đo retry/backoff riêng vì partial batch làm thay đổi hành vi native backoff. Phân biệt Lambda invocations, record attempts, successful business side effects, duplicates bị chặn. Idempotency vẫn phát sinh invocation và persistence I/O; không suy ra tiết kiệm chi phí theo tỷ lệ duplicate. Baseline chỉ trong lab, không có side effects ngoài dữ liệu giả lập. Raw evidence giữ riêng; public report dùng dữ liệu đã che định danh. Không ghi kết quả trước khi chạy.

## Mẫu bàn giao nhiệm vụ

Mã nhiệm vụ / trạng thái / nhánh / PR / phụ thuộc / giờ thực tế / kiểm thử và minh chứng / nội dung AI hỗ trợ / vướng mắc / việc tiếp theo. Cập nhật nhật ký đúng tuần thực hiện.

## Tài liệu tham khảo

- [Lambda SQS error handling](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html)
- [Lambda SQS configuration](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html)
- [Powertools Idempotency](https://docs.aws.amazon.com/powertools/typescript/latest/features/idempotency/)
- [Powertools Batch Processing](https://docs.aws.amazon.com/powertools/typescript/latest/features/batch/)
