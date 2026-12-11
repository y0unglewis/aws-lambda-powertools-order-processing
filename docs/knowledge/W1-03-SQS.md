# W1-03 — Amazon SQS

## Kiến thức

SQS giúp producer và consumer giao tiếp bất đồng bộ. Standard Queue hỗ trợ at-least-once delivery, có thể giao trùng và không đảm bảo thứ tự tuyệt đối. FIFO giữ thứ tự trong message group và có deduplication, nhưng vẫn cần bảo vệ nghiệp vụ. Khi message được nhận, Visibility Timeout tạm ẩn message; chưa xóa ngay. Nếu xử lý thành công, Lambda service xóa message. Khi lỗi và timeout hết hạn, message có thể được giao lại.

Retry là thử lại; backoff giảm nhịp thử lại hoặc tải. Không mặc định lịch retry cố định. SQS redrive policy đưa message thất bại kéo dài vào DLQ theo số lần nhận được cấu hình. Chỉ redrive sau khi kiểm tra nguyên nhân và được phép.

## Áp dụng

Producer gửi đơn hàng vào Standard Queue. Baseline và Improved đều có retry và DLQ; Improved bật `ReportBatchItemFailures` và trả messageId của record lỗi. Với 5 record và 1 record lỗi, baseline báo lỗi cả batch có thể giao lại cả 5; partial response hợp lệ chỉ báo record lỗi. Timeout hoặc lỗi toàn function vẫn có thể làm cả batch được giao lại. Khuyến nghị Visibility Timeout >= 6 lần Lambda timeout cộng batch window; ví dụ 10 giây và window 0 thì 60 giây. maxReceiveCount dự kiến 5.

## Tham khảo

- https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html
- https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html
- https://docs.aws.amazon.com/AWSSimpleQueueService/latest/SQSDeveloperGuide/sqs-visibility-timeout.html
