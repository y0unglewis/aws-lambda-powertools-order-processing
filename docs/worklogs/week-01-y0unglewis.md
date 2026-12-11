# Nhật ký công việc — Tuần 1

- Sinh viên: y0unglewis
- Khoảng ngày ghi nhật ký (UTC+7): 04/12/2026–11/12/2026.
- Hạn báo cáo theo lịch: 11/12/2026.
- Mục tiêu: nghiên cứu dịch vụ AWS, thiết kế kiến trúc và chuẩn bị môi trường.
- Tổng thời gian thực hiện: 550 phút (9 giờ 10 phút).

## Phiên làm việc

| Mã phiên | Ngày | Mã nhiệm vụ | Phút thực tế | Công việc                                                                                                                   | Minh chứng |
|---|---|---|---:|---|---|
| w01-y0unglewis-001 | 2026-12-10 | W1-01 | 120 | Thiết lập repository, quy định, Issues, Milestones và Worklog; tổng thời lượng nhiều lượt trong tuần đến 10/12              | [Issue #2](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/2), [PR #1](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/1), [PR #34–39](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pulls?q=is%3Apr+is%3Amerged) |
| w01-y0unglewis-002 | 2026-12-10 | W1-02 | 45 | Học Serverless, Lambda, API Gateway, trigger và HTTP 202; làm bài kiểm tra                                                  | [Ghi chú](../knowledge/W1-02-Lambda-API-Gateway.md) |
| w01-y0unglewis-003 | 2026-12-10 | W1-03 | 45 | Học SQS, Visibility Timeout, Retry, DLQ và batch; làm bài kiểm tra                                                          | [Ghi chú](../knowledge/W1-03-SQS.md) |
| w01-y0unglewis-004 | 2026-12-10 | W1-04 | 55 | Học DynamoDB, khóa, Conditional Write và CloudWatch; làm bài kiểm tra                                                       | [Ghi chú](../knowledge/W1-04-DynamoDB-CloudWatch.md) |
| w01-y0unglewis-005 | 2026-12-10 | W1-05 | 60 | Học Powertools, phân loại lỗi và cơ chế phục hồi; Mini Test 15/15                                                           | [Ghi chú](../knowledge/W1-05-Powertools.md) |
| w01-y0unglewis-006 | 2026-12-10 | W1-06 | 50 | Kiểm tra công cụ, clone repo, khắc phục lỗi Node.js/NVM, cài dependencies và kiểm thử local                                 | [PR #36](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/pull/36), [CI](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/48212529119) |
| w01-y0unglewis-007 | 2026-12-11 | W1-07 | 40 | Đọc và review thiết kế có AI hỗ trợ, trao đổi FE/API/phạm vi; Mini Test 8/10                                                | [Kiến trúc](../architecture/ARCHITECTURE.md) |
| w01-y0unglewis-008 | 2026-12-10 | W1-08 | 20 | Kiểm tra môi trường Learner Lab                                                                                             | [Issue #9](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/9), [ghi nhận](../../evidence/week-01/learner-lab/README.md) |
| w01-y0unglewis-009 | 2026-12-11 | W1-01 | 90 | Chuẩn bị báo cáo tuần 1, đọc và rà soát tài liệu, đối chiếu yêu cầu R4 và minh chứng; thời lượng riêng không trùng các task | [Báo cáo](../reports/week-01.md) |
| w01-y0unglewis-010 | 2026-12-11 | W1-08 | 25 | Kiểm tra CloudShell đúng tài khoản Lab, Region, ngân sách, các lệnh list/get-role, thu thập ảnh và log, kết thúc Lab        | [Minh chứng Learner Lab](../../evidence/week-01/learner-lab/README.md) |

## Công việc được AI hỗ trợ

Công cụ: ChatGPT - Model GPT-6.2. AI hỗ trợ quản lý repository, cấu hình, tài liệu học, câu hỏi kiểm tra, thiết kế và rà soát báo cáo. Khai báo chi tiết đã được duyệt; xem [AI Log tuần 1](../ai-logs/week-01.md).

## Phiên làm việc trên AWS

W1-08: tổng 45 phút gồm 20 phút ban đầu và 25 phút kiểm tra bổ sung ngày 11/12. Region us-east-1, ngân sách hiển thị $50, đã sử dụng $0. CloudShell truy cập đúng account Console, role voclabs; đã đọc được LabRole. Log SQS không hiện kết quả hoặc lỗi, không có exit code. Đã End Lab thành công. Chưa kiểm chứng quyền tạo tài nguyên/PassRole hoặc triển khai ứng dụng. Xem [Learner Lab](../../evidence/week-01/learner-lab/README.md).

## Vướng mắc và kế hoạch tiếp theo

- Node.js ban đầu không tương thích và NVM không tải được manifest; đã chạy được các kiểm thử local nêu trên. Cần lưu thêm phiên bản công cụ và log đầy đủ typecheck/lint/build nếu có.
- Kiến trúc mới được review về thiết kế, chưa triển khai AWS; cần củng cố Visibility Timeout và Retry/DLQ trong baseline.
- Tuần 2: hoàn thiện cấu trúc, triển khai baseline, kiểm thử và ghi minh chứng AWS trong phạm vi quyền Learner Lab.
