# W4-08 — Sơ đồ kiến trúc AWS (As-Built: Baseline và Improved)

- **Issue:** [#44](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/44)
- **Tài liệu thiết kế tuần 1 (lịch sử):** [ARCHITECTURE.md](ARCHITECTURE.md)
- **Đối chiếu thực nghiệm AWS:** [W4-01-Benchmark-And-Verification.md](../knowledge/W4-01-Benchmark-And-Verification.md) (`us-east-1`, Account `507796976785`, ngày `2026-12-25`)
- **Bộ biểu tượng:** AWS Architecture Icons chính thức (`mxgraph.aws4.*`, tương thích đầy đủ với `diagrams.net` / `draw.io`).

## 1. Danh mục tệp bàn giao

| Sơ đồ | Phiên bản / Tag đóng băng | File nguồn chỉnh sửa (`.drawio`) | Ảnh độ phân giải cao (`.png`, `2×`) | PDF vector (`.pdf`, 1 trang ngang) |
|---|---|---|---|---|
| **Baseline Architecture** | `v0.1.0-baseline` (`976ae659`) | [baseline-architecture.drawio](baseline-architecture.drawio) | [baseline-architecture.png](baseline-architecture.png) | [baseline-architecture.pdf](baseline-architecture.pdf) |
| **Improved Architecture** | `v0.2.0-reliable` (`f7e79f46`) | [improved-architecture.drawio](improved-architecture.drawio) | [improved-architecture.png](improved-architecture.png) | [improved-architecture.pdf](improved-architecture.pdf) |

> **Phân biệt artifact:** Sơ đồ Improved phản ánh đúng tag đóng băng `v0.2.0-reliable`. Artifact fault-injection riêng (`w4-01-fault`) chỉ dùng trong thực nghiệm `timeout10s`/`hardcrash` tại W4-01, không đưa vào cấu trúc vận hành chuẩn của `v0.2.0-reliable`.

## 2. Sơ đồ trực quan

### 2.1. Baseline Architecture (`v0.1.0-baseline`)

![Baseline Architecture v0.1.0](baseline-architecture.png)

### 2.2. Improved Architecture (`v0.2.0-reliable`)

![Improved Architecture v0.2.0](improved-architecture.png)

## 3. Lý do lựa chọn dịch vụ AWS và dịch vụ KHÔNG đưa vào sơ đồ

| Dịch vụ / Thành phần | Vai trò trong kiến trúc thực tế | Lý do lựa chọn |
|---|---|---|
| **API Gateway HTTP API** | Tiếp nhận `POST /orders`, `GET /orders/{orderId}`, `GET /health` | Chi phí thấp hơn REST API, hỗ trợ tích hợp `AWS_PROXY`, xác thực `AWS_IAM`, TLS và stage throttling (`5 RPS / burst 10` ở bản Improved) |
| **AWS Lambda (`Node.js 22.x`)** | `API Lambda` (tiếp nhận/truy vấn) và `Consumer Lambda` (xử lý bất đồng bộ) | Mô hình serverless phù hợp workload thử nghiệm, tách rõ mặt phẳng tiếp nhận và xử lý; dùng `256 MB`, timeout `10s`, reserved concurrency `2` và `5` (`7 <= 10` giới hạn Lab) |
| **Amazon SQS Standard + DLQ** | Hàng đợi tách rời tiếp nhận và xử lý; cô lập lỗi kéo dài | Đảm bảo độ bền thông điệp bất đồng bộ theo cơ chế **at-least-once**; cấu hình `visibility timeout 60s` (`6×` Lambda timeout) và `maxReceiveCount 5` |
| **Amazon DynamoDB (`On-Demand`)** | Bảng `Orders` (`PK: orderId`) và bảng `Idempotency` (`PK: id`, chỉ ở Improved) | Không cần quản trị cluster, hỗ trợ conditional write nguyên tử (`attribute_not_exists(orderId)`) và TTL `24h` (`ENABLED`, đủ điều kiện hết hạn) |
| **AWS Lambda Powertools `v2.37.0`** | 4 module trong Consumer Improved: `Idempotency`, `Batch Processor`, `Logger`, `Metrics` | Chuẩn hóa xử lý trùng lặp, `SQSBatchResponse` cho partial batch failure, JSON logs đã sanitize và custom metrics qua EMF |
| **Amazon CloudWatch** | Logs, `7` custom metrics (`OrderProcessing`), `1` Dashboard (`8` widgets), `2` Alarms | Giải pháp quan sát bản địa, không cần dựng hạ tầng ngoài; Alarms theo dõi `Lambda Errors` và `SQS DLQ Visible` |

**Các dịch vụ KHÔNG triển khai và KHÔNG đưa vào sơ đồ (tránh thổi phồng kiến trúc):**
- **AWS X-Ray:** bị giới hạn theo quy định đề tài và `docs/AWS_LAB_RULES.md`.
- **VPC / EC2 / NAT Gateway:** không cần thiết cho bài toán serverless dùng managed HTTPS endpoints, tránh phát sinh chi phí và cấu hình ngoài phạm vi.
- **AWS Step Functions:** không dùng orchestration workflow nhiều bước; SQS Standard + Lambda ESM đáp ứng đúng yêu cầu bài toán.
- **Amazon SNS / Alarm Actions:** hai CloudWatch Alarms được cấu hình không gửi thông báo (`No SNS / No Alarm Actions`).
- **Execution role least-privilege riêng:** không được phép tạo IAM role mới trên AWS Learner Lab; sơ đồ mô tả trung thực `LabRole` dùng chung.

## 4. Luồng xử lý và phân biệt đường nối

Cả hai sơ đồ tách biệt các nhóm đường nối bằng màu sắc và kiểu nét có chú giải phía dưới:
- **Nét liền xanh dương (`Luồng dữ liệu chính`):**
  1. `POST /orders`: Client (ký `SigV4 AWS_IAM` qua `HTTPS/TLS`) → API Gateway (`AWS_PROXY`) → API Lambda → `SQS SendMessage` → trả `HTTP 202` (`400` nếu input sai, `503` nếu lỗi gửi queue).
  2. Xử lý bất đồng bộ: SQS Standard → Event Source Mapping (`batch size 5`, `window 0s`) → Consumer Lambda → DynamoDB.
     - **Baseline:** gọi `UpdateItem` tăng `processingCount` (không kiểm tra idempotency → ghi lặp `3/10` và `30/100` ở W4-01).
     - **Improved:** Powertools `Idempotency` thực hiện conditional `PutItem` (`ReturnValuesOnConditionCheckFailure='ALL_OLD'`) trên bảng `Idempotency`, ghi mới đơn hợp lệ vào `Orders` bằng conditional write `attribute_not_exists(orderId)`, sau đó cập nhật bản ghi idempotency sang `COMPLETED`.
  3. `GET /orders/{orderId}`: đi theo hành lang phía trên từ API Lambda trực tiếp sang bảng `Orders`, trả `200` hoặc `404`.
- **Nét đứt cam (`Retry`):**
  - **Baseline:** `ReportBatchItemFailures: OFF` → 1 record lỗi có thể khiến toàn bộ batch bị giao lại từ SQS.
  - **Improved:** `ReportBatchItemFailures: ON` → Powertools `Batch Processor` trả `SQSBatchResponse` chỉ chứa `messageId` của record lỗi để SQS retry riêng record đó. **Lưu ý giới hạn:** cơ chế partial batch retry **không** áp dụng vô điều kiện — nếu Lambda timeout (`10s`), gặp runtime crash (`Runtime.ExitError`) hoặc không trả được `SQSBatchResponse` hợp lệ, toàn bộ batch chưa xác nhận sẽ quay lại SQS sau `VisibilityTimeout`.
- **Nét đứt đỏ (`DLQ`):** thông điệp thất bại vượt quá `maxReceiveCount = 5` tự động chuyển sang SQS DLQ.
- **Nét đứt tím (`Native SQS Redrive`, chỉ ở Improved):** phục hồi có kiểm soát thủ công từ DLQ quay lại SQS Standard sau khi khắc phục nguyên nhân lỗi.
- **Nét chấm xanh ngọc (`Observability`):**
  - **Baseline:** chỉ đẩy `console.log / stdout` cơ bản về CloudWatch Logs.
  - **Improved:** đẩy structured JSON + EMF (`OrderProcessing`, dimension duy nhất `service=order-processing`) sang CloudWatch Logs phục vụ `7` custom metrics và `1` Dashboard (`8` widgets) để **trực quan hóa**. **Hai CloudWatch Alarms đánh giá trực tiếp các CloudWatch metrics** (`AWS/Lambda: Errors` và `AWS/SQS: ApproximateNumberOfMessagesVisible`), **không** theo dõi hay phụ thuộc vào Dashboard.

## 5. Trust Boundary và đối chiếu thiết lập Reliability / Security

**Trust boundaries chính:**
1. **External Client → API Gateway HTTP API:** biên xác thực và mã hóa truyền dẫn (`HTTPS/TLS` + `SigV4 AWS_IAM`). Request không ký hoặc sai quyền bị từ chối `HTTP 403` (đã xác minh ở TC15 W4-01).
2. **AWS Region `us-east-1` (Managed Services):** Lambda thực thi dưới `LabRole` dùng chung; dữ liệu lưu trữ trên SQS Standard, DLQ, DynamoDB `Orders` và `Idempotency` được mã hóa khi lưu trữ (`SSE`).

| Thiết lập | Baseline (`v0.1.0-baseline`) | Improved (`v0.2.0-reliable`) |
|---|---|---|
| **Auth / Transport** | `AWS_IAM` + TLS | `AWS_IAM` + TLS |
| **API Gateway Throttling** | Không cấu hình riêng | `rate = 5 RPS`, `burst = 10` |
| **Lambda Runtime / Memory / Timeout** | `nodejs22.x`, `256 MB`, `10s` | `nodejs22.x`, `256 MB`, `10s` |
| **Reserved Concurrency (API / Consumer)** | `2` / `5` (tổng `7 <= 10`) | `2` / `5` (tổng `7 <= 10`) |
| **SQS Standard Visibility / maxReceiveCount** | `60s` / `5` | `60s` / `5` |
| **ESM Batch / Window / MaxConcurrency** | `5` / `0s` / `5` | `5` / `0s` / `5` |
| **Partial Batch (`ReportBatchItemFailures`)** | **OFF** (`[]`) | **ON** (`["ReportBatchItemFailures"]`) |
| **DynamoDB Idempotency & TTL** | Không có | Có (`TTL 24h ENABLED`) |
| **Powertools (`v2.37.0`)** | Không dùng | Idempotency, Batch, Logger, Metrics |
| **Native SQS Redrive** | Không minh chứng vận hành | Có kiểm soát (`TC11` / `TC12` PASS) |
| **CloudWatch Observability** | Logs cơ bản | Logs JSON + EMF, `7` metrics, `1` Dashboard, `2` Alarms (no SNS) |
| **IAM Role** | `LabRole` dùng chung | `LabRole` dùng chung |

## 6. Giới hạn thực tế của AWS Learner Lab

1. **Quyền IAM (`LabRole` dùng chung):** không được tạo IAM User/Role/Policy riêng để tách least-privilege giữa `API Lambda` và `Consumer Lambda`.
2. **Giới hạn concurrency:** tổng Lambda reserved concurrency phải `<= 10` (thực nghiệm dùng `2 + 5 = 7`).
3. **Ngữ nghĩa giao vận:** SQS Standard đảm bảo **at-least-once**; kiến trúc Improved đạt *idempotent business processing* (`processingCount = 1` trong phạm vi kiểm thử), **không** tuyên bố `exactly-once` tuyệt đối.
4. **Hạn chế quan sát và kiểm thử đã ghi nhận:** không dùng X-Ray, không có SNS notification cho Alarms, `Cost Explorer` chưa thu thập được ở W4-03, kiểm thử tín hiệu `SIGKILL` cụ thể còn `INCONCLUSIVE` và `OOM` ở trạng thái `NOT_RUN`.
