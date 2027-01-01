# Báo cáo tiến độ tuần 4/4

**Đề tài:** Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools (Serverless)\
**Sinh viên:** Nguyễn Thị Như Ý — 24110070\
**Giảng viên hướng dẫn:** Huỳnh Xuân Phụng\
**Thời gian:** 26/12/2026–01/01/2027 (UTC+7); hạn báo cáo: 15:00 ngày 01/01/2027; số liệu cập nhật đến ngày 01/01/2027.\
**Repository:** https://github.com/y0unglewis/aws-lambda-powertools-order-processing

## 1. Mục tiêu và công việc đã thực hiện

**Mục tiêu tuần 4:** So sánh Baseline và Improved trên AWS Learner Lab, hoàn thiện các kiểm thử bổ sung theo phản hồi của GVHD, đánh giá chi phí, chuẩn hóa sơ đồ kiến trúc và chuẩn bị hồ sơ cuối kỳ. Em dùng kết quả thực nghiệm ngày 25/12 để phân tích, sau đó triển khai lại Improved ngày 31/12 để quay video demo trên cùng tài khoản Learner Lab tại `us-east-1`.

| Nhiệm vụ | Công việc và kết quả | Minh chứng GitHub |
|---|---|---|
| W4-01 | Em triển khai hai phiên bản từ stack trống, chạy bốn lượt benchmark và kiểm thử độ tin cậy. Live HTTP 429 và timeout 10 giây đạt PASS. Recovery sau hard crash thành công, SIGKILL còn INCONCLUSIVE, OOM chưa chạy. | [Issue #27](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/27) · [Tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/knowledge/W4-01-Benchmark-And-Verification.md) · [Minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/README.md) |
| W4-02 | Em tổng hợp bảng so sánh 10/100 events và năm biểu đồ để phân tích side effects, độ trễ, retry, concurrency và chi phí. Improved ghi nhận 0 side effect trùng ở cả hai quy mô. | [Issue #28](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/28) · [Tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/knowledge/W4-02-Metrics-And-Charts.md) · [Dữ liệu và biểu đồ](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/feature/w4-01-benchmark/evidence/week-04/W4-02) |
| W4-03 | Em đã hoàn thành phân tích chi phí ước tính, mô phỏng quy mô tháng và biểu đồ, đồng thời thu thập Cost Explorer theo Service và ảnh ngân sách cuối cùng sau cleanup ngày 01/01 ($0.10 / $50 cấp Learner Lab). | [Issue #29](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/29) · [Tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/knowledge/W4-03-Cost-Analysis.md) · [Ảnh và CSV](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-03/README.md) |
| W4-04 | Em đã soạn bản báo cáo cuối kỳ. Bản cuối đang được rà soát và chờ duyệt. | [Issue #30](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/30) |
| W4-06 | Em đã thực nghiệm, ghi hình trên AWS ngày 31/12 và hoàn thành video dựng từ minh chứng gốc. | [Issue #32](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/32) · [Video demo](https://youtu.be/Zi709KuhsOo) · [Chỉ mục minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/README.md) |
| W4-07 | Final cleanup sau demo PASS ngày 01/01. Inventory đồ án rỗng. Hồ sơ bàn giao còn chờ nghiệm thu và phát hành `v1.0.0`. | [Issue #33](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/33) · [Minh chứng cleanup](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-07/README.md) |
| W4-08 | Em hoàn thiện hai sơ đồ Baseline và Improved bằng AWS Architecture Icons. Mỗi sơ đồ có nguồn Draw.io, PNG và PDF, kèm đối chiếu trust boundary và cấu hình đã triển khai. | [Issue #44](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/44) · [Sơ đồ và tài liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/architecture/W4-08-Architecture-Diagrams.md) |

## 2. Triển khai hệ thống và kết quả kiểm thử

### 2.1. Kiến trúc và cấu hình phiên bản Improved (`v0.2.0-reliable`)

Em sử dụng hai phiên bản đã phát hành là Baseline `v0.1.0-baseline` (`976ae65`) và Improved `v0.2.0-reliable` (`f7e79f4`). Riêng kiểm thử timeout thật và hard crash dùng artifact `w4-01-fault` để tạo lỗi sau khi ghi Orders. Bản triển khai để quay demo dùng Improved. [Cấu hình và nguồn artifact](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/knowledge/W4-01-Benchmark-And-Verification.md) · [Manifest demo](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/manifests/w4-06-improved-manifest.json)

| Thành phần | Cấu hình đã triển khai và kiểm chứng |
|---|---|
| Region / Tài khoản | `us-east-1` / `507796976785` (AWS Learner Lab) |
| Lambda API & Consumer | Runtime `nodejs22.x`, `256 MB`, timeout 10 giây. Dùng chung `LabRole`. Reserved concurrency API 2 và Consumer 5, tổng 7 trong giới hạn 10. |
| API Gateway | HTTP API có ba routes dùng `AWS_IAM`. Stage Improved đặt rate 5 request/giây và burst 10. Baseline không đặt tường minh hai giá trị này. |
| SQS Source & DLQ | SQS Standard, `VisibilityTimeout = 60s`, `maxReceiveCount = 5`, SSE-SQS. |
| Event Source Mapping | `BatchSize = 5`, batching window 0, maximum concurrency 5. Improved bật `ReportBatchItemFailures`. |
| DynamoDB | `Orders` dùng khóa `orderId`. Improved bổ sung bảng `Idempotency` với TTL 24 giờ và dùng conditional write để bảo vệ bản ghi Orders. |
| AWS Lambda Powertools | Improved dùng Idempotency, Batch, Logger và Metrics phiên bản `2.37.0`. |
| Giám sát | Dashboard CloudWatch có 8 widgets và 2 alarms. Phiên Learner Lab dùng chung LabRole, không cấu hình SNS actions hoặc X-Ray. |
| Fault injection (test-only) | Demo dùng lỗi tạm thời và lỗi kéo dài theo order ID. Kịch bản timeout 10 giây và hard crash ngày 25/12 sử dụng artifact riêng. |

### 2.2. Kết quả kiểm thử thực tế trên AWS Learner Lab

| Kịch bản                                    | Run ID                                        | Git SHA                | Kết quả                                                        | Quan sát chính                                                                                                                                                                                                                 |
| ------------------------------------------- | --------------------------------------------- | ---------------------- | -------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Fresh deploy Baseline và Improved           | —                                             | `976ae65` / `f7e79f4`  | **PASS**                                                       | Kiểm kê stack trống trước triển khai và xác minh cấu hình sau triển khai. Tổng reserved concurrency từ 0 lên 7. [Minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/README.md)                                                           |
| Benchmark Baseline 10 / 100                 | `W401-20261225130935` / `W401-20261225132911` | `976ae65`              | **PASS**                                                       | Hoàn tất cả hai lượt, lưu requests, invocations và Orders. [Kết quả đối chiếu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-02/benchmark_summary.csv)                                                                                             |
| Benchmark Improved 10 / 100                 | `W401-20261225141117` / `W401-20261225142046` | `f7e79f4`              | **PASS**                                                       | Cùng tỷ lệ trùng 30%, mỗi đơn duy nhất tạo một side effect. [Kết quả đối chiếu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-02/benchmark_summary.csv)                                                                                            |
| TC05 client-retry                           | `W309-20261225143950`                         | `f7e79f4`              | **PASS**                                                       | 2/10 được chấp nhận lần đầu, 10/10 cuối cùng sau 12 retry, một side effect. Strict concurrent tuần 3 giữ kết quả **FAIL** với 2/10 chấp nhận ngay. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/tc05-improved/verification_logs.txt) |
| Live HTTP 429                               | `W401-20261225144810`                         | `f7e79f4`              | **PASS**                                                       | 2 HTTP 200, 7 HTTP 429 và 15 HTTP 503 đi kèm 15 Lambda Throttles. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/throttle429/verification_logs.txt)                                                                                    |
| Retry, DLQ, native redrive và partial batch | Xem ma trận W4-01                             | `f7e79f4`              | **PASS**                                                       | Xác minh lỗi tạm thời tự phục hồi, lỗi kéo dài vào DLQ, native redrive chuyển lại message và mixed batch chỉ retry record lỗi. [Ma trận](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/knowledge/W4-01-Benchmark-And-Verification.md)                                     |
| TC08b — Lambda runtime timeout 10 giây      | `W401-20261225153842`                         | Artifact `w4-01-fault` | **PASS**                                                       | Runtime ghi `Task timed out after 10s`. Sau retry, `processingCount = 1`. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/resilience/timeout10s/verify_logs.txt)                                                                        |
| TC08c — Hard crash                          | `W401-20261225154257`                         | Artifact `w4-01-fault` | **Recovery PASS**, verifier **FAIL**, SIGKILL **INCONCLUSIVE** | CloudWatch ghi `Runtime.ExitError`, đơn phục hồi với `processingCount = 1`. Chưa xác định được tín hiệu kết thúc cụ thể. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/resilience/hardcrash/verify_logs.txt)                          |
| TC08d — OOM                                 | —                                             | —                      | **NOT_RUN**                                                    | Chưa thực nghiệm cạn bộ nhớ trên AWS.                                                                                                                                                                                          |

Em trực tiếp thực nghiệm và ghi hình trên AWS ngày 31/12/2026. Do chất lượng âm thanh và thời lượng bản ghi ban đầu chưa phù hợp, em dựng lại video nộp bằng phần thuyết minh mới, log thực nghiệm gốc, ảnh AWS Console và biểu đồ benchmark. Video trình bày các trích đoạn và minh chứng đã tổng hợp. [Video demo](https://youtu.be/Zi709KuhsOo). Các kịch bản gồm normal order, idempotency, retry, DLQ, native redrive, partial batch và CloudWatch. Em đối chiếu kết quả bằng log của phiên demo. [Chỉ mục demo](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/README.md)

| Kịch bản | Run ID | Git SHA | Kết quả | Quan sát chính |
|---|---|---|---|---|
| Normal order | `W406-20261231142006-NORMAL` (Order ID) | `f7e79f4` | **PASS** | Health trả 200, POST trả 202 ACCEPTED, GET trả 200 khi Orders đã PROCESSED. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-normal-order_logs.txt) |
| Idempotency | `W406-20261231143221-DUP` (Order ID) | `f7e79f4` | **PASS** | Ba request đều nhận 202 ACCEPTED. DynamoDB có một record PROCESSED, `processingCount = 1`, `totalAmount = 300000`. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-duplicate-order_logs.txt) |
| TC09 — Retry | `W303-20261231145102` | `f7e79f4` | **PASS** | Hai lỗi tạm thời, thành công ở attempt 3. Khoảng nhận lại 59,354 và 60,565 giây, đơn chỉ xử lý một lần. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-tc09-retry_logs.txt) |
| TC10 — DLQ | `W304-20261231150824` | `f7e79f4` | **PASS** | Năm lần lỗi kéo dài, các khoảng nhận lại 59,401 / 59,902 / 60,018 / 60,121 giây. Một message vào DLQ, chưa ghi Orders. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-tc10-dlq_logs.txt) |
| TC11 — Native redrive | `W304-20261231150824` | `f7e79f4` | **PASS** | Redrive COMPLETED, chuyển 1 message. Đơn FAULT PROCESSED, `processingCount = 1`. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-tc11-redrive_logs.txt) |
| TC12 — Attempt 01 | `W305-20261231154321` | `f7e79f4` | **INCONCLUSIVE** | Các record vào invocation riêng. Giữ nguyên diagnostics và recovery của lần thử này. [Diagnostics](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-tc12-attempt01-diagnostics_logs.txt) |
| TC12 — Attempt 02 | `W305-20261231155222` | `f7e79f4` | **PASS** | FAULT và OK2 cùng invocation `0a4594de-3dd6-5f28-b18e-f76e41563769`. FAULT retry rồi vào DLQ. Sau recovery, OK1, OK2 và FAULT đều PROCESSED với `processingCount = 1`. [Mixed batch](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-tc12-attempt02_logs.txt) · [Redrive](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-tc12-redrive-diagnostics_logs.txt) |
| TC14 — Monitoring | `W307-20261231164937` | `f7e79f4` | **PASS** | OrdersReceived 12, OrdersProcessed 7, DuplicateOrders 3, OrderErrors 2, OrderRetries 2. ProcessingDuration có 12 mẫu, trung bình 373,729 ms. OrderConflicts thiếu datapoint. Đã kiểm tra Dashboard và 2 Alarms. Lambda Errors Alarm chuyển ALARM rồi trở về OK. [Log](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-tc14-monitoring_logs.txt) |


