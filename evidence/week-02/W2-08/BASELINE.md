# Phiên bản Baseline — v0.1.0-baseline

## 1. Phiên bản đối chứng

- Ngày kiểm thử: 15/12/2026.
- Region: us-east-1.
- Run ID: W207-20261215142313.
- Git SHA đã kiểm thử: 4e1b82fa7d135c10230b5f8ac6037bf19ec990d0.
- PR kiểm thử: #52.

## 2. Cấu hình hệ thống

| Thành phần | Cấu hình |
|---|---|
| Lambda Runtime | Node.js 22.x |
| Lambda Memory | 256 MB |
| Lambda Timeout | 10 giây |
| SQS | Standard Queue |
| Visibility Timeout | 60 giây |
| Batch Size | 5 |
| Event Source Mapping Maximum Concurrency | 5 |
| Lambda API Reserved Concurrency | 2 |
| Lambda Consumer Reserved Concurrency | 5 |
| Max Receive Count | 5 |
| DynamoDB Partition Key | orderId |
| DynamoDB Billing Mode | PAY_PER_REQUEST |
| API Gateway | HTTP API, AWS_IAM |
| Powertools Idempotency | Chưa tích hợp |
| Partial Batch Response | Chưa bật |

Baseline vẫn sử dụng cơ chế retry mặc định
của Lambda và SQS.

## 3. Dữ liệu kiểm thử

- productId: PROD-001.
- quantity: 2.
- unitPrice: 150000 VND.
- totalAmount: 300000 VND.
- Số lần gửi đơn trùng: 3.

Bộ dữ liệu thiết kế:
[Fixtures](../../../docs/architecture/fixtures-week-01.json).

Script kiểm thử:
[test_baseline_e2e.py](../../../scripts/test_baseline_e2e.py).

## 4. Kết quả thực nghiệm

| Nội dung | Kết quả |
|---|---|
| Health Check | PASS |
| TC01 | PASS |
| TC02 | PASS |
| TC03 | PASS |
| ProcessingCount NORMAL | 1 |
| ProcessingCount DUP | 3 |
| Orders Queue | 0 message |
| DLQ | 0 message |

Đơn hàng gửi trùng được xử lý ba lần.
CloudWatch ghi nhận ba messageId khác nhau.

## 5. Chuẩn bị phiên bản cải tiến

- Giữ nguyên mã nguồn Baseline bằng Git tag.
- Sử dụng Run ID mới cho mỗi lượt kiểm thử.
- Không sử dụng lại orderId của Baseline.
- Giữ cùng dữ liệu nghiệp vụ và cấu hình đối chứng.
- Không xóa dữ liệu đối chứng trước khi lưu minh chứng.
- Chỉ giữ tài nguyên cần thiết cho các nhiệm vụ tiếp theo.

## 6. Xác minh sau khi khởi động lại Learner Lab

- Thời điểm xác minh: 16/12/2026, 07:23–07:24 (UTC+7).
- Account ID: 507796976785.
- Region: us-east-1.
- Kết quả: VERIFY PASS, exit code 0; Event Source Mapping Enabled.
- Lần xác minh đầu báo lỗi cấu hình mapping; lần xác minh sau thành công. Chưa có log chi tiết xác định thuộc tính sai ở lần đầu.
- CodeSHA256 của Lambda API và Consumer khớp với preflight W2-07:
  - API: `wIEahsB+/9oMxEj2a0VXAhh2nWTNdXFh/r/30LR3rpQ=`
  - Consumer: `lI+b6MvM8cDPuv/iRbzoU+P7dEeJHwHqkA6gc6L2OSE=`
- NORMAL và DUP giữ nguyên processingCount lần lượt là 1 và 3; INVALID và MISSING không có Item.
- Orders Queue và DLQ đều có số message hiển thị bằng 0 ở ba trạng thái visible, not visible và delayed.
- Chỉ xác minh cấu hình và dữ liệu đã lưu, không chạy lại E2E hoặc tái triển khai Baseline.
- Giữ tài nguyên cần thiết để tiếp tục tích hợp Powertools; sử dụng namespace mới, không purge queue hoặc xóa bảng Orders. Chưa thực hiện cleanup toàn bộ.

Git tag `v0.1.0-baseline` sẽ được tạo tại commit Baseline đã nghiệm thu sau khi hợp nhất PR W2-08, trước khi thay đổi source cho Powertools. Git SHA kiểm thử W2-07 được lưu riêng ở mục 1.

## 7. Minh chứng

- [Kiểm thử Baseline W2-07](../W2-07/).
- [Xác minh cấu hình W2-08](W2-08-baseline-verify_logs.txt).
- [Snapshot dữ liệu W2-08](W2-08-baseline-snapshot_logs.txt).
