# Khai báo sử dụng AI — Tuần 3

- Công cụ: ChatGPT, Antigravity
- Model: GPT-6.2 Sol Instant, GPT-6.2 Sol Medium, GPT-6.2 Sol High, Gemini Neon Medium, Gemini Neon High
- Các prompt được chuẩn hóa cách diễn đạt, giữ nguyên nội dung yêu cầu thực tế.

## AI-01 — W3-03

- **Công cụ AI:** ChatGPT
- **Phiên bản/model:** GPT-6.2 Sol Medium
- **Trạng thái:** APPROVED (ngày duyệt: 19/12/2026)

**Prompt đã dùng:** Hướng dẫn triển khai W3-03 về cơ chế retry, backoff và giả lập lỗi có kiểm soát (transient/persistent fault injection) cho Lambda Consumer, viết script kiểm thử TC09 trên AWS Learner Lab, thu thập minh chứng và khôi phục cấu hình sau kiểm thử.

**Nội dung AI tạo ra:** Đề xuất cấu hình biến môi trường cho fault injection (`src/config/fault-injection.ts`), cập nhật `src/handlers/consumer.handler.ts`, bổ sung unit test (`tests/unit/fault-injection.test.cjs`), tài liệu `docs/knowledge/W3-03-Retry-Backoff.md`, script kiểm thử `scripts/test_retry_tc09.py` và hướng dẫn các lệnh deploy/verify/cleanup trên AWS.

**Phần em đã sửa và hoàn thiện:** Em rà soát mã nguồn và tài liệu, chạy typecheck/lint/build và 76/76 unit tests (9/9 suites) trên máy cá nhân, trực tiếp đóng gói và deploy Lambda Consumer Improved trên AWS Learner Lab, cấu hình fault injection, chạy preflight và kiểm thử TC09 xác nhận 3 lần nhận (khoảng cách 59.427s và 60.612s) với `processingCount = 1`, lưu ảnh/log minh chứng và tắt fault injection cùng Event Source Mapping sau khi kiểm thử.

