# W1-07 — Thiết kế kiến trúc hệ thống

- Issue: #8
- Trạng thái: Hoàn thành thiết kế tuần 1.
- Phạm vi: Thiết kế kiến trúc hệ thống; chưa phải sơ đồ as-built. Sơ đồ AWS Icons PNG/PDF chính thức (đối chiếu triển khai thực tế trên AWS Learner Lab) đã hoàn thiện tại [W4-08-Architecture-Diagrams.md](W4-08-Architecture-Diagrams.md) ([Baseline `.drawio`](baseline-architecture.drawio) / [`.png`](baseline-architecture.png) / [`.pdf`](baseline-architecture.pdf); [Improved `.drawio`](improved-architecture.drawio) / [`.png`](improved-architecture.png) / [`.pdf`](improved-architecture.pdf) — Issue [#44](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/44)).

## 1. Mục tiêu

So sánh phiên bản cơ sở với phiên bản cải tiến dùng AWS Lambda Powertools trong xử lý đơn hàng giả lập, tập trung vào idempotency, retry/backoff, DLQ, partial batch failure, structured logging và metrics. Không thanh toán hoặc giao hàng thật, không dùng X-Ray.

## 2. Kiến trúc

```mermaid
flowchart TD
    Client[Client] --> API[API Gateway HTTP API]
    API -->|POST /orders| Producer[Lambda Producer]
    API -->|"GET /orders/{orderId}, GET /health"| Reader[Lambda truy vấn]
    Producer --> Queue[SQS Standard]
    Queue --> Consumer[Lambda Consumer]
    Queue -->|Vượt ngưỡng nhận lại| DLQ[SQS DLQ]
    Consumer --> Orders[DynamoDB Orders]
    Consumer --> Idem[DynamoDB Idempotency - bản cải tiến]
    Reader --> Orders
    Producer -. logs .-> CW[CloudWatch]
    Consumer -. logs và metrics .-> CW
    Reader -. logs .-> CW
```

Lambda truy vấn là một chức năng logic; có thể dùng chung Lambda API với producer để giảm tài nguyên. Dùng Node.js 22.x, TypeScript, AWS SDK v3. Client dùng curl/Postman; không yêu cầu giao diện web trong phạm vi thiết kế hiện tại. Dashboard demo là tùy chọn sau khi hoàn thành chức năng chính, không nằm trong nghiệm thu tuần 1. Dự kiến đặt các Lambda, queue và bảng cùng region được Learner Lab cho phép; quyền triển khai cụ thể chưa được xác minh. API chỉ dùng trong demo được kiểm soát, không đưa dữ liệu thật hoặc công khai endpoint thử nghiệm không bảo vệ. Phương thức xác thực cụ thể phải được xác định theo quyền Learner Lab trước khi triển khai; chưa xác nhận khả năng cấu hình.

## 3. API Contract

### POST /orders

```json
{"orderId":"ORD-001","productId":"PROD-001","quantity":2,"unitPrice":150000}
```

- orderId, productId: chuỗi không rỗng, giới hạn 64 ký tự, chữ/số/gạch ngang; quantity: số nguyên 1–100; unitPrice: số nguyên VND từ 0 đến 10000000. Tổng tiền tính phía server, không tin total từ client. Không chấp nhận trường ngoài contract.
- 202: SQS SendMessage thành công; body `{"orderId":"ORD-001","status":"ACCEPTED"}`. Không đồng nghĩa đã xử lý, kể cả khi gửi trùng.
- 400: JSON/input không hợp lệ. 503: không thể xác nhận gửi message thành công; client có thể gửi lại cùng orderId. Không cam kết request trước chưa đến queue.
- Payload conflict được phát hiện ở consumer (bất đồng bộ); POST không cam kết trả 409. Không sửa dữ liệu của đơn đã xử lý.

### GET /orders/{orderId}

- 200: trả orderId, productId, quantity, unitPrice, totalAmount, status PROCESSED, processedAt từ bảng Orders.
- 404: chưa có bản ghi xử lý (có thể chưa được consumer xử lý hoặc chưa tồn tại); không đồng nghĩa đơn hàng thất bại. Có thể dùng consistent read để giảm nhiễu khi demo.
- 400: orderId không hợp lệ; 503: lỗi truy vấn tạm thời.

### GET /health

- 200: `{"status":"OK"}` xác nhận handler phản hồi; không tuyên bố mọi dependency khỏe mạnh.

## 4. SQS event contract

```json
{"schemaVersion":1,"orderId":"ORD-001","productId":"PROD-001","quantity":2,"unitPrice":150000,"submittedAt":"2026-12-10T00:00:00Z"}
```

submittedAt do producer tạo; không dùng trong fingerprint nội dung. Consumer kiểm tra lại schema. SQS messageId phục vụ correlation/partial batch response, không dùng làm khóa idempotency nghiệp vụ.

## 5. DynamoDB

| Bảng logic | Partition key | Thuộc tính chính |
|---|---|---|
| Orders | orderId (String) | productId, quantity, unitPrice, totalAmount, payloadFingerprint, status, processedAt, processingCount (chỉ dùng đánh giá baseline) |
| Idempotency | id (String, theo cấu hình Powertools) | trạng thái, thời điểm hết hạn, kết quả, thông tin xác thực payload theo thư viện |

Không cần sort key/GSI cho truy vấn hiện tại. TTL của bản ghi idempotency không thay thế bảo vệ nghiệp vụ lâu dài ở Orders. fingerprint tính từ tập trường nghiệp vụ theo thứ tự cố định (orderId, productId, quantity, unitPrice), không gồm timestamps hoặc SQS messageId.

## 6. So sánh baseline và improved

- Baseline: cấu hình DLQ và retry mặc định tương đương về các thông số đối chứng; cùng bộ input, cấu hình hàng đợi và điều kiện thử nghiệm; dùng tài nguyên riêng cho từng phiên bản hoặc reset có kiểm soát giữa các lượt thử. Ghi nhận số lần side effect giả lập thông qua processingCount (tăng nguyên tử mỗi lần ghi nghiệp vụ thành công, tránh mất số đếm do ghi đồng thời). Không dùng số Item đơn thuần để đo ghi lặp; đối chiếu processingCount với kết quả ghi thành công của improved (mỗi đơn hợp lệ tối đa một lần ghi tạo mới trong kịch bản kiểm thử). Chưa dùng Powertools idempotency, chưa bật partial batch response; SQS/Lambda vẫn có retry tự nhiên. Không có side effect thật.
- Improved: dùng Powertools Idempotency theo từng record, key dựa orderId, kiểm tra payload nghiệp vụ. Ghi Orders bằng conditional write `attribute_not_exists(orderId)`. Nếu đã tồn tại, đọc và so fingerprint: trùng nội dung thì trả thành công an toàn; khác nội dung thì ghi lỗi conflict và không ghi đè. Cần xử lý race/concurrent và crash sau khi ghi Orders nhưng trước khi hoàn tất idempotency record. Không tuyên bố exactly-once.
- Lỗi tạm thời: báo lỗi để SQS/Lambda thử lại, retry hữu hạn; không lồng các vòng retry tùy tiện.
- Lỗi kéo dài / payload sai / conflict: không thay đổi Orders; ghi lỗi có cấu trúc và để message không xử lý thành công đi đến DLQ theo redrive policy. Không tự redrive trong tuần 1.
- Improved bật ReportBatchItemFailures và trả messageId của record lỗi; record thành công không bị thử lại chỉ vì record khác lỗi. Không giả định backoff giống baseline khi bật partial batch. Đo riêng retry/backoff từ các lần nhận và log; không gán một lịch retry cố định. Nếu function ném lỗi toàn batch hoặc timeout trước khi trả phản hồi hợp lệ, toàn batch có thể được giao lại.
- Logger: orderId/messageId, errorType, outcome; không log credential/PII. Metrics: Processed, Duplicate, Conflict, Failed; không dùng orderId làm dimension.

## 7. Cấu hình dự kiến (chưa triển khai)

| Cấu hình | Giá trị đề xuất |
|---|---|
| Runtime | nodejs22.x |
| Consumer timeout | 10 giây |
| Batch size | 5 |
| Batch window | 0 giây |
| Visibility timeout | 60 giây (ít nhất 6 lần function timeout, cộng batch window nếu dùng) |
| maxReceiveCount | 5 |
| Orders billing | PAY_PER_REQUEST nếu lab cho phép |
| Idempotency TTL | 24 giờ (đề xuất để demo, điều chỉnh theo kịch bản) |

Các giá trị trên là lựa chọn thiết kế, chưa được xác nhận tại Learner Lab. Không tạo tài nguyên trong task này.

## 8. Dữ liệu kiểm thử giả lập

| Mã | Tình huống | Kỳ vọng bản cải tiến |
|---|---|---|
| F01 | Đơn ORD-001 hợp lệ | Một bản ghi PROCESSED |
| F02 | Gửi lại F01 | Không lặp side effect |
| F03 | ORD-001, quantity thay đổi | Conflict, không ghi đè |
| F04 | quantity = 0 | API 400; message sai schema nếu bơm trực tiếp thì báo lỗi |
| F05 | Lỗi tạm thời do test harness | Có thể thành công sau retry, không lặp side effect |
| F06 | Lỗi kéo dài do test harness | Đi DLQ sau số lần nhận quy định |
| F07 | Batch chứa record tốt và lỗi | Chỉ record lỗi được thử lại trong improved |
| F08 | Crash sau ghi Orders | Retry cùng payload không ghi side effect lần nữa |
| F09 | Hai message cùng orderId chạy đồng thời | Một lần ghi nghiệp vụ hợp lệ |

Bổ sung F10: toàn bộ batch lỗi; F11: function timeout trước khi trả partial batch response. Kỳ vọng: không báo thành công giả, các record chưa được xác nhận có thể được giao lại; bản improved vẫn bảo vệ ghi nghiệp vụ khi xử lý lại.

Dữ liệu đầu vào cụ thể: [fixtures-week-01.json](fixtures-week-01.json). Fixture F05–F11 cần test harness hoặc mô phỏng được thiết kế ở tuần sau; không dùng cờ lỗi công khai trên API. Đây là dữ liệu/kỳ vọng, không phải kết quả kiểm thử.


## 9. Nguồn tham khảo AWS

- https://docs.aws.amazon.com/lambda/latest/dg/lambda-nodejs.html
- https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-integrations-lambda.html
- https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html
- https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html
- https://docs.aws.amazon.com/powertools/typescript/latest/features/idempotency/
- https://docs.aws.amazon.com/powertools/typescript/latest/features/batch/