### 2.3. So sánh Baseline (`v0.1.0-baseline`) và Improved (`v0.2.0-reliable`)

Em dùng cùng tỷ lệ 30% events trùng ở hai quy mô. Mỗi ô bên dưới trình bày theo thứ tự **10 events / 100 events**. [Bảng dữ liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-02/benchmark_summary.csv) · [Phân tích và biểu đồ](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/knowledge/W4-02-Metrics-And-Charts.md)

| Tiêu chí | Baseline (`v0.1.0-baseline`) | Improved (`v0.2.0-reliable`) |
|---|---|---|
| Events | 10 / 100 | 10 / 100 |
| Unique orders | 7 / 70 | 7 / 70 |
| Duplicate events | 3 / 30 | 3 / 30 |
| HTTP 202 | 10 / 100 | 10 / 100 |
| Business side effects | 10 / 100 | 7 / 70 |
| Duplicate side effects | 3 / 30 | 0 / 0 |
| Orders có `processingCount > 1` | 2 / 22 | 0 / 0 |
| Consumer mean duration (ms) | 223,66 / 33,96 | 465,22 / 44,93 |
| Consumer P95 duration (ms) | 528,58 / 56,30 | 935,32 / 103,08 |

Improved loại bỏ các side effect trùng đã quan sát ở cả hai quy mô. SQS Standard vẫn có ngữ nghĩa at-least-once. Bảng Idempotency và conditional write kiểm soát tác động của việc nhận lại message đối với Orders. Ở 100 events, Consumer mean theo invocation tăng khoảng **32,3%**. Mean và P95 trong bảng được đo theo invocation, còn ProcessingDuration của TC14 được ghi theo record.

