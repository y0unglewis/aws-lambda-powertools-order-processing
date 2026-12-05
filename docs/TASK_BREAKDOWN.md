# Task Breakdown — Phase 1

Kế hoạch chi tiết, chưa phải tiến độ thực tế. Mỗi dòng là một task có thể chuyển thành GitHub Issue. Tất cả bắt đầu TODO; chỉ chuyển DONE khi đạt acceptance criteria và lưu minh chứng. Không tự tạo issue hoặc assign tài khoản khi chưa được yêu cầu.

## Ownership

- A: maintainer/team lead, phụ trách architecture, API, nghiệp vụ và DynamoDB/idempotency.
- B: thành viên thứ hai (chưa xác định), phụ trách SQS, retry/DLQ, batch, monitoring, automation. A/B cùng review và thực nghiệm; mỗi người có worklog riêng.
- Nếu solo: A nhận cả phần B; bỏ P2 và đơn giản hóa P1 trước, không bỏ P0. Giờ ước tính là công sức solo để lên lịch; nếu 2 người, mỗi người vẫn cần >=8h/tuần với học, review, AWS thực hành và báo cáo. Không bịa giờ.
- Trạng thái: TODO / IN PROGRESS / BLOCKED / REVIEW / DONE; P0 bắt buộc, P1 hỗ trợ, P2 tùy chọn. Dependency là ID của task cần hoàn thành trước khi nghiệm thu; có thể chuẩn bị local song song.

## Week 1 — Foundation (10h solo)

| ID | Task | Owner | Priority | Hours | Depends on | Acceptance criteria / evidence |
|---|---|---|---|---:|---|---|
| W1-01 | Repo rules, branch workflow và backlog | A | P0 | 1 | — | 10 Markdown được review; task IDs thống nhất; không tạo branch/issue trái phép |
| W1-02 | Lambda, API Gateway, serverless | A | P0 | 1 | — | Note giải thích trigger, async order submission, 202 |
| W1-03 | SQS, visibility, DLQ, redelivery | B | P0 | 1.5 | — | Note at-least-once, receipt/message ID, retry/backoff |
| W1-04 | DynamoDB, key design và CloudWatch | A | P0 | 1.5 | — | Thiết kế Orders/Idempotency keys, TTL, log/metric |
| W1-05 | Powertools patterns và error classification | B | P0 | 1.5 | W1-03 | Note duplicate, transient/permanent, partial batch; không X-Ray |
| W1-06 | Setup Node.js/TS/CLI/test tooling | A | P0 | 1 | W1-01 | Ghi phiên bản đã kiểm tra, runtime tương thích, local chạy được; không commit credentials |
| W1-07 | Diagram, API/event contract, fixtures | A | P0 | 1 | W1-02,W1-03,W1-04,W1-05 | Diagram; POST/GET/health contract, orderId và payload conflict, synthetic fixtures |
| W1-08 | Lab preflight, quyền/budget, tags | B | P0 | 1.5 | W1-07 | Kiểm tra LabRole/PassRole và 5 dịch vụ; evidence account/region/time lưu riêng; blocker nếu chưa có lab |

Gate: diagram/contract + môi trường local + kiểm tra quyền hoặc BLOCKED có lý do + worklog.

## Week 2 — Baseline (10h solo)

