# Báo cáo tiến độ tuần 2/4

**Đề tài:** Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools (Serverless)  
**Sinh viên:** Nguyễn Thị Như Ý — 24110070  
**Giảng viên hướng dẫn:** Huỳnh Xuân Phụng  
**Thời gian:** 12/12/2026–18/12/2026 (UTC+7); số liệu cập nhật đến ngày 16/12/2026.  
**Repository:** https://github.com/y0unglewis/aws-lambda-powertools-order-processing

## 1. Công việc đã thực hiện

Trong tuần 2, em triển khai hệ thống xử lý đơn hàng giả lập trên AWS Learner Lab theo thiết kế của tuần 1. Em hoàn thành phiên bản Baseline trước, kiểm thử toàn bộ luồng xử lý, sau đó tích hợp Powertools Idempotency và Logger vào Lambda Consumer để kiểm tra khả năng chống xử lý trùng. Các nhiệm vụ W2-00 đến W2-12 đã được đóng trên GitHub.

| Nhiệm vụ | Công việc và kết quả | Minh chứng |
|---|---|---|
| W2-00 | Rà soát Rubric, điều chỉnh kế hoạch tuần 2–4 và đồng bộ tài liệu. | [Issue #43](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/43), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/TASK_BREAKDOWN.md) |
| W2-01 | Chuẩn bị môi trường TypeScript, kiểm tra LabRole, giới hạn Lambda và ngân sách Learner Lab. | [Issue #10](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/10), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/W2-01/) |
| W2-02 | Xây dựng Order Service, Repository; triển khai DynamoDB Orders; kiểm thử Atomic Counter và payload conflict. | [Issue #11](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/11), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/W2-02/) |
| W2-03 | Tạo SQS Standard và DLQ, cấu hình redrive, mã hóa và tags; kiểm thử gửi, nhận, xóa message. | [Issue #12](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/12), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/W2-03/) |
| W2-04 | Xây dựng Lambda API, kiểm tra input, gửi SQS và truy vấn Orders; triển khai và kiểm thử trên AWS. | [Issue #13](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/13), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/W2-04/) |
| W2-05 | Xây dựng Lambda Consumer Baseline, tích hợp SQS Event Source Mapping và xác minh dữ liệu, logs. | [Issue #14](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/14), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/W2-05/) |
| W2-06 | Triển khai HTTP API với ba route AWS_IAM; bổ sung công cụ đóng gói, triển khai, verify và cleanup dry-run. | [Issue #15](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/15), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/W2-06/) |
| W2-07 | Kiểm thử E2E Baseline: TC01–03 PASS; gửi trùng ba lần, processingCount = 3. | [Issue #16](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/16), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/W2-07/), [PR #52](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/52) |
| W2-08 | Xác minh lại cấu hình và dữ liệu đối chứng; cố định Git tag v0.1.0-baseline, sử dụng Run ID riêng. | [Issue #17](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/17), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-08/BASELINE.md) |
| W2-09 | Cài đặt Powertools Idempotency và Logger, cấu hình key/payload/TTL, bổ sung unit test. | [Issue #18](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/18), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/src/config/powertools.ts), [PR #54](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/54) |
| W2-10 | Tích hợp makeIdempotent và Conditional Write; tạo bảng Idempotency, triển khai Consumer; TC04, TC06, TC07 PASS. | [Issue #19](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/19), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/W2-10/), [PR #55](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/55) |
| W2-11 | Tích hợp Logger, xử lý lỗi an toàn, kiểm thử E2E và TC13; kiểm tra chi phí và dừng polling cuối phiên. | [Issue #23](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/23), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/W2-11/), [PR #56](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/56) |
| W2-12 | Ôn IAM, LabRole, PassRole, TypeScript, AWS SDK v3, DynamoDB, SQS; thực hiện các bài kiểm tra kiến thức. | [Issue #42](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/42), [minh chứng](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/worklogs/week-02-y0unglewis.md) |

## 2. Triển khai hệ thống và kết quả kiểm thử

### 2.1. Kiến trúc và cấu hình

API Gateway tiếp nhận request qua AWS_IAM. Lambda API kiểm tra dữ liệu và gửi đơn hàng vào SQS Standard, trả HTTP 202 khi gửi thành công. Lambda Consumer nhận message từ SQS và ghi kết quả vào DynamoDB Orders; API GET dùng để truy vấn đơn hàng. CloudWatch lưu log thực thi. DLQ được cấu hình cho message thất bại theo cơ chế redrive của SQS.

| Thành phần | Cấu hình đã sử dụng |
|---|---|
| Region | us-east-1 |
| Lambda | Node.js 22.x, 256 MB, timeout 10 giây, LabRole |
| SQS | Standard, visibility timeout 60 giây, maxReceiveCount 5, SSE-SQS |
| Event Source Mapping | Batch size 5, batching window 0 giây, maximum concurrency 5 |
| DynamoDB Orders | Partition key orderId, PAY_PER_REQUEST |
| DynamoDB Idempotency | Partition key id (String), PAY_PER_REQUEST, TTL attribute expiration, thời hạn Idempotency 86.400 giây |
| API Gateway | HTTP API, AWS_IAM; POST /orders, GET /orders/{orderId}, GET /health |
| Powertools | Idempotency và Logger v2.37.0 |

Ở Baseline, mỗi lần xử lý lại cùng đơn hàng có thể làm tăng processingCount. Ở Improved, makeIdempotent được áp dụng cho từng đơn hàng, sử dụng orderId làm đầu vào tạo khóa, kiểm tra productId, quantity và unitPrice. Conditional Write bảo vệ bảng Orders, không ghi đè đơn đã xử lý. Logger ghi JSON với orderId, messageId, runId, attempt (nếu xác định được) và outcome. Không sử dụng Tracer/X-Ray trong phạm vi đề tài.

### 2.2. Kiểm thử thực tế

- Baseline: Git tag [v0.1.0-baseline](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/v0.1.0-baseline), Run ID `W207-20261215142313`, mã nguồn kiểm thử `4e1b82fa7d135c10230b5f8ac6037bf19ec990d0`.
- Improved (Idempotency và Logger): Run ID `W211-20261216061931`, Git SHA [`f8765e7`](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/commit/f8765e70ad86da75d1b9e4d856e8d998353c4525). Artifact SHA256 được đối chiếu với CodeSHA256 của Lambda.

| Kịch bản | Kết quả | Minh chứng |
|---|---|---|
| Health Check | HTTP 200 | [E2E Improved](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt) |
| TC01 — Đơn hợp lệ | HTTP 202, đơn được xử lý, processingCount = 1 | [E2E Improved](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt) |
| TC02 — Input không hợp lệ | HTTP 400, không có Item | [E2E Improved](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt) |
| TC03 — Truy vấn đơn | HTTP 200 khi tồn tại, 404 khi không tồn tại | [E2E Improved](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt) |
| TC04 — Đơn trùng | Baseline: processingCount = 3; Improved: processingCount = 1 | [Baseline](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-07/W2-07-baseline-e2e_logs.txt), [Improved](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt) |
| TC06, TC07 | Đơn khác ID xử lý độc lập; cùng ID nhưng payload khác bị từ chối | [Kiểm thử Lambda trực tiếp](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-10/W2-10-idempotency-test_logs.txt) |
| TC13 — Structured Logging | PASS; lỗi payload conflict được làm sạch, không ghi existingRecord trong lần kiểm thử | [CloudWatch](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-cloudwatch-structured_logs.txt), [E2E](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt) |

### 2.3. So sánh trước và sau

Dữ liệu nghiệp vụ sử dụng productId PROD-001, quantity 2, unitPrice 150.000 đồng, tổng tiền 300.000 đồng. Cùng một orderId được gửi ba lần trong mỗi lượt kiểm thử; các lượt dùng Run ID riêng.

| Chỉ số | Baseline | Improved |
|---|---:|---:|
| Số request gửi đơn trùng | 3 | 3 |
| Số message SQS khác nhau được xử lý | 3 | 3 |
| ProcessingCount của đơn trùng | 3 | 1 |
| Tổng tiền đơn hàng | 300.000 | 300.000 |
| Số message còn lại trong Orders Queue / DLQ tại thời điểm kiểm tra | 0 / 0 | 0 / 0 |

Kết quả cho thấy số lần ghi nghiệp vụ giảm từ 3 xuống 1 (66,7%) trong kịch bản gửi trùng này. CloudWatch của Improved ghi nhận ba messageId khác nhau với outcome SUCCESS, nhưng chỉ một log EXECUTED cho đơn trùng. Chưa thể kết luận exactly-once cho toàn hệ thống, mức giảm chi phí hoặc hiệu năng tổng thể. Các kiểm thử đồng thời, crash sau write, retry nâng cao và partial batch được thực hiện ở tuần sau.

Kiểm thử local/CI cuối tuần: TypeScript typecheck, ESLint và build PASS; 61/61 unit test, 8/8 test suite, 4/4 Worklog test PASS. [GitHub Actions](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/49737882102).

## 3. Phân công và giờ công

Toàn bộ nhiệm vụ tuần 2 do em trực tiếp phụ trách với sự hỗ trợ của AI. Thời gian được tổng hợp từ Worklog thực tế, không bao gồm thời gian AI tự thực thi và không tính trùng giữa các nhiệm vụ.

| Nhiệm vụ | Phút thực tế |
|---|---:|
| W2-00 | 90 |
| W2-01 | 70 |
| W2-02 | 120 |
| W2-03 | 20 |
| W2-04 | 45 |
| W2-05 | 45 |
| W2-06 | 70 |
| W2-07 | 40 |
| W2-08 | 40 |
| W2-09 | 45 |
| W2-10 | 60 |
| W2-11 | 60 |
| W2-12 | 100 |
| **Tổng tuần 2** | **805 (13 giờ 25 phút)** |

[Worklog tuần 2](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/worklogs/week-02-y0unglewis.md) · [Tổng hợp giờ công](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/worklogs/SUMMARY.md).

## 4. Khó khăn, cách xử lý và công việc chưa hoàn thành

- Trong quá trình triển khai Lambda, quyền iam:GetPolicy bị hạn chế; em sử dụng LabRole được cấp và kiểm chứng hoạt động bằng các thao tác triển khai, kiểm thử thực tế, không thay đổi IAM Role.
- Một số lệnh GetItem trả output rỗng khi đơn chưa tồn tại, gây lỗi khi kiểm tra JSON. Đã bổ sung tham số ReturnConsumedCapacity và chạy lại kiểm thử. Lỗi ESLint và lỗi biến môi trường cũng được xử lý trước khi nghiệm thu.
- Lần xác minh Baseline đầu tiên sau khi khởi động lại Lab báo lỗi Event Source Mapping; lần sau PASS. Chưa có log chi tiết để xác định chính xác thuộc tính sai ở lần đầu.
- Khi kiểm thử W2-10, Lambda runtime ghi existingRecord trong lỗi Idempotency. Đã điều chỉnh Consumer ở W2-11 để chỉ ghi thông tin lỗi cần thiết và ném lỗi đã làm sạch. TC13 xác nhận kết quả trong trường hợp kiểm thử.
- CloudWatch Console có lúc không tải được. Em dùng AWS CLI để lấy và xác minh structured logs thay thế.
- Cleanup dry-run lần đầu bị chặn vì hai log group cũ chưa có tags. Đã kiểm tra tên và phạm vi tài nguyên, chạy lại với tùy chọn include-legacy-logs; kết quả PASS. Chưa xóa tài nguyên.

### Chi phí và trạng thái cuối phiên

Cost Explorer ngày 16/12/2026 hiển thị tổng chi phí gần $0.00; ngân sách Learner Lab hiển thị $0/$50 tại thời điểm kiểm tra. Số liệu có thể cập nhật chậm, chưa phải chi phí cuối cùng của dự án. Sau khi lưu minh chứng, em đã vô hiệu hóa Event Source Mapping, xác nhận số message hiển thị trong Orders Queue và DLQ đều bằng 0. Giữ lại tài nguyên để tiếp tục tuần 3; chưa full cleanup. API và tài nguyên còn tồn tại có thể phát sinh chi phí. Cần kiểm tra lại ngân sách, tags, cấu hình và bật Mapping có kiểm soát khi bắt đầu tuần 3.

[Cost Explorer](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/11-cost-explorer.png) · [Cleanup dry-run lỗi](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-cleanup-preflight-attempt01_logs.txt) · [Cleanup dry-run PASS](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-cleanup-preflight_logs.txt) · [Trạng thái cuối phiên](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-end-session_logs.txt).

## 5. Kế hoạch tuần 3

| Nhiệm vụ | Nội dung dự kiến |
|---|---|
| [W3-03](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/20) | Thử lỗi tạm thời và kéo dài, retry/backoff có giới hạn, TC09. |
| [W3-04](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/21) | Kiểm thử DLQ và phục hồi message có kiểm soát, TC10–11. |
| [W3-05](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/22) | Tích hợp Powertools Batch, ReportBatchItemFailures và TC12. |
| [W3-07](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/24) | Tích hợp Powertools Metrics, kiểm tra TC14. |
| [W3-08](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/25) | CloudWatch Dashboard và cảnh báo lỗi/DLQ nếu quyền Lab cho phép. |
| [W3-09](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/26) | Kiểm thử concurrent duplicate, crash sau write, security, tái triển khai và cleanup; cố định v0.2.0-reliable sau nghiệm thu. |

Thời gian dự kiến: 8 giờ. Hạn báo cáo tuần 3: 25/12/2026.

## 6. Sử dụng AI

Công cụ: ChatGPT — GPT-6.2. AI hỗ trợ xây dựng tài liệu, giải thích kiến thức, cung cấp mã nguồn và unit test, các lệnh AWS CLI, script kiểm thử/đóng gói, phân tích lỗi, review PR và chuẩn bị báo cáo tuần.

Nhật ký AI tuần 2 có 16 mục (AI-01 đến AI-16), đã được em rà soát và duyệt ngày 16/12/2026. Các prompt được chuẩn hóa cách diễn đạt, giữ nguyên nội dung yêu cầu thực tế. Chi tiết prompt, đầu ra AI và phần em đã sửa, hoàn thiện được ghi tại [AI Log tuần 2](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/ai-logs/week-02.md).

## 7. Minh chứng chính

- [Toàn bộ evidence tuần 2](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/develop/evidence/week-02/).
- [Thiết kế hệ thống](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/architecture/ARCHITECTURE.md) · [Fixtures](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/docs/architecture/fixtures-week-01.json).
- [Baseline snapshot](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-08/W2-08-baseline-snapshot_logs.txt) · [Baseline tag](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/v0.1.0-baseline).
- [Idempotency deployment](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-10/W2-10-deploy-consumer_logs.txt) · [Idempotency records](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-10/W2-10-idempotency-records_logs.txt).
- [Logger deployment](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-deploy-logger_logs.txt) · [Improved E2E](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt) · [CloudWatch](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/develop/evidence/week-02/W2-11/W2-11-cloudwatch-verification_logs.txt).
- [PR #52](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/52) · [PR #54](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/54) · [PR #55](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/55) · [PR #56](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/56) · [CI](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/49737882102).