Mẫu 10 events nhạy với cold start. Improved có 5 cold starts và một retry do tranh chấp bản ghi idempotency, Baseline có 4 cold starts. Các khác biệt về cấu hình gồm bảng Idempotency, partial batch, monitoring và stage throttling. Manifest ghi Improved đặt rate 5 và burst 10, còn hai giá trị của Baseline là `null`. Mỗi phiên bản chỉ chạy một lượt ở mỗi quy mô, nên em chưa tách được ảnh hưởng riêng của từng cấu hình hoặc đo độ biến thiên qua nhiều lượt. [Manifest Baseline](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/baseline-100/manifest.json) · [Manifest Improved](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/improved-100/manifest.json)

**Kiểm thử local:** Typecheck, lint và build đã chạy thành công. Jest đạt 103/103 trên 10 suites. Python regression với UTF-8 đạt 118 bài và bỏ qua 2 bài cần Pillow. Đây là kết quả kiểm thử cục bộ, trình bày riêng với kết quả AWS.

## 3. Phân công và giờ công

Em trực tiếp thực hiện các nhiệm vụ và xác nhận thời gian thực tế trong worklog. Hai phiên có nhiều nhiệm vụ được tính một lần trong nhóm `MULTI-TASK`. Khoản 90 phút chuẩn bị báo cáo tuần 3 được ghi riêng vào tuần 4 theo yêu cầu GVHD. Worklog dùng W1-01 theo quy ước quản lý thời gian chuẩn bị báo cáo khi chưa có mã riêng.

