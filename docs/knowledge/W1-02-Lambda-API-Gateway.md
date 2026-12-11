# W1-02 — Lambda, API Gateway và Serverless

## Kiến thức

Serverless không có nghĩa là không có máy chủ. AWS quản lý hạ tầng thực thi, lập trình viên tập trung vào code và cấu hình. Lambda thực thi function khi được gọi; runtime là môi trường chạy, handler là điểm vào, event chứa dữ liệu, context chứa thông tin phiên thực thi, timeout giới hạn thời gian và execution role cấp quyền truy cập. API Gateway định tuyến HTTP request đến backend, có thể cấu hình xác thực và throttling. Lambda đọc SQS qua event source mapping.

## Áp dụng

API Gateway gọi Lambda API đồng bộ. Producer kiểm tra dữ liệu và gửi message vào SQS. Khi gửi thành công, trả HTTP 202 Accepted; consumer xử lý bất đồng bộ. 202 không phải xác nhận đã ghi DynamoDB. GET theo orderId truy vấn bản ghi đã xử lý; 404 có thể do chưa xử lý hoặc không tồn tại. GET /health xác nhận handler có phản hồi.

## Cần nhớ khi vấn đáp

Phân biệt trigger và event; Lambda và API Gateway; gọi function đồng bộ và quy trình nghiệp vụ bất đồng bộ. Không khẳng định Serverless không có server.

## Tham khảo

- https://docs.aws.amazon.com/lambda/latest/dg/concepts-basics.html
- https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-integrations-lambda.html