| ID | Task | Owner | Priority | Hours | Depends on | Acceptance criteria / evidence |
|---|---|---|---|---:|---|---|
| W2-01 | Khởi tạo TS project và test config | A | P0 | 1 | W1-06,W1-07 | package lock, strict TS, .gitignore, build/test commands |
| W2-02 | DynamoDB schema và baseline nghiệp vụ | A | P0 | 1 | W2-01,W1-08 | Orders/Idempotency schema; fixture reset; baseline có processing count/audit thật để nhận ra side effect lặp, không dựa vào số row ghi đè |
| W2-03 | SQS Standard Queue | B | P0 | 1 | W1-08,W2-01 | Queue cùng region; visibility và batch config được ghi; tags; smoke test |
| W2-04 | Order API Lambda | A | P0 | 1.5 | W2-01,W2-03 | Validate, send SQS, 202 khi send thành công, 400 khi invalid; GET đơn đã xử lý/health |
| W2-05 | Baseline Order Processor | A | P0 | 2 | W2-02,W2-03 | Parse từng record, ghi nghiệp vụ và count; lỗi được báo thật; chưa bật partial batch/idempotency |
| W2-06 | API Gateway và deployment template | B | P0 | 1 | W2-04,W1-08 | Routes/integration, kiểm soát truy cập, template hoặc script tái lập; không IAM role mới |
| W2-07 | End-to-end baseline trên AWS | A+B | P0 | 1.5 | W2-05,W2-06 | POST -> SQS -> consumer -> DynamoDB, GET; evidence thật, log config/region |
| W2-08 | Freeze baseline, test fixtures | A | P0 | 1 | W2-07 | Git tag v0.1.0-baseline; lưu cấu hình/fixtures, evidence; cleanup; worklog |

Gate: baseline chạy thật; default SQS retry vẫn tồn tại, không mô tả là không có retry.

## Week 3 — Reliability (12h solo)

| ID | Task | Owner | Priority | Hours | Depends on | Acceptance criteria / evidence |
|---|---|---|---|---:|---|---|
| W3-01 | Powertools packages | A | P0 | 1 | W2-08 | Idempotency, batch, logger, metrics; lockfile; không tracer/X-Ray |
| W3-02 | Idempotency per order | A | P0 | 2 | W3-01,W2-02 | Key orderId, payload validation, TTL, conditional/atomic write bảo vệ crash sau ghi; TC04–08 |
| W3-03 | Retry/backoff và controlled fault injection | B | P0 | 1.5 | W2-08 | Transient/persistent classification; test-only faults, bounded retry; ghi cơ chế AWS native riêng với app retry; TC09 |
| W3-04 | DLQ và recovery | B | P0 | 1 | W3-03 | Redrive policy maxReceiveCount, retention; persistent fail vào DLQ; sau sửa lỗi redrive có kiểm soát, TC10–11 |
| W3-05 | Partial batch response | B | P0 | 2 | W3-01,W3-03 | Per-record processing; ReportBatchItemFailures; đúng IDs, test batch local + AWS quan sát batch thật; TC12 |
| W3-06 | Structured logging | B | P0 | 1 | W3-01 | JSON log orderId/messageId/runId, attempt, outcome; không PII; TC13 |
| W3-07 | Custom metrics | B | P0 | 1 | W3-06,W3-02 | OrdersReceived/Processed, duplicates, processing errors/retries/duration; không dimension high-cardinality; TC14 |
| W3-08 | CloudWatch dashboard/alarms | B | P1 | 1 | W3-07,W3-04 | Dashboard/log queries + DLQ alarm nếu lab cho phép; ghi cost |
| W3-09 | Security, integration, freeze improved | A+B | P0 | 1.5 | W3-02,W3-04,W3-05,W3-06,W3-07 | Tests liên quan PASS hoặc blocker; TC15; tag v0.2.0-reliable; lưu evidence và worklog, cleanup |

Gate: improved chạy AWS thật, đủ patterns; không tuyên bố exactly-once. Nếu P1 không khả thi, dùng logs/metrics chính thức làm evidence.

## Week 4 — Evaluation and submission (8h solo)