| Nhiệm vụ | Issue | Phút thực tế |
|---|---:|---:|
| W1-01 — Chuẩn bị báo cáo tuần 3, ghi vào tuần 4 | — | 90 |
| W4-01, W4-02, W4-03, W4-08 — Trao đổi AI, benchmark, chi phí và kiến trúc | #27, #28, #29, #44 | 60 |
| W4-04 — Soạn và chỉnh sửa báo cáo Word | #30 | 200 |
| W4-06 — Chuẩn bị kịch bản và môi trường demo | #32 | 50 |
| W4-06 — Triển khai AWS, kiểm thử và quay video | #32 | 300 |
| W4-03, W4-06 — Thu hồi minh chứng và kiểm tra chi phí | #29, #32 | 60 |
| W4-04 — Đọc, rà soát và hoàn thiện báo cáo | #30 | 90 |
| **Tổng tuần 4** | | **850 (14 giờ 10 phút)** |

Tại thời điểm nộp báo cáo tuần 3, em ghi 550, 805 và 800 phút cho ba tuần đầu, tổng **2.155 phút**. Khi đó **3/3 tuần đã nộp** đạt mốc 480 phút mỗi tuần. Worklog sau đó bổ sung phiên `w03-y0unglewis-007` ngày 25/12, gồm **180 phút triển khai, benchmark, kiểm thử và cleanup W4-01 trên AWS**. Phiên này thuộc tuần 3 theo ngày thực hiện và độc lập với 90 phút chuẩn bị báo cáo tuần 3 ghi ở tuần 4. [Worklog tuần 3](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/worklogs/week-03-y0unglewis.md) · [Lịch báo cáo](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/REPORT_SCHEDULE.md)

