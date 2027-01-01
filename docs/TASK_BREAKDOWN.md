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

## Tuần 2 — Triển khai Baseline và Powertools (18 giờ dự kiến)

| Mã | Nhiệm vụ | Ưu tiên | Giờ dự kiến | Phụ thuộc | Tiêu chí nghiệm thu / minh chứng |
|---|---|---|---:|---|---|
| W2-00 | [Rà soát và đồng bộ tài liệu dự án](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/43) | P0 | 1 | W1-01–W1-08 | Đồng bộ Issues, Rubric, tài liệu, milestone; rút gọn ENVIRONMENT; giữ nguyên tuần 1; kiểm tra CI/worklog |
| W2-01 | [Kiểm chứng quyền triển khai và chuẩn bị cấu trúc ứng dụng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/10) | P0 | 1 | W2-00,W1-06,W1-07,W1-08 | LabRole, account/region/budget, Cost Explorer, giới hạn concurrency; quyền Create/PassRole xác minh qua triển khai thật; cấu trúc source |
| W2-02 | [Triển khai DynamoDB và nghiệp vụ phiên bản cơ sở](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/11) | P0 | 1 | W2-01 | Orders, PutItem/GetItem, encryption/tags, processingCount nguyên tử, reset/namespace; Idempotency ở W2-10 |
| W2-03 | [Triển khai SQS Standard và DLQ](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/12) | P0 | 1 | W2-01 | Queue/DLQ, redrive, retention, visibility, encryption/tags, smoke test; batch ở W2-05 |
| W2-04 | [Xây dựng Lambda tiếp nhận và truy vấn đơn hàng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/13) | P0 | 1.5 | W2-01,W2-02,W2-03 | POST 202/400/503, GET orders/health, đóng gói/deploy Lambda bằng LabRole, test local và invocation AWS |
| W2-05 | [Xây dựng Lambda xử lý đơn hàng phiên bản cơ sở](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/14) | P0 | 2 | W2-02,W2-03 | Xử lý record, ghi Orders/count, event source mapping, timeout/batch, lỗi thật; chưa partial batch/idempotency |
| W2-06 | [Triển khai API Gateway và tích hợp hệ thống](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/15) | P0 | 1 | W2-04,W2-05 | HTTP API, routes, access control, script/IaC deploy Baseline, README deploy/cleanup, gọi endpoint thật |
| W2-07 | [Kiểm thử toàn bộ luồng phiên bản cơ sở trên AWS](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/16) | P0 | 1.5 | W2-05,W2-06 | TC01–03; gửi trùng, processingCount, Git SHA/config/fixtures, ảnh và log thật |
| W2-08 | [Cố định phiên bản cơ sở và dữ liệu kiểm thử](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/17) | P0 | 1 | W2-07 | Tag v0.1.0-baseline, đối chứng, reset/namespace, cleanup có kiểm soát |
| W2-09 | [Cài đặt và tích hợp thư viện Powertools](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/18) | P0 | 1 | W2-08 | Idempotency/Logger, lockfile, build/test; batch/metrics ở tuần 3; không X-Ray |
| W2-10 | [Triển khai Powertools Idempotency](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/19) | P0 | 2 | W2-09,W2-02 | Bảng Idempotency, encryption/tags, TTL, key orderId/payload, conditional write; TC04/06/07 trên AWS |
| W2-11 | [Powertools Logger và kiểm thử phiên bản tích hợp trên AWS](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/23) | P0 | 2 | W2-09,W2-10,W2-06 | JSON logs, TC13, end-to-end thật có Powertools, CloudWatch, gửi trùng, Git SHA/config, evidence và cleanup |
| W2-12 | [Ôn tập và bổ sung kiến thức phục vụ triển khai AWS](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/42) | P1 | 2 | W1-02–W1-05,W1-07 | Ôn kiến trúc, IAM, SQS, DynamoDB, TypeScript/SDK/Powertools; học song song, ghi giờ thực tế, không tính trùng |

Điều kiện nghiệm thu: Baseline và ứng dụng tích hợp Idempotency/Logger chạy thật trên AWS; evidence và worklog.

## Tuần 3 — Độ tin cậy, bảo mật và tự động hóa (8 giờ dự kiến)

| Mã | Nhiệm vụ | Ưu tiên | Giờ dự kiến | Phụ thuộc | Tiêu chí nghiệm thu / minh chứng |
|---|---|---|---:|---|---|
| W3-03 | [Thử lại, backoff và giả lập lỗi có kiểm soát](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/20) | P0 | 1.5 | W2-08,W2-11 | TC09, transient/persistent, bounded retry, native/app retry, test-only faults |
| W3-04 | [Kiểm thử DLQ và phục hồi message](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/21) | P0 | 1 | W3-03,W2-03 | TC10–11, persistent fail vào DLQ, redrive có kiểm soát |
| W3-05 | [Xử lý lỗi từng phần của batch](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/22) | P0 | 2 | W2-09,W3-03 | Powertools Batch, lockfile, ReportBatchItemFailures, đúng messageId, TC12, batch AWS thực nhận |
| W3-07 | [Thu thập chỉ số tùy chỉnh](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/24) | P0 | 1 | W2-10,W2-11 | Powertools Metrics, lockfile, counts/duration, dimensions hữu hạn, TC14 |
| W3-08 | [Tạo CloudWatch Dashboard và cảnh báo](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/25) | P0 | 1 | W3-07,W3-04 | Dashboard, metrics, DLQ/error alarms, evidence/cost; ghi blocker nếu Lab không cho phép |
| W3-09 | [Bảo mật, tích hợp và cố định phiên bản cải tiến](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/26) | P0 | 1.5 | W2-10,W2-11,W3-03,W3-04,W3-05,W3-07 | TC05/08/15, kiểm soát quyền/encryption/concurrency, script/IaC tái triển khai và cleanup, README, tag v0.2.0-reliable |

