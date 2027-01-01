# W4-03 — Đánh giá chi phí AWS (us-east-1) và mô phỏng theo quy mô

- **Issue:** [#29](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/29)
- **Region / Ngày tra cứu đơn giá:** `us-east-1` / `2026-12-25`
- **Tệp dữ liệu xuất:** [cost_analysis_summary.json](../../evidence/week-04/W4-02/cost_analysis_summary.json), [cost_simulation.csv](../../evidence/week-04/W4-02/cost_simulation.csv).
- **Biểu đồ:** [Hình 5 — Cơ cấu biến phí 100 events và mô phỏng chi phí tháng](../../evidence/week-04/W4-02/chart_05_cost_breakdown_and_scaling.png).

> **Nguyên tắc bắt buộc:** Phân biệt rõ **chi phí thực tế đã quan sát**, **chi phí ước tính từ số đo benchmark** và **chi phí mô phỏng theo tải lớn hơn**. Không suy diễn việc giảm `100%` duplicate business side effects thành giảm `100%` chi phí hạ tầng AWS.

## 1. Đơn giá chính thức AWS `us-east-1` (tra cứu `2026-12-25`, trước Free Tier)

| Dịch vụ / Thành phần | Đơn giá chuẩn (`us-east-1`) | Nguồn chính thức | Ghi chú áp dụng |
|---|---:|---|---|
| **Lambda Requests** | `$0.20 / 1M` requests | [AWS Lambda Pricing](https://aws.amazon.com/lambda/pricing/) | Free Tier: `1M` requests/tháng |
| **Lambda Duration (`x86_64`)** | `$0.0000166667 / GB-second` | [AWS Lambda Pricing](https://aws.amazon.com/lambda/pricing/) | `256 MB = 0.25 GB`; dùng `Billed Duration` thực tế từ `REPORT` logs (gồm `Init Duration` khi cold start); Free Tier `400,000 GB-s/tháng` |
| **API Gateway HTTP API** | `$1.00 / 1M` requests | [API Gateway Pricing](https://aws.amazon.com/api-gateway/pricing/) | `300M` requests đầu/tháng; payload `<= 512 KB` |
| **SQS Standard** | `$0.40 / 1M` requests | [Amazon SQS Pricing](https://aws.amazon.com/sqs/pricing/) | Giả định **không batching**: `3` requests/message (`Send` + `Receive` + `Delete`); Free Tier `1M`/tháng |
| **DynamoDB On-Demand WRU** | `$0.625 / 1M` WRUs | [DynamoDB Pricing](https://aws.amazon.com/dynamodb/pricing/on-demand/) | Giá sau đợt giảm `50%` (item `<= 1 KB`) |
| **DynamoDB On-Demand RRU** | `$0.125 / 1M` RRUs | [DynamoDB Pricing](https://aws.amazon.com/dynamodb/pricing/on-demand/) | Strongly consistent read `<= 4 KB` |
| **DynamoDB Storage** | `$0.25 / GB-month` | [DynamoDB Pricing](https://aws.amazon.com/dynamodb/pricing/on-demand/) | Free Tier `25 GB`/tháng |
| **CloudWatch Logs Ingestion** | `$0.50 / GB` | [CloudWatch Pricing](https://aws.amazon.com/cloudwatch/pricing/) | Standard class; Free Tier `5 GB`/tháng |
| **CloudWatch Logs Storage** | `$0.03 / GB-month` | [CloudWatch Pricing](https://aws.amazon.com/cloudwatch/pricing/) | Mô phỏng dùng **log bytes chưa nén làm proxy**, không phải dung lượng nén thực tế đã đo |
| **CloudWatch Custom Metrics** | `$0.30 / metric-month` | [CloudWatch Pricing](https://aws.amazon.com/cloudwatch/pricing/) | Dự án dùng `7` custom metrics (`$2.10/tháng`); Free Tier `10` metrics |
| **CloudWatch Dashboard** | `$3.00 / dashboard-month` | [CloudWatch Pricing](https://aws.amazon.com/cloudwatch/pricing/) | Dự án dùng `1` dashboard (`$3.00/tháng`); Free Tier `3` dashboards |
| **CloudWatch Alarms (Standard)** | `$0.10 / alarm-month` | [CloudWatch Pricing](https://aws.amazon.com/cloudwatch/pricing/) | Dự án dùng `2` alarms (`$0.20/tháng`); Free Tier `10` alarms |

## 2. Số hiển thị trên Cost Explorer và ngân sách Learner Lab

- Phiên benchmark 25/12/2026 chưa lấy Cost Explorer. Ngày 01/01/2027 sinh viên đã truy cập và lấy dữ liệu cho 01/12–31/12/2026, Monthly và Daily, nhóm theo Service, chỉ số Unblended cost. Có 10 nhóm dịch vụ, giao diện hiển thị tổng `-$0.00`. CSV gốc ghi tổng `-1.746e-7 USD`. [Ảnh và CSV](../../evidence/week-04/W4-03/README.md).
- Learner Lab hiển thị Used $0.10 of $50, tương đương 0,2% ngân sách tích lũy của lab. [Ảnh ngân sách](../../evidence/week-04/W4-03/W4-03-learner-lab-final-budget.png).
- Ảnh sau final cleanup ngày 01/01/2027 hiển thị **$0.10 / $50 (0,2%)** sử dụng tích lũy ở cấp Learner Lab. Chi phí riêng của đồ án chưa xác định từ billing do kỳ Cost Explorer 01–31/12/2026 được nhóm theo Service, chưa lọc theo tag. Các số benchmark và mô phỏng tháng là ước tính trước Free Tier. [Ảnh sau final cleanup](../../evidence/week-04/W4-07/W4-07-05-final-budget.png).
- Cost Explorer chưa lọc theo tag đồ án. Số hiển thị có thể bị làm tròn và dữ liệu có thể cập nhật trễ. Chưa xác định chi phí thực tế riêng của đồ án. Mô hình ở các mục dưới là ước tính trước Free Tier.

## 3. Chi phí ước tính từ số đo thực tế 4 lượt benchmark (trước Free Tier)

Dữ liệu `Billed Duration` (bao gồm `Init Duration` khi xảy ra cold start) và độ dài log message (dùng làm **proxy** ước tính ingestion) được trích trực tiếp từ `api-cloudwatch-full.json` và `consumer-cloudwatch-full.json` trong gói ngoại tuyến `W4-01-final-evidence.tar.gz` (kích thước trung bình DynamoDB item: `Orders ~374.5 B`, `Idempotency ~613.3 B` — đều `< 1 KB`).

**Lưu ý mô hình DynamoDB (đã kiểm chứng trên source `@aws-lambda-powertools/idempotency@2.37.0`):**
Trong `node_modules/@aws-lambda-powertools/idempotency/lib/cjs/persistence/DynamoDBPersistenceLayer.js:164-199`, `_putRecord()` dùng `PutItemCommand` với `ConditionExpression` kèm **`ReturnValuesOnConditionCheckFailure: 'ALL_OLD'`**. Khi gặp **duplicate cache hit**, `PutItemCommand` thất bại có điều kiện **vẫn tiêu tốn `1 WRU`** trên DynamoDB On-Demand và trả trực tiếp bản ghi `COMPLETED` qua `error.Item` mà **không** phát sinh `GetItemCommand` (**`0 RRU`**). Với mỗi unique order: `1 WRU` (`Idempotency` `INPROGRESS`) + `1 WRU` (`Orders` `PutItem`) + `1 WRU` (`Idempotency` `COMPLETED`) = **`3 WRUs`**. Với retry `IdempotencyAlreadyInProgressError` (`improved-10`): `+1 WRU` cho conditional `PutItem` nhận `INPROGRESS` qua `ALL_OLD`. DynamoDB TTL deletion (`expiration`) là **miễn phí (`$0`)**.

| Lượt benchmark | API / Consumer Billed (ms) | Tổng GB-s | SQS Reqs | DDB WRU / RRU | CW Logs (bytes) | Biến phí ước tính (USD) |
|---|---:|---:|---:|---:|---:|---:|
| **Baseline 10** | `1,741` / `3,548` | `1.32225` | `30` | `10` / `0` | `8,282` | **`$0.00005814`** (`0.058 mUSD`) |
| **Improved 10** | `1,726` / `6,966` | `2.17300` | `32` | `25` / `0` | `20,956` | **`$0.00008860`** (`0.089 mUSD`, **`+52.4%`**) |
| **Baseline 100** | `3,792` / `4,694` | `2.12150` | `300` | `100` / `0` | `72,019` | **`$0.00039139`** (`0.391 mUSD`) |
| **Improved 100** | `1,864` / `4,540` | `1.60100` | `300` | `240` / `0` | `166,692` | **`$0.00051431`** (`0.514 mUSD`, **`+31.4%`**) |

*(Tách riêng `100` events: trên **Baseline**, SQS `$0.000120` + API GW `$0.000100` + Lambda `$0.00007536` + DynamoDB `$0.0000625` + CW Logs proxy `$0.00003354`; trên **Improved**, DynamoDB tăng lên **`$0.000150` (`2.40×`)** do bảng Idempotency kèm failed conditional `PutItem` (`ALL_OLD`), CloudWatch Logs proxy tăng lên **`$0.00007762` (`2.31×`)** do JSON + EMF, Lambda là `$0.00006668` ở lượt đơn lẻ này — trong đó việc `Improved 100` có `0` cold start là một yếu tố có khả năng ảnh hưởng.)*

*(Phạm vi và giới hạn ước tính lượt benchmark: **SQS** dùng giả định **không batching** `3` requests/message và `+2` requests/retry là **ước tính**, không phải số request billing thực tế; **CloudWatch Logs (bytes)** là **proxy từ độ dài UTF-8 của log message**, không phải billed ingestion đã xác minh của AWS (chưa gồm overhead metadata/đóng gói nếu có); lượt benchmark đơn lẻ **chưa tính chi phí storage** vì phụ thuộc chính sách retention và thời lượng lưu trữ thực tế; nhánh fallback `findById` trong `Orders` chỉ chạy khi post-write crash retry nên không cộng vào đường duplicate cache hit chuẩn. **Các khoản chưa được đưa vào mô hình:** SQS empty-receive polling khi ESM giữ `Enabled` nhàn rỗi, các truy vấn CloudWatch API/Logs Insights, retry ngoài giả định và chi phí data transfer nếu có.)*

## 4. Mô phỏng chi phí tháng theo workload lớn hơn (`30%` duplicate, trạng thái ấm)

Giả định sử dụng **warm billed mean thực tế từ `100` events**: Baseline (`API=21.70 ms`, `Consumer=14.14 ms`, `Logs proxy=720.2 B/event`); Improved (`API=18.64 ms`, `Consumer=45.40 ms`, `Logs proxy=1,666.9 B/event`). **Lưu ý giả định storage DynamoDB:** mô phỏng chỉ tính **kịch bản dung lượng một tháng** (chưa tính tích lũy `Orders` qua nhiều tháng); với `Idempotency`, **`TTL 24h` là thời điểm đủ điều kiện hết hạn, không bảo đảm xóa tức thời**, nên hệ số `1/30` tháng chỉ là xấp xỉ steady-state lý tưởng (xóa TTL miễn phí `$0`). CloudWatch Logs trong mô phỏng tháng áp đơn giá ingestion (`$0.50/GB`) và `1` tháng storage (`$0.03/GB-month`) lên **log bytes chưa nén làm proxy** — **không phải** dung lượng nén thực tế đã đo trên AWS. Định phí CloudWatch cho Improved: **`$5.30/tháng`** (`7` custom metrics `$2.10` + `1` dashboard `$3.00` + `2` alarms `$0.20`).

| Quy mô / tháng | Biến phí Baseline | Biến phí Improved | Chênh lệch biến phí | Định phí CW (Improved) | Tổng Improved (trước Free Tier) |
|---:|---:|---:|---:|---:|---:|
| **`10,000` events** (`7K` unique, `3K` dup) | `$0.0379` | `$0.0525` | **`+38.6%`** | `$5.3000` | **`$5.3525`** |
| **`100,000` events** (`70K` unique, `30K` dup) | `$0.3791` | `$0.5254` | **`+38.6%`** | `$5.3000` | **`$5.8254`** |
| **`1,000,000` events** (`700K` unique, `300K` dup) | `$3.7909` | `$5.2540` | **`+38.6%`** | `$5.3000` | **`$10.5540`** |

*(Lưu ý: với tài khoản mới/đủ điều kiện AWS Free Tier, hầu hết quy mô `10K–100K` events/tháng và toàn bộ định phí CloudWatch `7` metrics + `1` dashboard + `2` alarms đều nằm trong hạn mức miễn phí hàng tháng; bảng trên tính trước Free Tier để minh bạch chi phí biên.)*

## 5. Kết luận kinh tế & 5 đề xuất tối ưu chi phí

1. **Giảm `100%` duplicate side effects không làm giảm `100%` chi phí hạ tầng AWS:** thực tế biến phí Improved **cao hơn Baseline khoảng `+38.6%`** ở trạng thái ấm (`+31.4%` trên lượt đo `100` events, `+52.4%` trên lượt `10` events) do:
   - Mọi request (kể cả duplicate) vẫn đi qua API Gateway, SQS và Lambda Consumer.
   - Bảng `Idempotency` phát sinh **`3` WRUs/unique order** và **`1` WRU/duplicate cache hit** (do conditional `PutItem` với `ReturnValuesOnConditionCheckFailure='ALL_OLD'`, `0 RRU`). Ở tải `1M` events/tháng (`30%` duplicate), Improved tốn `2.4M WRUs` (`$1.50` write) so với Baseline `1.0M WRUs` (`$0.625` write), chưa kể storage.
   - Structured JSON + Powertools EMF làm dung lượng CloudWatch Logs tăng **`~2.31×`** (`1,667 B` vs `720 B/event`).
   - Ở quy mô nhỏ (`10K–100K`/tháng), **định phí CloudWatch Observability (`$5.30/tháng`)** chiếm tỷ trọng áp đảo.
   - **Giá trị kinh tế thực** của Idempotency nằm ở việc **tránh tổn thất nghiệp vụ do xử lý trùng** (trừ tiền hai lần, xuất kho trùng, hoàn tiền/đối soát thủ công), lớn hơn rất nhiều so với `$0.15–$1.46` biến phí tăng thêm trên `100K–1M` events.
2. **Các đề xuất tối ưu chi phí khả thi (chưa áp dụng vì ngoài phạm vi W4-03):**
   - Dùng **CloudWatch Logs Infrequent Access** (`$0.25/GB`, giảm `50%` phí ingestion) cho log chi tiết hoặc hạ mức log `INFO` theo sampling khi lên production.
   - Bật **CloudWatch Logs retention** ngắn (`7–14` ngày) và **giữ TTL `86400s`** cho bảng `Idempotency` để khống chế chi phí storage.
   - Thử nghiệm chuyển Lambda từ `x86_64` sang **`arm64` (Graviton2)** để giảm ~`20%` chi phí GB-second sau khi benchmark lại.
   - Chỉ gom **custom metrics thiết yếu** và giữ dimension cardinality thấp (đã tuân thủ `service=order-processing`).
   - Xem xét **SQS batching window** phù hợp khi tải lớn để giảm số lần empty receive và chi phí invocation (đánh đổi độ trễ E2E).