Lũy kế bốn tuần, em ghi **550 / 805 / 980 / 850 phút**, tổng **3.185 phút (53 giờ 05 phút)** và **4/4 tuần** đạt ít nhất 480 phút. Tổng tuần 4 gồm 760 phút công việc đã ghi trước đó và 90 phút chuẩn bị báo cáo tuần 3. [Worklog tuần 4](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/worklogs/week-04-y0unglewis.md) · [Tổng hợp giờ công](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/worklogs/SUMMARY.md)

## 4. Khó khăn, cách xử lý và giới hạn thực tế

- **Kiểm thử đồng thời và kiểm thử lỗi:** Em giữ kết quả strict concurrent FAIL để thể hiện giới hạn API reserved concurrency bằng 2. Kết quả client-retry 10/10 phản ánh tổng số request được chấp nhận sau retry. Với hard crash, recovery đã được kiểm chứng, còn verifier giữ FAIL do thiếu dấu hiệu xác nhận SIGKILL. OOM chưa thực hiện.
- **Thu thập minh chứng partial batch:** Lần đầu demo bị split batch. Em giữ log của lần đầu và thử lại để có mixed invocation chứa FAULT và OK2. Trình xác minh native redrive ban đầu timeout, nên em đối chiếu kết quả Orders, queue và lịch sử redrive trước khi kết luận về recovery.
- **Giới hạn Learner Lab và benchmark:** Em dùng LabRole có sẵn và giữ tổng reserved concurrency trong giới hạn lab. Kết quả bốn lượt benchmark cho thấy mức tăng latency và chi phí ở cấu hình đã chạy. Cỡ mẫu và sự khác biệt cấu hình giới hạn khả năng suy rộng kết quả.


**Phản hồi yêu cầu bổ sung của GVHD từ tuần 3**

| Yêu cầu | Kết quả và minh chứng |
|---|---|
| Fresh deployment từ môi trường sạch | **PASS** cho cả Baseline và Improved, có kiểm kê trước và xác minh sau triển khai. [W4-01](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/README.md) |
| Live HTTP 429 và timeout 10 giây | Cả hai **PASS**. Có log HTTP 429 thực tế và log runtime timeout với phục hồi sau retry. [HTTP 429](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/throttle429/verification_logs.txt) · [Timeout](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/resilience/timeout10s/verify_logs.txt) |
| Hard crash/SIGKILL và OOM | Recovery PASS, verifier FAIL và SIGKILL **INCONCLUSIVE**. OOM **NOT_RUN**. [Diagnostics](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/W4-01-hardcrash-diagnostics_logs.txt) |
| Đối chứng 10/100 events | Đã hoàn thành bốn lượt ở tỷ lệ trùng 30%. Mục 2.3 trình bày side effects, mean/P95 và giới hạn so sánh. [Bảng số liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-02/benchmark_summary.csv) |
| Giữ ảnh gốc có PII và xác nhận sao lưu | Em giải trình quyết định giữ ảnh và kết quả kiểm tra lại gói sao lưu bên dưới. [Hồ sơ tuần 3](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/reports/week-03.md) |
| Số tuần đạt giờ công và thời gian chuẩn bị báo cáo | Em trình bày riêng mốc 3/3 tuần đã nộp và mốc hiện tại 4/4 tuần. 90 phút chuẩn bị báo cáo tuần 3 nằm ở tuần 4. [Tổng hợp giờ công](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/worklogs/SUMMARY.md) |

