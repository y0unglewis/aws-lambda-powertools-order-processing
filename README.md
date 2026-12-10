# AWS Lambda Powertools — Xử lý đơn hàng tin cậy

Ứng dụng xử lý đơn hàng serverless có khả năng chịu lỗi, sử dụng AWS Lambda Powertools, SQS, DynamoDB, API Gateway và CloudWatch.

## Giới thiệu

Đồ án Cloud Computing đợt 2, HK1 2026–2027 (Serverless). Đề tài: **Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools**. GVHD: Huỳnh Xuân Phụng.

## Phạm vi

- POST /orders: kiểm tra dữ liệu giả lập và đưa vào SQS; trả 202 khi tiếp nhận thành công.
- GET /orders/{orderId}: truy vấn đơn đã xử lý; GET /health: kiểm tra API.
- Lambda xử lý từng đơn, dùng Powertools Idempotency, Batch Processing, Logger và Metrics; thử lại có kiểm soát, DLQ, partial batch failure.
- So sánh baseline và improved trên AWS Learner Lab bằng cùng dữ liệu và cấu hình kiểm thử.
- Không thanh toán thật, không bắt buộc frontend, không X-Ray. Phase 2/3 không thuộc phạm vi 4 tuần.

## Kiến trúc đề xuất

```mermaid
flowchart TD
  A[Postman / test script] --> B[API Gateway]
  B --> C[Order API Lambda]
  C --> Q[SQS Standard Queue]
  Q --> P[Order Processor Lambda]
  Q --> D[Dead Letter Queue]
  P --> O[DynamoDB Orders]
  P --> I[DynamoDB Idempotency]
  C --> O
  C --> W[CloudWatch]
  P --> W
```

TypeScript, Node.js runtime tương thích với AWS, AWS SDK v3, Powertools, Jest, npm lockfile. CloudFormation là phương án IaC đề xuất; xác minh quyền và cách đóng gói trước khi chốt. Dùng LabRole có sẵn, không tạo IAM user/role.

## Tài liệu

| File | Mục đích |
|---|---|
| [AGENTS.md](AGENTS.md) | Quy tắc dành cho AI hỗ trợ lập trình |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Quy trình đóng góp và Git |
| [SECURITY.md](SECURITY.md) | Bảo mật repo public |
| [PROJECT_REQUIREMENTS.md](docs/PROJECT_REQUIREMENTS.md) | Yêu cầu GVHD và nghiệm thu |
| [AWS_LAB_RULES.md](docs/AWS_LAB_RULES.md) | Giới hạn AWS và cleanup |
| [REPORT_SCHEDULE.md](docs/REPORT_SCHEDULE.md) | Lịch thực hiện và hạn báo cáo |
| [ROADMAP.md](docs/ROADMAP.md) | Kế hoạch 4 tuần |
| [TASK_BREAKDOWN.md](docs/TASK_BREAKDOWN.md) | Danh sách nhiệm vụ, điều kiện phụ thuộc và tiêu chí nghiệm thu |
| [WORKLOG_TEMPLATE.md](docs/WORKLOG_TEMPLATE.md) | Nhật ký cá nhân |
| [PR template](.github/PULL_REQUEST_TEMPLATE.md) | Danh sách kiểm tra trước khi hợp nhất |

## Trạng thái

Đang chuẩn bị nền tảng phát triển trên máy cá nhân và CI; chưa có ứng dụng xử lý đơn hàng và chưa triển khai AWS. Cấu trúc và tham số kỹ thuật là đề xuất đến khi xác nhận ở tuần 1. Repo public: dùng dữ liệu giả lập, giữ bằng chứng gốc chứa Account ID, region và thời gian để nộp riêng. Không đưa credentials lên GitHub.

## Theo dõi tiến độ và giờ công

- [32 GitHub Issues](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues) là backlog theo task ID.
- [Hướng dẫn ghi nhật ký](docs/worklogs/README.md), [Nhật ký chờ xác nhận](docs/worklogs/PENDING.md), [Tổng hợp giờ công](docs/worklogs/SUMMARY.md). Ghi phút thực tế mỗi phiên, không cộng thời gian AI tự chạy. Chạy `python scripts/summarize_worklogs.py --write` để tổng hợp.

## Thiết lập môi trường phát triển

Xem [hướng dẫn thiết lập trên Windows và máy cá nhân](docs/setup/ENVIRONMENT.md). Sử dụng Node.js 22, npm, TypeScript strict, ESLint và Jest. Cài đặt bằng `npm ci --ignore-scripts`, sau đó chạy `npm run check`. Không cần thông tin xác thực AWS hoặc triển khai cloud để thực hiện các kiểm tra này.