Điều kiện nghiệm thu: Improved chạy AWS thật; kiểm thử nâng cao, security, automation, monitoring; ghi giới hạn thực tế.

## Tuần 4 — Đánh giá và hoàn thiện (8 giờ dự kiến)

| Mã | Nhiệm vụ | Ưu tiên | Giờ dự kiến | Phụ thuộc | Tiêu chí nghiệm thu / minh chứng |
|---|---|---|---:|---|---|
| W4-01 | [Chạy TC01–15 và so sánh trước/sau](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/27) | P0 | 2 | W2-08,W3-09 | Cùng fixtures/config, 10/100 events (1000 nếu được phép), giới hạn concurrency, raw results |
| W4-02 | [Tổng hợp số liệu và biểu đồ](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/28) | P0 | 1 | W4-01 | Input/unique, attempts, side effects, duplicate, errors, DLQ, latency mean/P95 |
| W4-03 | [Đánh giá chi phí](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/29) | P0 | 0.5 | W4-01 | Cost Explorer theo service/tag, thời điểm, tối ưu chi phí, phân biệt ước tính; blocker nếu thiếu quyền |
| W4-04 | [Viết báo cáo cuối kỳ](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/30) | P0 | 2 | W4-02,W4-03,W4-08 | PDF/DOCX 15–30 trang, sơ đồ AWS, security, implementation/test/cost, lỗi/giới hạn, references, Appendix A/B |
| W4-06 | [Quay video demo](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/32) | P0 | 1 | W4-04 | <=10 phút, demo live AWS, normal/duplicate/retry/DLQ/batch/CloudWatch, tự giải thích |
| W4-07 | [Dọn dẹp tài nguyên, kiểm tra repository và phát hành](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/33) | P0 | 0.5 | W4-04,W4-06,W4-08 | 8 thành phần hồ sơ, tên thư mục/chữ ký, cleanup/cost/no secrets; tag v1.0.0 khi nghiệm thu |
| W4-08 | [Vẽ và hoàn thiện sơ đồ kiến trúc AWS](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/44) | P0 | 1 | W3-09,W4-01 | AWS Icons, đúng cấu hình đã triển khai, file nguồn chỉnh sửa và PNG/PDF, giải thích lựa chọn dịch vụ |

Điều kiện nghiệm thu: Đủ 8 thành phần hồ sơ cuối kỳ và cleanup; chuẩn bị Authorship Check.

*Ghi chú điều chỉnh kế hoạch:* `W4-05` ([Issue #31](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/31)) đã được loại khỏi kế hoạch và đóng với trạng thái `Not planned` vì giảng viên không yêu cầu slide PowerPoint; buổi Authorship Check thực hiện dưới hình thức hỏi đáp trực tiếp dựa trên hồ sơ, mã nguồn, cấu hình và minh chứng của đồ án.

Tổng thời gian dự kiến 44 giờ; dự phòng thêm cho lỗi quyền, triển khai và báo cáo. Không phải giờ công thực tế.

Mỗi bước AWS lưu ảnh/log gốc có Account ID, Region, ngày giờ và kết quả; không crop/chỉnh sửa ảnh, không chứa credentials. Commit đều trong tuần và ghi Worklog theo đầu việc.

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

Gắn run ID, Git SHA/tag, region, timestamps, config, seed/fixtures, duplicate/fault rate. Reset/namespace dữ liệu từng run để không nhiễu; giữ cùng workload, runtime, memory, timeout và batch settings ngoại trừ biến đang kiểm thử. Chạy nhiều lượt nếu budget cho phép. Đo retry/backoff riêng vì partial batch làm thay đổi hành vi native backoff. Phân biệt Lambda invocations, record attempts, successful business side effects, duplicates bị chặn. Idempotency vẫn phát sinh invocation và persistence I/O; không suy ra tiết kiệm chi phí theo tỷ lệ duplicate. Baseline chỉ trong lab, không có side effects ngoài dữ liệu giả lập. Lưu ảnh/log gốc có Account ID, Region, ngày giờ; không crop/chỉnh sửa ảnh. Chỉ công khai evidence không chứa credentials hoặc PII ngoài thông tin báo cáo được phép; nếu ảnh gốc có bí mật thì không push, chụp lại an toàn. Không ghi kết quả trước khi chạy.

## Mẫu bàn giao nhiệm vụ

Mã nhiệm vụ / trạng thái / nhánh / PR / phụ thuộc / giờ thực tế / kiểm thử và minh chứng / nội dung AI hỗ trợ / vướng mắc / việc tiếp theo. Cập nhật nhật ký đúng tuần thực hiện.

## Tài liệu tham khảo

- [Lambda SQS error handling](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html)
- [Lambda SQS configuration](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html)
- [Powertools Idempotency](https://docs.aws.amazon.com/powertools/typescript/latest/features/idempotency/)
- [Powertools Batch Processing](https://docs.aws.amazon.com/powertools/typescript/latest/features/batch/)
