# W1-04 — DynamoDB và CloudWatch

## Kiến thức

DynamoDB là cơ sở dữ liệu NoSQL được quản lý. Item là bản ghi, Attribute là thuộc tính. Primary Key có thể gồm Partition Key hoặc Partition Key + Sort Key; trường hợp khóa ghép thì cặp giá trị phải duy nhất. GetItem đọc theo khóa chính đầy đủ; Query dùng giá trị Partition Key và có thể thêm điều kiện Sort Key; Scan duyệt dữ liệu rồi lọc, có thể tốn nhiều lượt đọc. PutItem có thể thay thế bản ghi cùng khóa.

## Áp dụng

Orders dùng `orderId` làm Partition Key. Idempotency là bảng riêng để lưu trạng thái xử lý; TTL không thay thế bảo vệ dữ liệu nghiệp vụ. Improved dùng điều kiện `attribute_not_exists(orderId)` để ngăn ghi đè; khi điều kiện thất bại cần đọc và so sánh fingerprint để nhận diện trùng hoặc conflict.

CloudWatch Logs ghi chi tiết thực thi; Metrics cung cấp chỉ số như Invocations, Errors, Duration, Throttles. Một invocation có thể xử lý nhiều message. Custom Metrics dùng đo nghiệp vụ: số đơn thành công, trùng, lỗi và lượt retry. Không dùng orderId làm dimension có cardinality cao; đặt trong log có cấu trúc.

## Tham khảo

- https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/HowItWorks.CoreComponents.html
- https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html
- https://docs.aws.amazon.com/lambda/latest/dg/monitoring-metrics.html