- **Giải trình giữ ảnh:** Em chụp toàn màn hình để minh chứng thể hiện đầy đủ tài khoản, môi trường triển khai và thời điểm thực hiện. Em giữ các ảnh gốc đã công bố để bảo toàn tính nguyên bản, lịch sử thực hiện và khả năng đối chiếu.
- **Xác nhận sao lưu riêng tư:** Em lưu 88 ảnh gốc ngoài repository trong `week-03-historical-png-pii-backup-20261221.zip`, dung lượng **14.655.608 bytes**, SHA256 `FE4891ACBE745A806EE31E32DEBC107BBEBDD03F673911E1FA4643B84875F65B`. Hồ sơ tuần 3 ghi 88/88 ảnh khớp SHA256.

## 5. Chi phí và trạng thái tài nguyên AWS cuối phiên

- **Chi phí ước tính từ benchmark (W4-03):** Em dùng số đo Lambda Billed Duration, số request, thao tác DynamoDB và dung lượng log ước tính để tính biến phí theo đơn giá `us-east-1` trước Free Tier. Ở 100 events, biến phí Improved tăng khoảng **31,4%**. Các request trùng vẫn đi qua API Gateway, SQS và Lambda, đồng thời Improved phát sinh conditional write ở bảng Idempotency và ghi thêm log/metrics. Lợi ích đo được là giảm side effects trùng. [Mô hình chi phí](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/knowledge/W4-03-Cost-Analysis.md) · [Biểu đồ](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-02/chart_05_cost_breakdown_and_scaling.png)

| Events | Baseline | Improved |
|---:|---:|---:|
| 10 | $0.00005814 | $0.00008860 |
| 100 | $0.00039139 | $0.00051431 |

- **Mô phỏng theo tháng:** Chi phí Improved trước Free Tier là **$5.3525**, **$5.8254** và **$10.5540** cho 10.000, 100.000 và 1.000.000 events/tháng. Các mức trên gồm giả định định phí CloudWatch **$5.30/tháng**. [Dữ liệu mô phỏng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-02/cost_simulation.csv)
- **Cost Explorer và ngân sách Learner Lab:** Ngày 01/01/2027 em đã truy cập Cost Explorer và lưu ảnh Monthly, Daily cùng CSV, kỳ 01/12–31/12/2026, nhóm theo Service với chỉ số Unblended cost. Giao diện hiển thị **10 nhóm dịch vụ**, tổng **`-$0.00`**. Tổng trong CSV là `-1.746e-7 USD`. Learner Lab hiển thị **Used $0.10 of $50 (0,2%)**, phản ánh sử dụng tích lũy của lab. Cost Explorer có thể làm tròn và cập nhật trễ. Số liệu chưa tách theo tag nên em chưa xác định được chi phí thực tế riêng của đồ án. W4-03 đã hoàn thành nội dung phân tích và thu thập. Ảnh ngân sách sau final cleanup vẫn hiển thị **$0.10 / $50 (0,2%)** ở cấp Learner Lab. [Ảnh sau cleanup](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-07/W4-07-05-final-budget.png). [Ảnh và CSV](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-03/README.md)
- **Sao lưu minh chứng:** SHA256 gói demo khớp giá trị bàn giao, 41/41 checksum nội bộ hợp lệ và 42/42 tệp trong `original/` khớp nguyên byte với archive. [Chỉ mục demo và checksum](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/README.md).
- **Trạng thái tài nguyên cuối tuần 4:** Final cleanup ngày 01/01/2027 **PASS**. Kiểm kê lúc **07:39:58 UTC (14:39:58 UTC+7)** trên Learner Lab `507796976785`, `us-east-1`, xác nhận inventory đồ án rỗng, `totalReserved = 0`, account concurrent/unreserved `400/400`. Event source mapping đã tắt và source queue cùng DLQ đều có số message visible, in-flight và delayed bằng 0 trước khi xóa. Cleanup sau benchmark ngày 25/12 cũng đã được xác minh. [Final cleanup](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-07/README.md) · [Cleanup benchmark](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/W4-01-final-post-cleanup_logs.txt).