**Minh chứng:** [Issue #20](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/20), commit `9760db8`, `evidence/week-03/W3-03/`.

## AI-02 — W3-04

- **Công cụ AI:** Antigravity
- **Phiên bản/model:** Gemini Neon Medium
- **Trạng thái:** APPROVED (ngày duyệt: 20/12/2026)

**Prompt đã dùng:** Triển khai W3-04 theo Issue #21 về DLQ và native SQS redrive. Xây dựng tài liệu thiết kế, script kiểm thử TC10 và TC11, hướng dẫn thực hiện trên AWS Learner Lab, thu thập minh chứng và khôi phục cấu hình sau kiểm thử. Tuân thủ các quy định của repository và không sử dụng SendMessage thay thế native SQS redrive khi gặp giới hạn quyền.

**Nội dung AI tạo ra:**
- Xây dựng tài liệu thiết kế DLQ và native SQS redrive.
- Xây dựng script kiểm thử TC10 và TC11.
- Hỗ trợ triển khai kiểm thử lỗi kéo dài và thu thập minh chứng trên AWS.

**Phần em đã sửa và hoàn thiện:**
- Thực hiện các bước kiểm thử trên AWS Learner Lab.
- Kiểm tra kết quả retry, DLQ và trạng thái dữ liệu trong DynamoDB.
- Rà soát các lỗi phát sinh trong quá trình thực hiện và tiếp tục hiệu chỉnh với ChatGPT.

## AI-03 — W3-04

- **Công cụ AI:** ChatGPT
- **Phiên bản/model:** GPT-6.2 Sol Instant
- **Trạng thái:** APPROVED (ngày duyệt: 20/12/2026)

**Prompt đã dùng:** Rà soát script kiểm thử TC10 và TC11, phân tích log thực nghiệm, hướng dẫn tiếp tục triển khai W3-04 trên AWS Learner Lab. Kiểm tra native SQS redrive, kết quả xử lý đơn hàng, trạng thái queue và cấu hình cuối phiên. Đánh giá các hạn chế của script và xây dựng yêu cầu cải thiện để tăng độ tin cậy của kiểm thử.

**Nội dung AI tạo ra:**
- Hỗ trợ kiểm tra và nghiệm thu kết quả TC10, TC11.
- Hướng dẫn xác minh native SQS redrive và dữ liệu trong DynamoDB.
- Hướng dẫn tắt fault injection, vô hiệu hóa Event Source Mapping và giữ lại tài nguyên phục vụ W3-05.
- Rà soát minh chứng, phát hiện các hạn chế của script và đề xuất cải thiện.

**Phần em đã sửa và hoàn thiện:**
- Trực tiếp thực hiện các lệnh kiểm thử và xác minh trên AWS.
- Đối chiếu kết quả CloudWatch Logs, SQS và DynamoDB.
- Thu thập ảnh chụp màn hình và log thực nghiệm.
- Kiểm tra nội dung đề xuất trước khi tiếp tục cải thiện script.

## AI-04 — W3-04

- **Công cụ AI:** Antigravity
- **Phiên bản/model:** Gemini Neon High
- **Trạng thái:** APPROVED (ngày duyệt: 20/12/2026)

**Prompt đã dùng:** Cải thiện script kiểm thử TC10 và TC11 dựa trên kết quả rà soát. Siết chặt kiểm tra attempt, tương quan orderId, runId và messageId; xác định chính xác native redrive task; kiểm tra số lượng message được chuyển; phân biệt lỗi quyền truy cập với lỗi API hoặc cấu hình. Bổ sung unit/regression tests mock và cập nhật tài liệu thiết kế. Không thay đổi minh chứng AWS đã thu thập và không tự thực hiện lại kiểm thử trên AWS.

**Nội dung AI tạo ra:**
- Cải thiện cơ chế xác minh attempt 1–5 của TC10.
- Bổ sung cơ chế xác định danh tính native SQS redrive task và kiểm tra số lượng message được chuyển.
- Tăng độ chính xác khi tương quan CloudWatch Logs sau redrive.
- Phân biệt lỗi AccessDenied với các lỗi API hoặc cấu hình khác.
- Cập nhật tài liệu về tác động của ReceiveMessage đối với ApproximateReceiveCount.
- Bổ sung 18 unit/regression tests mock.

**Phần em đã sửa và hoàn thiện:**
- Rà soát source code và kết quả kiểm thử local.
- Kiểm tra kết quả 76/76 Jest tests, 18/18 DLQ regression tests và 4/4 worklog tests.
- Giữ nguyên minh chứng thực nghiệm AWS của commit 30923d74de82d2fa33f41138553d6c0b14b82a51.
- Phân biệt kết quả kiểm thử AWS thực tế với kết quả kiểm thử mock của phiên bản script cải tiến.
- Kiểm tra và commit các thay đổi vào repository.

## AI-05 — W3-05

- **Công cụ AI:** Antigravity
- **Phiên bản/model:** Gemini Neon High
- **Trạng thái:** APPROVED (ngày duyệt: 20/12/2026)

**Prompt đã dùng:** Hỗ trợ hoàn thiện W3-05, tổng hợp kết quả kiểm thử Partial Batch Failure, retry, DLQ, native redrive, all-batch failure và corrected replay. Cập nhật tài liệu kiến thức, worklog, AI log và kiểm tra tính hợp lệ của minh chứng. Không thay đổi nghiệp vụ, không triển khai lại AWS và không tự động commit hoặc push.

**Nội dung AI tạo ra:**
- Tích hợp `@aws-lambda-powertools/batch@2.37.0` và refactor `src/handlers/consumer.handler.ts`, `src/config/powertools.ts` sử dụng `BatchProcessor(EventType.SQS)` và `processPartialResponse` (`SQSBatchResponse`, `throwOnFullBatchFailure: true`, bổ sung `requestId` và `batchSize` trong log).
- Cập nhật và bổ sung unit tests (`tests/unit/powertools.test.cjs`, `tests/unit/consumer.handler.test.cjs`, `tests/unit/fault-injection.test.cjs`), regression tests mock (`tests/test_partial_batch_tc12.py`), script `scripts/test_partial_batch_tc12.py`, workflow CI (`.github/workflows/ci.yml`) và tài liệu `docs/knowledge/W3-05-Partial-Batch-Failure.md`.
- Tổng hợp kết quả thực nghiệm từ `evidence/week-03/W3-05/`, cập nhật worklog tuần 3 và `docs/worklogs/SUMMARY.md`.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp thực hiện các bước kiểm thử trên AWS Learner Lab, thu thập ảnh và log minh chứng, xác nhận thời gian thực tế 190 phút, kiểm tra kết quả thực nghiệm và rà soát nội dung tài liệu trước khi commit.

**Minh chứng:** [Issue #22](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/22), commit `047ba7f`, `evidence/week-03/W3-05/`.

## AI-06 — W3-05

- **Công cụ AI:** ChatGPT
- **Phiên bản/model:** GPT-6.2 Sol High, GPT-6.2 Sol Medium, GPT-6.2 Sol Instant
- **Trạng thái:** APPROVED (ngày duyệt: 20/12/2026)

**Prompt đã dùng:** Hướng dẫn triển khai và kiểm thử Partial Batch Failure với AWS Lambda Powertools. Phân tích kết quả thực nghiệm, xử lý trường hợp SQS chia batch, kiểm tra retry, DLQ, redrive, all-batch failure và corrected replay. Hướng dẫn thu thập minh chứng, khôi phục cấu hình AWS và kiểm tra trạng thái cuối phiên.

**Nội dung AI tạo ra:**
- Hỗ trợ hướng dẫn thực nghiệm W3-05 trên AWS Learner Lab (deploy Consumer, kiểm thử TC12 attempt01/attempt02, xử lý split batch, kiểm thử all-batch failure, chẩn đoán payload thiếu `schemaVersion`/`submittedAt`, cleanup 3 message test có kiểm soát, corrected replay qua API Gateway và final verification).

**Phần em đã sửa và hoàn thiện:** Em trực tiếp thực thi các câu lệnh, triển khai và kiểm thử trên AWS Learner Lab, cung cấp kết quả thực tế để phân tích, lưu ảnh và log minh chứng, kiểm tra source code, xác nhận kết quả kiểm thử và thực hiện quy trình Git.

**Minh chứng:** [Issue #22](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/22), `evidence/week-03/W3-05/`.

## AI-07 — W3-07

- **Công cụ AI:** Antigravity
- **Phiên bản/model:** Gemini Neon High
- **Trạng thái:** APPROVED (ngày duyệt: 20/12/2026)

**Prompt đã dùng:** Hỗ trợ tích hợp AWS Lambda Powertools Metrics vào Lambda Consumer Improved; xây dựng các chỉ số tùy chỉnh về số lần nhận, xử lý thành công, đơn trùng lặp, lỗi, retry, conflict và thời gian xử lý. Xây dựng script kiểm thử TC14, bổ sung unit test và regression test, tổng hợp tài liệu, worklog và minh chứng thực nghiệm.

**Nội dung AI tạo ra:**

- Mã nguồn tích hợp Powertools Metrics và cấu hình dependency.
- Script kiểm thử `scripts/test_metrics_tc14.py`.
- Unit tests và Python regression tests.
- Tài liệu kỹ thuật W3-07, tổng hợp kết quả kiểm thử và cập nhật worklog.

**Phần em đã sửa và hoàn thiện:** Rà soát mã nguồn và định nghĩa các metric; trực tiếp chạy typecheck, lint, build và kiểm thử local. Thực hiện đóng gói, xác minh Git SHA và ZIP SHA256, triển khai Lambda Consumer trên AWS Learner Lab, kiểm thử TC14, đối chiếu kết quả thực tế và kiểm tra lại nội dung tài liệu do AI hỗ trợ tạo ra trước khi commit.

**Minh chứng:** [Issue #24](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/24), commit `a4cdbc6`, `evidence/week-03/W3-07/`.

## AI-08 — W3-07

- **Công cụ AI:** ChatGPT
- **Phiên bản/model:** GPT-6.2 Sol Instant, GPT-6.2 Sol Medium, GPT-6.2 Sol High
- **Trạng thái:** APPROVED (ngày duyệt: 20/12/2026)

**Prompt đã dùng:** Hỗ trợ xây dựng kế hoạch thực hiện W3-07, xác định ý nghĩa và giá trị kỳ vọng của từng custom metric, thiết kế kịch bản TC14, hướng dẫn đóng gói và triển khai Lambda Consumer trên AWS Learner Lab. Hỗ trợ xử lý lỗi Git SHA, hướng dẫn kiểm tra CloudWatch Metrics, phân tích kết quả thực nghiệm và đối chiếu tiêu chí nghiệm thu.

**Nội dung AI tạo ra:**

- Prompt triển khai W3-07 dành cho Antigravity.
- Kịch bản và tiêu chí kiểm thử TC14.
- Hướng dẫn xác minh Git SHA, ZIP SHA256 và thực hiện các bước kiểm thử trên AWS.
- Hướng dẫn kiểm tra biểu đồ CloudWatch, thu thập minh chứng và khôi phục cấu hình.
- Phân tích kết quả kiểm thử, hạn chế và đề xuất nội dung báo cáo.

**Phần em đã sửa và hoàn thiện:** Trực tiếp thực hiện các lệnh trên PowerShell và AWS CloudShell; xác minh checksum của artifact; triển khai và kiểm thử 10 message gồm 7 đơn hàng riêng biệt và 3 message trùng lặp; đối chiếu Structured Logs, EMF và CloudWatch Metrics. Thực hiện khôi phục cấu hình cuối phiên, thu thập 10 ảnh và 5 file log, kiểm tra kết quả và xác nhận thời gian thực tế 60 phút.

**Minh chứng:** [Issue #24](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/24), commit `a4cdbc6`, `evidence/week-03/W3-07/`.

## AI-09 — W3-08

- **Công cụ AI:** Google Antigravity
- **Phiên bản/model:** Gemini Neon High
- **Trạng thái:** APPROVED (ngày duyệt: 20/12/2026)

**Prompt đã dùng:** Triển khai W3-08 theo Issue #25 về CloudWatch Dashboard và Alarms (`scripts/manage_cloudwatch_monitoring.py`, mock regression tests, tài liệu W3-08, CI); rà soát và gia cố an toàn `GetMetricStatistics`, `PutDashboard` warning, manifest atomic và cleanup; sau đó hoàn thiện báo cáo, kiểm kê evidence, cập nhật worklog 120 phút và bản nháp AI log, không tự ý commit/push hay thao tác AWS.

**Nội dung AI tạo ra:**

- Xây dựng và gia cố `scripts/manage_cloudwatch_monitoring.py` (preflight, deploy dry-run/apply, verify, cleanup, manifest atomic, căn chỉnh/phân đoạn `GetMetricStatistics` theo phút UTC tối đa 1440 datapoints, xử lý `DashboardValidationMessages`, đối chiếu ownership trước khi cleanup).
- Bổ sung mock regression tests (`tests/test_cloudwatch_monitoring.py`) và tích hợp CI (`.github/workflows/ci.yml`).
- Cập nhật tài liệu `docs/knowledge/W3-08-Monitoring.md`, nhật ký `docs/worklogs/week-03-y0unglewis.md`, `docs/worklogs/SUMMARY.md` và kiểm tra minh chứng tại `evidence/week-03/W3-08/`.

**Phần em đã sửa và hoàn thiện:** Trực tiếp thực thi các bước trên AWS Learner Lab (preflight, deploy dry-run/apply, verify, chạy workload persistent fault, quan sát ALARM/OK, native SQS redrive, kiểm tra recovery và tài nguyên cuối phiên), chụp và thay thế lại ảnh 24 & 26, thu thập 28 PNG + 11 TXT, xác nhận giờ công thực tế 120 phút và rà soát kết quả trước khi commit.

**Minh chứng:** [Issue #25](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/25), commit `7e5d551`, `evidence/week-03/W3-08/`.

## AI-10 — W3-08

- **Công cụ AI:** OpenAI ChatGPT
- **Phiên bản/model:** GPT-6.2 Sol High, GPT-6.2 Sol Medium, GPT-6.2 Sol Instant
- **Trạng thái:** APPROVED (ngày duyệt: 20/12/2026)

**Prompt đã dùng:** Hỗ trợ rà soát, hướng dẫn triển khai và kiểm thử CloudWatch Dashboard và Alarms (W3-08) trên AWS Learner Lab bằng lỗi persistent fault thực tế, quan sát chuyển trạng thái ALARM/OK, thực hiện native SQS redrive, kiểm tra khôi phục cuối phiên và soạn yêu cầu hoàn thiện báo cáo/evidence.

**Nội dung AI tạo ra:**

- Hỗ trợ hướng dẫn rà soát, triển khai, kiểm thử Alarm bằng lỗi thực tế và native SQS redrive trên AWS Learner Lab.
- Hỗ trợ kiểm tra kết quả log/ảnh minh chứng và quy trình khôi phục cuối phiên.

**Phần em đã sửa và hoàn thiện:** Trực tiếp chạy lệnh trên AWS CloudShell/PowerShell, xác minh từng trạng thái thực tế trên Console, xử lý lỗi Git SHA ở preflight attempt 01, thu thập minh chứng gốc và kiểm chứng lại kết quả trước khi tổng hợp báo cáo.

**Minh chứng:** [Issue #25](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/25), commit `7e5d551`, `evidence/week-03/W3-08/`.

## AI-11 — W3-09

- **Công cụ AI:** Google Antigravity
- **Phiên bản/model:** Gemini Neon Medium, Gemini Neon High
- **Trạng thái:** APPROVED (ngày duyệt: 21/12/2026)

**Prompt đã dùng:** Triển khai W3-09, bổ sung các script kiểm tra bảo mật, triển khai, kiểm thử và cleanup hệ thống Improved. Hoàn thiện TC05, TC08 và TC15, khắc phục các lỗi phát sinh trong quá trình review và thực nghiệm AWS. Kiểm tra minh chứng, cập nhật tài liệu và worklog.

**Nội dung AI tạo ra:**

- Triển khai chế độ `post_write_crash` (`src/config/fault-injection.ts`, `src/handlers/consumer.handler.ts`) và unit tests (`tests/unit/fault-injection.test.cjs`, `tests/unit/consumer.handler.test.cjs`).
- Xây dựng và hoàn thiện `scripts/improved_aws.py`, `scripts/test_w3_09_integration.py`, bộ mock regression tests (`tests/test_improved_aws.py`, `tests/test_w3_09_integration.py`) và cấu hình CI (`.github/workflows/ci.yml`), bao gồm 3 hotfix thực nghiệm (`5e301acf`, `3e549cab`, `58699ad6`).
- Kiểm tra độc lập gói minh chứng, rà soát quyền riêng tư (tách 46 tệp chứa email phiên Lab về backup riêng tư, giữ 58 tệp công khai sạch PII), cập nhật `docs/knowledge/W3-09-Security-Integration.md`, `evidence/week-03/W3-09/README.md`, `README.md`, `docs/worklogs/week-03-y0unglewis.md` và `docs/worklogs/SUMMARY.md`.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp đóng gói source, upload artifacts lên CloudShell, thực nghiệm các test case trên AWS Learner Lab, cung cấp log và ảnh khi phát sinh lỗi để yêu cầu điều chỉnh. Sau khi kiểm thử, em thực hiện sao lưu minh chứng, cleanup tài nguyên và xác nhận thời gian thực hiện.

**Minh chứng:** [Issue #26](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/26), commits `dd81db9`..`58699ad`, `evidence/week-03/W3-09/README.md`.

## AI-12 — W3-09

- **Công cụ AI:** OpenAI ChatGPT
- **Phiên bản/model:** GPT-6.2 Sol Medium, GPT-6.2 Sol High
- **Trạng thái:** APPROVED (ngày duyệt: 21/12/2026)

**Prompt đã dùng:** Review mã nguồn W3-09, hướng dẫn thực nghiệm trên AWS Learner Lab, phân tích các lỗi phát sinh trong quá trình kiểm thử TC05, TC08 và TC15. Kiểm tra kết quả thực nghiệm, hướng dẫn thu thập minh chứng, sao lưu, cleanup và hoàn thiện tài liệu.

**Nội dung AI tạo ra:** Hỗ trợ review độc lập mã nguồn W3-09, hướng dẫn thực nghiệm trên AWS Learner Lab (preflight, log migration, deploy/redeploy, TC05, TC08, TC15, security audit, sao lưu trước cleanup và full cleanup), phân tích lỗi thực nghiệm và kiểm kê ban đầu bộ minh chứng.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp thực hiện các lệnh trên PowerShell và AWS CloudShell, kiểm tra kết quả từng bước, thu thập log và ảnh thực tế. Em lưu trữ các gói minh chứng, thực hiện cleanup tài nguyên và cung cấp kết quả để đối chiếu trước khi hoàn thiện repository.

**Minh chứng:** [Issue #26](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/26), `evidence/week-03/W3-09/README.md`.

## AI-13 — Báo cáo tuần 3

- **Công cụ AI:** Google Antigravity, OpenAI ChatGPT
- **Phiên bản/model:** Gemini Neon High; GPT-6.2 Sol High
- **Trạng thái:** APPROVED (ngày duyệt: 21/12/2026)

**Prompt đã dùng:** *(bản diễn đạt lại đã chuẩn hóa)* Hỗ trợ tổng hợp và hoàn thiện báo cáo tuần 3 dựa trên kết quả thực nghiệm, mã nguồn, worklog và minh chứng của các nhiệm vụ đã hoàn thành. Rà soát thông tin cá nhân trong minh chứng, sao lưu dữ liệu, kiểm tra tính nhất quán của tài liệu, cập nhật README và kiểm tra các điều kiện phát hành phiên bản v0.2.0-reliable.

**Nội dung AI tạo ra:** Hỗ trợ tổng hợp báo cáo tiến độ tuần 3 (`docs/reports/week-03.md`), cập nhật `README.md`, bổ sung chú thích kết quả thực nghiệm TC09 trong `docs/knowledge/W3-03-Retry-Backoff.md`, rà soát PII trên toàn bộ 100 ảnh PNG tuần 3 bằng OCR và kiểm tra trực tiếp, kiểm tra sai khác thời gian W3-07 giữa `AI-08` và worklog, chạy lại các quality gates cục bộ và soạn dự thảo gói phát hành ứng viên `v0.2.0-reliable`. ChatGPT (GPT-6.2 Sol High) hỗ trợ rà soát chéo PR #65 với worklog, AI log, Issue, tài liệu kỹ thuật và minh chứng thực nghiệm; phát hiện các điểm chưa đồng bộ và đề xuất hiệu chỉnh tài liệu trước release.

**Phần em đã sửa và hoàn thiện:** Em cung cấp kết quả thực nghiệm và minh chứng, rà soát nội dung báo cáo, đối chiếu kết quả kiểm thử, xác nhận thời gian thực hiện các nhiệm vụ và kiểm tra phương án lưu trữ minh chứng. Em chịu trách nhiệm kiểm tra nội dung cuối cùng trước khi commit và phát hành phiên bản.

**Minh chứng:** [Báo cáo tuần 3](../reports/week-03.md), [README.md](../../README.md), [W3-03 — Retry & Backoff](../knowledge/W3-03-Retry-Backoff.md), [PR #65](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/65).
