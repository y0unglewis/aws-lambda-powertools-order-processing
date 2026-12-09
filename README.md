# AWS Lambda Powertools — Reliable Order Processing

A fault-tolerant serverless order-processing application using AWS Lambda Powertools, SQS, DynamoDB, API Gateway and CloudWatch.

## Giới thiệu

Đồ án Cloud Computing đợt 2, HK1 2026–2027 (Serverless). Đề tài: **Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools**. GVHD: Huỳnh Xuân Phụng. Phase 1: 4 tuần, tối đa 2 sinh viên, mỗi sinh viên ít nhất 8 giờ/tuần.

## Phạm vi

- POST /orders: kiểm tra dữ liệu giả lập và đưa vào SQS; trả 202 khi tiếp nhận thành công.
- GET /orders/{orderId}: truy vấn đơn đã xử lý; GET /health: kiểm tra API.
- Consumer xử lý từng đơn, dùng Powertools Idempotency, Batch Processing, Logger và Metrics; thử lại có kiểm soát, DLQ, partial batch failure.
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
| [AGENTS.md](AGENTS.md) | Quy tắc AI coding agents |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Quy trình đóng góp và Git |
| [SECURITY.md](SECURITY.md) | Bảo mật repo public |
| [PROJECT_REQUIREMENTS.md](docs/PROJECT_REQUIREMENTS.md) | Yêu cầu GVHD và nghiệm thu |
| [AWS_LAB_RULES.md](docs/AWS_LAB_RULES.md) | Giới hạn AWS và cleanup |
| [ROADMAP.md](docs/ROADMAP.md) | Kế hoạch 4 tuần |
| [TASK_BREAKDOWN.md](docs/TASK_BREAKDOWN.md) | Task, dependency, người phụ trách, acceptance criteria |
| [WORKLOG_TEMPLATE.md](docs/WORKLOG_TEMPLATE.md) | Nhật ký cá nhân |
| [PR template](.github/PULL_REQUEST_TEMPLATE.md) | Checklist review |

## Trạng thái

Đang chuẩn bị nền tảng development local/CI; chưa có ứng dụng xử lý đơn hàng và chưa triển khai AWS. Cấu trúc và tham số kỹ thuật là đề xuất đến khi xác nhận ở tuần 1. Repo public: dùng dữ liệu giả lập, giữ bằng chứng gốc chứa Account ID, region và thời gian để nộp riêng. Không đưa credentials lên GitHub.

## Theo dõi tiến độ và giờ công

- [32 GitHub Issues](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues) là backlog theo task ID.
- [Worklog guide](docs/worklogs/README.md), [pending entries](docs/worklogs/PENDING.md), [summary](docs/worklogs/SUMMARY.md). Ghi phút thực tế mỗi phiên, không cộng thời gian AI tự chạy. Chạy `python scripts/summarize_worklogs.py --write` để tổng hợp.

## Development setup

See [Windows / local environment setup](docs/setup/ENVIRONMENT.md). Node.js 22, npm, strict TypeScript, ESLint and Jest. Install via `npm ci --ignore-scripts`, then run `npm run check`. No AWS credentials or cloud deployment are required for these checks.