| ID | Task | Owner | Priority | Hours | Depends on | Acceptance criteria / evidence |
|---|---|---|---|---:|---|---|
| W4-01 | Chạy TC01–15 và before/after | A+B | P0 | 2 | W2-08,W3-09 | Cùng fixtures/run config; 10/100 events, 1000 nếu được phép; ghi raw results, retry thí nghiệm riêng |
| W4-02 | Tổng hợp số liệu và biểu đồ | B | P0 | 1 | W4-01 | Input/unique, attempts, side effects, duplicate, errors, DLQ, latency mean/P95; không bịa số liệu |
| W4-03 | Đánh giá chi phí | B | P0 | 0.5 | W4-01 | Số liệu lab có thời điểm; ước tính tách riêng; pending nếu chưa cập nhật |
| W4-04 | Báo cáo & diagram | A+B | P0 | 2 | W4-02,W4-03 | Lý thuyết, implementation, evidence, before/after, limitations, AI disclosure, worklogs |
| W4-05 | Slide và vấn đáp | A+B | P0 | 1 | W4-04 | Mỗi người giải thích phần của mình và kiến trúc chung |
| W4-06 | Video demo | A+B | P0 | 1 | W4-04 | <=10 phút, normal/duplicate/retry/DLQ/batch/CloudWatch; dùng đoạn ghi thật trước nếu chờ retry lâu; không giả lập kết quả |
| W4-07 | Cleanup, repo audit, release | A+B | P0 | 0.5 | W4-06 | Evidence cleanup, cost cuối đợt (hoặc pending có lý do), no secrets, đủ gói nộp, tag v1.0.0 khi nghiệm thu |

Ước tính 40h tổng solo; dự phòng thêm thời gian cho lỗi quyền/deploy, không cam kết đủ trong 40h.

## Test matrix (expected results, NOT RUN)

| ID | Scenario | Expected improved |
|---|---|---|
| TC01 | Đơn hợp lệ | 202 rồi lưu đơn thành công |
| TC02 | Input lỗi | 400, không enqueue |
| TC03 | GET | Đúng dữ liệu/404 khi chưa tồn tại |
| TC04 | Cùng đơn 3 lần | Một side effect |
| TC05 | 10 concurrent duplicates | Một side effect |
| TC06 | ID khác nhau | Các đơn hợp lệ đều xử lý |
| TC07 | Cùng ID, payload khác | Reject/conflict có log; không ghi đè |
| TC08 | Crash sau write | Retry không lặp side effect |
| TC09 | Transient fault | Phục hồi và đo attempts/backoff |
| TC10 | Persistent fault | Vào DLQ sau redrive threshold |
| TC11 | Recover DLQ | Sau fix, redrive có kiểm soát; đúng nghiệp vụ |
| TC12 | Mixed batch | Chỉ record lỗi retry; xác minh batch AWS thực nhận |
| TC13 | Logs | Structured JSON, correlation, không secret |
| TC14 | Metrics | Counts phù hợp với run và định nghĩa metric |
| TC15 | Security | Access control/throttling phù hợp, không lộ secret; lab limits tuân thủ |

## Experiment protocol

Gắn run ID, Git SHA/tag, region, timestamps, config, seed/fixtures, duplicate/fault rate. Reset/namespace dữ liệu từng run để không nhiễu; giữ cùng workload, runtime, memory, timeout và batch settings ngoại trừ biến đang kiểm thử. Chạy nhiều lượt nếu budget cho phép. Đo retry/backoff riêng vì partial batch làm thay đổi hành vi native backoff. Phân biệt Lambda invocations, record attempts, successful business side effects, duplicates bị chặn. Idempotency vẫn phát sinh invocation và persistence I/O; không suy ra tiết kiệm chi phí theo tỷ lệ duplicate. Baseline chỉ trong lab, không có side effects ngoài dữ liệu giả lập. Raw evidence giữ riêng; public report dùng dữ liệu đã che định danh. Không ghi kết quả trước khi chạy.

## Task handoff template

Task ID / owner / status / branch / PR / dependencies / actual hours / tests and evidence / AI-assisted / blocker / next action. Mỗi người update worklog tuần của mình. Khi thêm thành viên, xác nhận lại A/B và tải công việc theo tuần; không gán người chưa xác nhận.

## References

- [Lambda SQS error handling](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html)
- [Lambda SQS configuration](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html)
- [Powertools Idempotency](https://docs.aws.amazon.com/powertools/typescript/latest/features/idempotency/)
- [Powertools Batch Processing](https://docs.aws.amazon.com/powertools/typescript/latest/features/batch/)