## 6. Kế hoạch tuần 4

Sau mốc báo cáo tuần 4, em tiếp tục các phần còn lại để chuẩn bị phản biện ngày **04/01/2027** và báo cáo hội đồng ngày **12/01/2027** theo [lịch báo cáo](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/REPORT_SCHEDULE.md). Em chưa xác định số giờ dự kiến cho các phần dưới đây.

| Nhiệm vụ | Issue | Nội dung dự kiến | Giờ dự kiến |
|---|---|---|---:|
| W4-06 | [#32](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/32) | Kiểm tra quyền xem, thời lượng tối đa 10 phút và xác nhận hình thức video dựng lại khi nghiệm thu. | — |
| W4-04 | [#30](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/30) | Hoàn thiện báo cáo cuối kỳ, duyệt khai báo AI và rà chữ ký theo hồ sơ. | — |
| W4-07 | [#33](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/33) | Kiểm tra hồ sơ bàn giao, chuẩn bị phản biện và nghiệm thu trước khi phát hành. | — |

## 7. Công khai việc sử dụng AI

Nhật ký AI tuần 4 đã được duyệt đầy đủ từ AI-01 đến AI-05. AI-01 và AI-02 được duyệt ngày 27/12/2026. AI-03, AI-04 và AI-05 được duyệt ngày 01/01/2027. [AI Log tuần 4](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/ai-logs/week-04.md)

- **OpenAI ChatGPT** (`GPT-6.2 Sol High`): hỗ trợ hướng dẫn thực nghiệm, phân tích số liệu và đánh giá benchmark, chi phí và kiến trúc.
- **Google Antigravity** (`Gemini Neon High`): hỗ trợ script benchmark, regression tests, tổng hợp số liệu, biểu đồ, mô phỏng chi phí và sơ đồ AWS.


## 8. Minh chứng chính

- [Toàn bộ minh chứng tuần 4](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/feature/w4-01-benchmark/evidence/week-04) · [W4-01 — Ma trận kiểm thử và kết quả benchmark](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/knowledge/W4-01-Benchmark-And-Verification.md) · [W4-02 — Dữ liệu và biểu đồ](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/feature/w4-01-benchmark/evidence/week-04/W4-02).
- [W4-03 — Cost Explorer, CSV và ngân sách Learner Lab](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-03/README.md) · [Phân tích chi phí](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/knowledge/W4-03-Cost-Analysis.md).
- [Video demo](https://youtu.be/Zi709KuhsOo) · [W4-06 — Log gốc, Run IDs và ảnh demo](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/README.md) · [TC12 — Mixed invocation](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-tc12-attempt02_logs.txt) · [TC14 — CloudWatch](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-06/original/logs/W4-06-tc14-monitoring_logs.txt).
- [W4-07 — Final cleanup và ngân sách](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-07/README.md) · [Cleanup sau benchmark](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/W4-01-final-cleanup_logs.txt) · [Kiểm kê sau cleanup benchmark](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/evidence/week-04/W4-01/raw/W4-01-final-post-cleanup_logs.txt) · [W4-08 — Draw.io, PNG và PDF](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/architecture/W4-08-Architecture-Diagrams.md).
- [Worklog tuần 4](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/worklogs/week-04-y0unglewis.md) · [Tổng hợp giờ công](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/worklogs/SUMMARY.md) · [AI Log tuần 4](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/feature/w4-01-benchmark/docs/ai-logs/week-04.md).

---
