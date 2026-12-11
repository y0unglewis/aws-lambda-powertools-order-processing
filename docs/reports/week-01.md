# Báo cáo tiến độ tuần 1/4

**Đề tài:** Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools (Serverless)
**Sinh viên:** Nguyễn Thị Như Ý — 24110070
**Thời gian:** 04/12/2026–11/12/2026 (UTC+7)
**Repository:** https://github.com/y0unglewis/aws-lambda-powertools-order-processing

## 1. Công việc đã thực hiện

Trong tuần 1, em tập trung tìm hiểu các dịch vụ AWS liên quan đến đề tài, thiết lập môi trường lập trình và quản lý nhiệm vụ trên GitHub. Em cũng đã review thiết kế hệ thống xử lý đơn hàng giả lập với sự hỗ trợ của AI. Việc triển khai ứng dụng và kiểm thử thực tế trên AWS sẽ được thực hiện từ tuần 2.

| Nhiệm vụ | Công việc và kết quả | Minh chứng |
|---|---|---|
| W1-01 | Thiết lập repository, quy định làm việc, 32 Issues, Milestones và Worklog. | [Issue #2](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/2), [PR #34](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/34), [PR #39](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/39) |
| W1-02 | Học Serverless, Lambda, API Gateway, trigger và HTTP 202; làm bài kiểm tra. | [Issue #3](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/3), [ghi chú](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/knowledge/W1-02-Lambda-API-Gateway.md) |
| W1-03 | Học SQS, Visibility Timeout, Retry, DLQ và Partial Batch Failure; làm bài kiểm tra. | [Issue #4](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/4), [ghi chú](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/knowledge/W1-03-SQS.md) |
| W1-04 | Học DynamoDB, khóa, Query/Scan, Conditional Write và CloudWatch; làm bài kiểm tra. | [Issue #5](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/5), [ghi chú](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/knowledge/W1-04-DynamoDB-CloudWatch.md) |
| W1-05 | Học Powertools, phân loại lỗi, Idempotency, Batch Processing, Logger và Metrics. | [Issue #6](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/6), [ghi chú](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/knowledge/W1-05-Powertools.md) |
| W1-06 | Thiết lập Node.js, TypeScript và công cụ kiểm thử; xử lý lỗi không tương thích Node.js và lỗi mạng NVM. Jest 4/4, Python 4/4, kiểm tra SUMMARY thành công. | [Issue #7](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/7), [PR #36](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/36), [GitHub Actions](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/48212529119) |
| W1-07 | Review kiến trúc do AI hỗ trợ, API contract, SQS event, thiết kế DynamoDB và dữ liệu kiểm thử. | [Issue #8](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/8), [thiết kế](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/architecture/ARCHITECTURE.md), [fixture](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/architecture/fixtures-week-01.json) |
| W1-08 | Kiểm tra Learner Lab, Region us-east-1, ngân sách $50, CloudShell và LabRole; thực hiện các lệnh đọc, kết thúc Lab thành công. | [Issue #9](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/9), [Start Lab](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/02-lab-active.webp), [log dịch vụ](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/04-service-access-check_logs.txt), [End Lab](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/06-end-lab.webp) |

## 2. Thiết kế hệ thống

API Gateway tiếp nhận request, Lambda Producer kiểm tra dữ liệu rồi gửi đơn hàng vào SQS Standard. API trả HTTP 202 khi đã tiếp nhận thành công. Lambda Consumer xử lý message và lưu kết quả vào DynamoDB. DLQ giữ các message thất bại theo redrive policy; CloudWatch cung cấp logs và metrics.

Ba API gồm `POST /orders`, `GET /orders/{orderId}` và `GET /health`. Bảng Orders có Partition Key `orderId`; phiên bản Improved bổ sung bảng Idempotency. Baseline vẫn có cơ chế retry và DLQ. Improved bổ sung Powertools Idempotency, Conditional Write, Partial Batch Response, Logger và Metrics. Hai phiên bản sẽ được so sánh bằng cùng điều kiện kiểm thử. Cấu hình dự kiến: Node.js 22, Consumer Timeout 10 giây, Visibility Timeout 60 giây, Batch Size 5, maxReceiveCount 5. Các thông số chưa được kiểm chứng trên AWS.

Sử dụng curl/Postman để demo chức năng chính; giao diện demo là tùy chọn. Không thực hiện thanh toán thật hoặc sử dụng X-Ray.

## 3. Phân công và giờ công

Người phụ trách các nhiệm vụ tuần 1: Nguyễn Thị Như Ý (y0unglewis). Các thời lượng dưới đây là thời gian thực tế đã xác nhận, không cộng thời gian AI tự chạy hoặc thời gian bị tính trùng.

| Nhiệm vụ | Phút |
|---|---:|
| W1-01 — Quản lý repository | 120 |
| W1-02 — Lambda và API Gateway | 45 |
| W1-03 — SQS | 45 |
| W1-04 — DynamoDB và CloudWatch | 55 |
| W1-05 — Powertools | 60 |
| W1-06 — Môi trường lập trình | 50 |
| W1-07 — Review kiến trúc | 40 |
| W1-08 — Learner Lab | 45 |
| Chuẩn bị báo cáo, đọc và rà soát tài liệu | 90 |
| **Tổng** | **550 (9 giờ 10 phút)** |

[Worklog tuần 1](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/worklogs/week-01-y0unglewis.md) và [tổng hợp giờ công](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/worklogs/SUMMARY.md). Thời gian chuẩn bị báo cáo được ghi riêng trong nhật ký.

## 4. Khó khăn và kết quả

- Node.js 26 không phù hợp với engine project; NVM gặp lỗi kết nối. Đã chạy được Jest và kiểm thử Worklog trên máy cá nhân. Kết quả local được ghi trong Worklog; cấu hình và lượt kiểm thử CI có thể xem tại PR #36 và GitHub Actions.
- Đã hoàn thành các bài học kiến thức và review kiến trúc. Cần củng cố cách tính Visibility Timeout và việc sử dụng Retry/DLQ trong Baseline.
- Chưa có kết quả triển khai AWS. Đã xác minh Region us-east-1, ngân sách hiển thị $50, sử dụng $0, CloudShell đúng account Console và LabRole có sẵn. Log SQS không hiển thị output hoặc lỗi và chưa lưu exit code. Chưa kiểm chứng quyền tạo tài nguyên hoặc iam:PassRole. Đã kết thúc phiên Lab.

## 5. Kế hoạch tuần 2

- W2-01–02: hoàn thiện cấu trúc TypeScript và thiết kế bảng Orders cho Baseline.
- W2-03–05: thiết lập SQS, Lambda tiếp nhận và xử lý đơn hàng.
- W2-06: tích hợp API Gateway và mẫu triển khai theo quyền Learner Lab.
- W2-07–08: kiểm thử luồng Baseline trên AWS, lưu minh chứng và cố định phiên bản để so sánh ở tuần sau.

## 6. Sử dụng AI

ChatGPT hỗ trợ chuẩn bị tài liệu quản lý, cấu hình môi trường, hướng dẫn học tập, câu hỏi kiểm tra, thiết kế kiến trúc và rà soát báo cáo. Model: GPT-6.2. Sáu mục khai báo đã được duyệt ngày 11/12/2026. Xem [AI Log tuần 1](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/ai-logs/week-01.md).


### AI-01 — W1-01

- **Prompt đã dùng:** Hỗ trợ thiết lập repository cho đề tài AWS Lambda Powertools, xây dựng quy định làm việc, phân chia nhiệm vụ theo từng tuần, thiết lập Issues, Milestones và hệ thống Worklog. Chuẩn hóa tài liệu sang tiếng Việt và cập nhật lịch báo cáo.
- **Nội dung AI tạo ra:** README, AGENTS, Roadmap, danh sách nhiệm vụ, cấu trúc Git, Worklog, script tổng hợp giờ công và cấu hình quản lý tiến độ.
- **Phần em đã sửa và hoàn thiện:** Em trao đổi và xác định các yêu cầu quản lý dự án, điều chỉnh quy định làm việc, cách trình bày tài liệu và quy trình khai báo AI. Em kiểm tra, hợp nhất các PR và đóng nhiệm vụ đã hoàn thành.

### AI-02 — W1-02 đến W1-05

- **Prompt đã dùng:** Hướng dẫn tìm hiểu Serverless, AWS Lambda, API Gateway, SQS, DynamoDB, CloudWatch và AWS Lambda Powertools theo phạm vi đề tài. Giải thích các kiến thức bằng ví dụ xử lý đơn hàng, đồng thời tạo câu hỏi kiểm tra mức độ hiểu bài.
- **Nội dung AI tạo ra:** Tài liệu lý thuyết, ví dụ minh họa, sơ đồ, câu hỏi trắc nghiệm, giải thích đáp án và ghi chú kiến thức.
- **Phần em đã sửa và hoàn thiện:** Em đọc và tìm hiểu các nội dung được hướng dẫn, thực hiện bài kiểm tra kiến thức, trao đổi về những phần chưa hiểu và ôn lại các khái niệm còn nhầm lẫn.

### AI-03 — W1-06

- **Prompt đã dùng:** Hỗ trợ thiết lập môi trường Node.js, TypeScript, ESLint, Jest và GitHub Actions. Hướng dẫn cài đặt dependencies, xử lý lỗi không tương thích phiên bản Node.js, lỗi kết nối NVM và kiểm tra hoạt động trên máy cá nhân.
- **Nội dung AI tạo ra:** Cấu hình project, hướng dẫn cài đặt công cụ, các lệnh kiểm thử và phương án xử lý lỗi môi trường.
- **Phần em đã sửa và hoàn thiện:** Em trực tiếp kiểm tra môi trường trên máy cá nhân, clone repository, xử lý lỗi cài đặt Node.js, cài đặt dependencies và chạy kiểm thử. Kết quả Jest đạt 4/4, kiểm thử Worklog đạt 4/4 và kiểm tra SUMMARY thành công.

### AI-04 — W1-07

- **Prompt đã dùng:** Hỗ trợ thiết kế kiến trúc Serverless cho hệ thống xử lý đơn hàng, xác định API Endpoint, cấu trúc dữ liệu DynamoDB, SQS Message, cơ chế xử lý lỗi và các tình huống kiểm thử. Giải thích sự cần thiết của Frontend và hỗ trợ review thiết kế.
- **Nội dung AI tạo ra:** Sơ đồ kiến trúc, API Contract, thiết kế dữ liệu, phương án Baseline và Improved, các tình huống kiểm thử, bản tài liệu sau review và câu hỏi kiểm tra kiến thức.
- **Phần em đã sửa và hoàn thiện:** Em đọc và phân tích bản thiết kế do AI hỗ trợ tạo ra, trao đổi về phạm vi Frontend, số lượng API Endpoint và mục đích của từng thành phần. Em thực hiện bài kiểm tra review kiến trúc, đạt 8/10 câu đúng.

### AI-05 — W1-08

- **Prompt đã dùng:** Hướng dẫn kiểm tra môi trường AWS Learner Lab, các dịch vụ cần sử dụng, quyền hạn, Region, ngân sách và quy ước đặt tên tài nguyên.
- **Nội dung AI tạo ra:** Checklist kiểm tra, hướng dẫn AWS Console/CLI, quy ước đặt tên và Tags.
- **Phần em đã sửa và hoàn thiện:** Em thực hiện kiểm tra môi trường Learner Lab theo hướng dẫn và xác nhận hoàn thành nhiệm vụ. Thông tin chi tiết về quyền và kết quả kiểm tra cần được đối chiếu với minh chứng thực tế.

### AI-06 — W1-01 (chuẩn bị báo cáo)

- **Prompt đã dùng:** Hỗ trợ tổng hợp Worklog, rà soát các nhiệm vụ tuần 1, chuẩn bị báo cáo Markdown, tổ chức minh chứng và cập nhật tài liệu repository theo quy định R4 của giảng viên. Trình bày lại README để giảng viên dễ theo dõi.
- **Nội dung AI tạo ra:** Bản dự thảo Worklog, báo cáo tuần, khai báo AI, README, danh mục minh chứng và hướng dẫn cập nhật repository.
- **Phần em đã sửa và hoàn thiện:** Em cung cấp yêu cầu báo cáo, xác nhận thời gian thực tế của từng nhiệm vụ, trao đổi về nội dung cần trình bày và yêu cầu điều chỉnh tài liệu theo phản hồi của giảng viên.

## 7. Minh chứng

### 7.1. Repository, tài liệu và kiểm thử

- [Danh sách Issues](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues) và [Milestones](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/milestones).
- [Ghi chú kiến thức tuần 1](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/knowledge/README.md).
- [Cấu hình môi trường](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/setup/ENVIRONMENT.md) và [kết quả CI](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/48212529119).
- [Sơ đồ kiến trúc, API và dữ liệu](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/architecture/ARCHITECTURE.md) · [Dữ liệu kiểm thử](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/architecture/fixtures-week-01.json).
- [Worklog](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/worklogs/week-01-y0unglewis.md) · [Tổng hợp giờ công](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/worklogs/SUMMARY.md) · [Khai báo AI](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/docs/ai-logs/week-01.md).

### 7.2. AWS Learner Lab

| Minh chứng | Kết quả |
|---|---|
| [Ngân sách](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/01-lab-budget.webp) | Được cấp $50, đã sử dụng $0 theo hiển thị |
| [Start Lab](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/02-lab-active.webp) | Phiên Lab hoạt động |
| [AWS Console](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/02-aws-console-region.webp) | Region us-east-1 |
| [CloudShell](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/03-cloudshell-identity.webp) | Xác minh đúng tài khoản Console, 01:39:38 UTC ngày 11/12/2026 |
| [Log kiểm tra dịch vụ](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/04-service-access-check_logs.txt) · [Ảnh](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/04-service-access-check.webp) | Lambda: 5 functions có sẵn; DynamoDB và API Gateway v2: danh sách rỗng; CloudWatch: 3 log groups; SQS: không hiện output/lỗi, chưa lưu exit code |
| [Log LabRole](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/05-lab-role_logs.txt) · [Ảnh](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/05-lab-role.webp) | Đọc được thông tin LabRole, trust policy có Lambda |
| [End Lab](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/blob/main/evidence/week-01/learner-lab/06-end-lab.webp) | Kết thúc phiên thành công, chi phí hiển thị $0 |

Tuần 1 chỉ kiểm tra môi trường và quyền đọc; chưa triển khai ứng dụng hoặc kiểm chứng quyền tạo tài nguyên. Việc triển khai sẽ thực hiện ở tuần 2.
