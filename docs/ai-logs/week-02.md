# Khai báo sử dụng AI — Tuần 2

- Công cụ: ChatGPT
- Model: GPT-6.2
- Các prompt được chuẩn hóa cách diễn đạt, giữ nguyên nội dung yêu cầu thực tế.
- Ngày duyệt: 16/12/2026

## AI-01 — W2-00

**Prompt đã dùng:** Rà soát Rubric và nhận xét của giảng viên, điều chỉnh danh sách nhiệm vụ tuần 2–4, bổ sung các yêu cầu còn thiếu và đồng bộ tài liệu dự án.

**Nội dung AI tạo ra:** Đề xuất điều chỉnh kế hoạch, cập nhật GitHub Issues, bổ sung nhiệm vụ ôn tập và vẽ sơ đồ kiến trúc, chuẩn bị script cập nhật tài liệu repository.

**Phần em đã sửa và hoàn thiện:** Em đọc và đối chiếu yêu cầu của giảng viên, lựa chọn các nhiệm vụ cần thay đổi, xác định phạm vi triển khai tuần 2, rà soát và điều chỉnh nội dung tài liệu cho phù hợp với đồ án.

**Minh chứng:** [Issue #43](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/43)

## AI-02 — W2-12

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn tìm hiểu kiến thức IAM, LabRole, PassRole, TypeScript và AWS SDK v3 phục vụ triển khai ứng dụng xử lý đơn hàng. Tạo các câu hỏi kiểm tra kiến thức sau mỗi bài học.

**Nội dung AI tạo ra:** Giải thích các khái niệm, cung cấp ví dụ mã nguồn TypeScript, cách sử dụng AWS SDK v3, đề xuất cấu trúc ứng dụng và tạo hai bài kiểm tra kiến thức.

**Phần em đã sửa và hoàn thiện:** Em đọc và tìm hiểu các nội dung được hướng dẫn, thực hiện hai bài kiểm tra kiến thức với kết quả IAM 8/8 và TypeScript, AWS SDK 12/12.

## AI-03 — W2-01

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn thực hiện W2-01, chuẩn bị môi trường lập trình và cấu trúc ứng dụng, kiểm tra AWS Learner Lab, LabRole, giới hạn Lambda và quyền truy cập Cost Explorer.

**Nội dung AI tạo ra:** Hướng dẫn kiểm tra và xử lý môi trường Node.js, xây dựng model đơn hàng bằng TypeScript, cung cấp các lệnh AWS CLI kiểm tra thông tin tài khoản, LabRole, Lambda Account Limits và hướng dẫn thu thập minh chứng.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp cấu hình môi trường lập trình, tạo model đơn hàng, thực hiện build và kiểm thử trên máy cá nhân. Em sử dụng AWS Console và CloudShell để kiểm tra môi trường Learner Lab, lưu kết quả CLI, kiểm tra Cost Explorer, chụp ảnh minh chứng và kết thúc phiên Lab.

**Minh chứng:** [Issue #10](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/10), `src/models/order.ts` và `evidence/week-02/W2-01/`.

## AI-04 — W2-12

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Giải thích kiến thức DynamoDB, các thao tác PutItem, GetItem, UpdateItem, Partition Key, Atomic Counter và Conditional Write. Tạo bài kiểm tra kiến thức trước khi thực hành.

**Nội dung AI tạo ra:** Giải thích các khái niệm DynamoDB, so sánh với cơ sở dữ liệu quan hệ, minh họa cơ chế Atomic Counter và tạo bài kiểm tra gồm 12 câu hỏi.

**Phần em đã sửa và hoàn thiện:** Em tìm hiểu kiến thức, thực hiện bài kiểm tra với kết quả 8/12, xem lại các câu trả lời sai và vận dụng kiến thức vào quá trình triển khai DynamoDB.

## AI-05 — W2-02

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn triển khai bảng DynamoDB Orders, xây dựng logic nghiệp vụ và Repository bằng TypeScript, kiểm thử Atomic Counter, payload conflict và kết nối AWS thực tế.

**Nội dung AI tạo ra:** Đề xuất cấu trúc mã nguồn, cung cấp mã nguồn tham khảo cho Order Service, Order Repository, unit test và integration test; hướng dẫn xử lý lỗi ESLint và Jest, cấu hình DynamoDB, thực hiện các lệnh AWS CLI và dọn dữ liệu thử nghiệm.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp bổ sung mã nguồn, cài đặt thư viện, sửa lỗi kiểm thử và chạy 14 unit test thành công. Em tạo bảng DynamoDB trên Learner Lab, kiểm tra mã hóa, cấu hình tags, thực hiện các thao tác đọc ghi bằng AWS CLI và kiểm thử Repository thông qua AWS SDK. Kết quả xác nhận bộ đếm tăng đúng khi ghi đồng thời, dữ liệu không bị ghi đè khi xảy ra payload conflict. Em lưu ảnh, logs và xóa các Item thử nghiệm sau khi kiểm tra.

**Minh chứng:** [Issue #11](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/11), `src/services/`, `src/repositories/`, `tests/integration/orders.aws.cjs` và `evidence/week-02/W2-02/`.

## AI-06 — W2-12

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Giải thích kiến thức Amazon SQS, Standard Queue, FIFO Queue, Visibility Timeout, Batch Size và Dead Letter Queue. Tạo bài kiểm tra kiến thức trước khi thực hành.

**Nội dung AI tạo ra:** Giải thích cơ chế xử lý message bất đồng bộ, vòng đời message, cơ chế retry và DLQ; tạo bài kiểm tra gồm 8 câu hỏi.

**Phần em đã sửa và hoàn thiện:** Em tìm hiểu kiến thức, thực hiện bài kiểm tra với kết quả 6/8, xem lại sự khác biệt giữa Lambda Timeout, Visibility Timeout, Batch Size và maxReceiveCount.

## AI-07 — W2-03

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn triển khai SQS Standard và Dead Letter Queue trên Learner Lab theo kiến trúc đồ án; kiểm tra cấu hình, mã hóa, tags và thực hiện gửi, nhận, xóa message bằng AWS CLI.

**Nội dung AI tạo ra:** Đề xuất cấu hình Source Queue và DLQ, hướng dẫn thiết lập Redrive Policy và Redrive Allow Policy, cung cấp các lệnh AWS CLI kiểm tra cấu hình và kiểm thử message.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp tạo hai queue trên AWS Console, cấu hình mã hóa SSE-SQS, retention, Visibility Timeout, tags và liên kết DLQ. Em thực hiện kiểm thử bằng CloudShell, đối chiếu nội dung message gửi và nhận, xóa message thử nghiệm, lưu ảnh và logs minh chứng.

**Minh chứng:** [Issue #12](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/12) và `evidence/week-02/W2-03/`.

## AI-08 — W2-04

**Ngày:** 2026-12-15

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Giải thích kiến thức Lambda Handler, runtime validation và HTTP Status Code. Hướng dẫn xây dựng Lambda API tiếp nhận đơn hàng, gửi message vào SQS, truy vấn DynamoDB, kiểm thử local, đóng gói và triển khai trên AWS Learner Lab.

**Nội dung AI tạo ra:** Hướng dẫn xây dựng Order Validator, SQS Service, Lambda API Handler và các unit test; cung cấp lệnh đóng gói deployment ZIP, cấu hình Lambda và kiểm thử invocation bằng AWS CLI.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp tạo các file mã nguồn, cài đặt AWS SDK, đọc hiểu các chức năng và sửa lỗi ESLint liên quan đến Buffer và console. Em thực hiện kiểm thử local với 37 unit test thành công. Em đóng gói mã nguồn, triển khai Lambda Node.js 22.x bằng LabRole, cấu hình environment variables, memory, timeout, reserved concurrency và tags. Em điều chỉnh Test Event, kiểm thử các chức năng tiếp nhận và truy vấn đơn hàng, xác minh message trong SQS, kiểm tra CloudWatch Logs và cleanup dữ liệu thử nghiệm. Trong quá trình triển khai, tài khoản Learner Lab bị giới hạn quyền iam:GetPolicy nhưng các thao tác nghiệp vụ của Lambda vẫn hoạt động thành công.

**Minh chứng:** [Issue #13](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/13), `src/handlers/`, `src/validators/`, `src/services/sqs.service.ts`, `tests/unit/` và `evidence/week-02/W2-04/`.

## AI-09 — W2-05

**Ngày:** 2026-12-15

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn xây dựng Lambda Consumer phiên bản Baseline, tái sử dụng Order Repository và Order Validator, viết unit test, triển khai Lambda, cấu hình SQS Event Source Mapping và kiểm thử luồng xử lý đơn hàng trên AWS.

**Nội dung AI tạo ra:** Cung cấp mã nguồn Order Event Validator, Consumer Handler, unit test, hướng dẫn đóng gói và triển khai Lambda, cấu hình SQS Trigger và script AWS CLI kiểm thử tích hợp.

**Phần em đã sửa và hoàn thiện:** Em xây dựng Consumer Handler, bổ sung kiểm tra schema của Order Event và thực hiện kiểm thử local với 48 unit test thành công. Em triển khai Lambda Consumer bằng LabRole, cấu hình timeout, memory, reserved concurrency và SQS Event Source Mapping. Trong quá trình kiểm thử, script CLI ban đầu gặp lỗi do DynamoDB trả về output rỗng khi Item chưa tồn tại. Em xác định nguyên nhân cùng AI, điều chỉnh lệnh GetItem để trả về ConsumedCapacity và chạy lại thành công. Em kiểm tra dữ liệu được Consumer ghi vào DynamoDB, xác minh processingCount, truy vấn đơn hàng, kiểm tra CloudWatch Logs và cleanup dữ liệu thử nghiệm.

**Minh chứng:** [Issue #14](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/14), `src/handlers/consumer.handler.ts`, `src/validators/order.validator.ts`, `tests/unit/` và `evidence/week-02/W2-05/`.

## AI-10 — W2-06

**Ngày:** 2026-12-15

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn kiểm tra tài nguyên sau khi khởi động lại Learner Lab, triển khai API Gateway HTTP API, cấu hình IAM Authorization, kiểm thử endpoint và chuẩn bị script tự động đóng gói, triển khai và cleanup Baseline.

**Nội dung AI tạo ra:** Cung cấp lệnh AWS CLI tạo HTTP API, Lambda Integration, Routes, Stage và Invoke Permission; script Python ký request bằng SigV4; script đóng gói Lambda, triển khai, kiểm tra cấu hình và cleanup tài nguyên; hướng dẫn cập nhật README.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp kiểm tra tài nguyên và chi phí sau khi khởi động lại Learner Lab, triển khai HTTP API và cấu hình ba route sử dụng AWS_IAM. Em thực hiện sáu trường hợp kiểm thử HTTP thành công, xác minh request không có xác thực bị từ chối và request có chữ ký hợp lệ được xử lý đúng. Em bổ sung script automation vào dự án và kiểm chứng cấu hình Baseline trên AWS. Quy trình tái triển khai và cleanup tự động toàn bộ chưa được thực hiện.

**Minh chứng:** [Issue #15](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/15), `scripts/package_baseline.py`, `scripts/baseline_aws.py`, `README.md` và `evidence/week-02/W2-06/`.

## AI-11 — W2-07

- **Công cụ AI:** ChatGPT.

- **Phiên bản/model:** GPT-6.2.

- **Prompt đã dùng:** Hướng dẫn thực hiện kiểm thử end-to-end phiên bản Baseline trên AWS Learner Lab, bao gồm kiểm thử đơn hàng hợp lệ, dữ liệu đầu vào không hợp lệ, truy vấn đơn hàng và xử lý trùng. Hướng dẫn lưu ảnh và logs làm minh chứng.

- **Nội dung AI tạo ra:** Script Python kiểm thử HTTP API sử dụng AWS IAM SigV4 Authentication, các câu lệnh AWS CLI để kiểm tra tài nguyên, kích hoạt SQS Event Source Mapping, truy vấn DynamoDB, thu thập CloudWatch Logs và xác minh trạng thái Orders Queue, DLQ. Hướng dẫn khắc phục lỗi biến môi trường GIT_SHA.

- **Phần bạn đã sửa/hoàn thiện:** Trực tiếp thực hiện các bước kiểm thử trên AWS Learner Lab, thiết lập biến môi trường, khắc phục lỗi GIT_SHA theo hướng dẫn, kiểm tra kết quả trên DynamoDB và CloudWatch, đối chiếu số lần xử lý đơn hàng và thu thập ảnh, logs thực tế.

- **Minh chứng:** `scripts/test_baseline_e2e.py`, `evidence/week-02/W2-07/`.

## AI-12 — W2-08

**Ngày:** 2026-12-16

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn cố định phiên bản Baseline sau khi kiểm thử thành công trên AWS Learner Lab, xác minh lại cấu hình tài nguyên và dữ liệu đối chứng, chuẩn bị Git tag và phương án cô lập dữ liệu trước khi tích hợp Powertools.

**Nội dung AI tạo ra:** Hướng dẫn sử dụng script xác minh cấu hình Baseline, cung cấp các lệnh AWS CLI kiểm tra Event Source Mapping, Lambda CodeSHA256, dữ liệu DynamoDB và trạng thái SQS/DLQ. Hỗ trợ xây dựng tài liệu BASELINE.md và đề xuất sử dụng Run ID riêng cho từng lượt kiểm thử.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp kiểm tra mã nguồn và thực hiện kiểm thử local, khởi động lại Learner Lab, xử lý lỗi xác minh Event Source Mapping, kiểm tra cấu hình tài nguyên và dữ liệu đối chứng. Em thu thập ảnh và logs thực tế, đối chiếu kết quả kiểm thử với phiên bản Baseline trước đó.

**Minh chứng:** [Issue #17](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/17), `evidence/week-02/W2-08/`.

## AI-13 — W2-09

**Ngày:** 2026-12-16

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn cài đặt và tích hợp thư viện AWS Lambda Powertools Idempotency và Logger vào dự án sau khi cố định phiên bản Baseline. Chuẩn bị cấu hình, biến môi trường và unit test phục vụ các nhiệm vụ tiếp theo.

**Nội dung AI tạo ra:** Cung cấp lệnh cài đặt thư viện Powertools, mã nguồn cấu hình Idempotency và Logger, hướng dẫn thiết lập biến môi trường và xây dựng 5 unit test kiểm tra khả năng khởi tạo cấu hình, import thư viện và DynamoDB Persistence Layer.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp cài đặt các thư viện, bổ sung file cấu hình Powertools, cập nhật biến môi trường mẫu và xây dựng unit test. Em thực hiện TypeScript Typecheck, ESLint, Build và kiểm thử toàn bộ dự án với kết quả 53/53 unit test và 8/8 test suite thành công. Chưa triển khai phiên bản Powertools lên AWS trong nhiệm vụ này.

**Minh chứng:** [Issue #18](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/18), `package.json`, `package-lock.json`, `src/config/powertools.ts`, `tests/unit/powertools.test.cjs` và `.env.example`.

## AI-14 — W2-10

**Ngày:** 2026-12-16

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn triển khai AWS Lambda Powertools Idempotency vào hệ thống xử lý đơn hàng, sử dụng DynamoDB Persistence Layer, kiểm tra payload và Conditional Write để bảo vệ dữ liệu nghiệp vụ. Hướng dẫn triển khai và kiểm thử thực tế trên AWS Learner Lab, ưu tiên tái sử dụng mã nguồn và công cụ hiện có, hạn chế bổ sung script Python mới.

**Nội dung AI tạo ra:** Mã nguồn tích hợp makeIdempotent vào Lambda Consumer, phương thức saveOnce sử dụng Conditional Write, 5 unit test bổ sung và hướng dẫn tái sử dụng script đóng gói Lambda. Cung cấp các câu lệnh AWS CLI để tạo bảng Idempotency, cấu hình TTL, triển khai Lambda, kiểm thử TC04, TC06, TC07 và thu thập minh chứng. Hỗ trợ khắc phục lỗi ESLint, lỗi kiểm tra dữ liệu rỗng và truy vấn bản ghi Idempotency.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp tích hợp mã nguồn, khắc phục lỗi ESLint, thực hiện kiểm thử local và đóng gói Lambda. Em tạo bảng DynamoDB Idempotency, xác minh encryption, TTL và tags, triển khai Lambda Consumer trên AWS Learner Lab. Em thực hiện kiểm thử đơn hàng gửi trùng, đơn hàng khác ID và payload conflict, đối chiếu dữ liệu DynamoDB với CloudWatch Logs. Kết quả xác nhận đơn hàng gửi trùng ba lần chỉ thực hiện nghiệp vụ một lần. Em thu thập ảnh, logs thực tế và kích hoạt lại Event Source Mapping sau khi kiểm thử thành công.

**Minh chứng:** [Issue #19](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/19), `src/repositories/order.repository.ts`, `src/handlers/consumer.handler.ts`, `tests/unit/order.repository.test.cjs`, `scripts/package_baseline.py` và `evidence/week-02/W2-10/`.

## AI-15 — W2-11

**Ngày:** 2026-12-16

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Hướng dẫn tích hợp AWS Lambda Powertools Logger vào Lambda Consumer đã sử dụng Idempotency, bổ sung structured logging và xử lý lỗi an toàn. Triển khai và kiểm thử toàn bộ luồng xử lý đơn hàng trên AWS Learner Lab, tái sử dụng mã nguồn và công cụ hiện có.

**Nội dung AI tạo ra:** Mã nguồn tích hợp Logger, cấu hình correlation theo orderId, messageId, runId, attempt và outcome. Hỗ trợ xử lý lỗi Idempotency nhằm tránh ghi dữ liệu existingRecord, cập nhật unit test và script kiểm thử E2E. Cung cấp các lệnh triển khai, xác minh artifact, thu thập CloudWatch Logs, kiểm tra chi phí và dừng hoạt động cuối phiên.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp tích hợp mã nguồn, khắc phục lỗi ESLint, đóng gói và triển khai Lambda Consumer trên AWS Learner Lab. Em kiểm thử toàn bộ luồng API Gateway, SQS, Lambda và DynamoDB, xác minh TC01, TC02, TC03, TC04 và TC13. Em đối chiếu structured logs với dữ liệu DynamoDB, xác nhận ba message SQS khác nhau của cùng một đơn hàng chỉ thực hiện nghiệp vụ một lần. Em thu thập minh chứng, kiểm tra chi phí, xử lý lỗi cleanup preflight và vô hiệu hóa Event Source Mapping cuối phiên.

**Minh chứng:** [Issue #23](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/23), `src/handlers/consumer.handler.ts`, `tests/unit/consumer.handler.test.cjs`, `scripts/test_baseline_e2e.py` và `evidence/week-02/W2-11/`.

## AI-16 — Chuẩn bị báo cáo tuần 2

**Ngày:** 2026-12-16

**Công cụ:** ChatGPT — GPT-6.2

**Prompt đã dùng:** Tổng hợp tiến độ tuần 2, đối chiếu Worklog, GitHub Issues, Pull Requests và minh chứng triển khai AWS. Chuẩn bị báo cáo theo quy định của giảng viên và cập nhật README.

**Nội dung AI tạo ra:** Bản dự thảo báo cáo Markdown tuần 2, bảng tổng hợp công việc, kết quả kiểm thử Baseline và Improved, thống kê giờ công, kế hoạch tuần 3 và README cập nhật.

**Phần em đã sửa và hoàn thiện:** Em cung cấp minh chứng thực tế, xác nhận thời gian làm việc của các nhiệm vụ, thực hiện kiểm thử và hợp nhất các PR. Em rà soát nội dung báo cáo trước khi nộp.