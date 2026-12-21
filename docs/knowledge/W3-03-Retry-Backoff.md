# W3-03 — Retry và Backoff

## Thiết kế thử nghiệm

Consumer Improved dùng cơ chế Lambda/SQS tự nhiên: nếu một record lỗi, handler ném lỗi chung an toàn; SQS có thể giao lại message sau visibility timeout. Lambda quản lý backoff và concurrency, còn redrive policy của SQS kiểm soát việc chuyển message không xử lý thành công sang DLQ. Không coi số lần nhận hay khoảng cách giữa các lần nhận là lịch cố định; cần đo thực tế.

Phân biệt:

- Retry SDK: AWS SDK có chính sách retry các lỗi API nhất định. Giữ nguyên cấu hình SDK hiện tại.
- Retry ứng dụng: code tự gọi lại một thao tác có giới hạn. Không thêm vòng lặp hoặc sleep trong Consumer cho kịch bản này để tránh retry lồng và timeout.
- Retry Lambda/SQS: giao lại message và backoff của event source mapping; dùng redrive policy với maxReceiveCount dự kiến 5. Đây là chức năng AWS, không phải Powertools.

## Lỗi có kiểm soát

- Mặc định `ORDER_TEST_FAULT_MODE=off`.
- `transient`: lỗi trước khi gọi Idempotency và repository tại hai lượt nhận đầu, dựa trên ApproximateReceiveCount; các lượt từ 3 trở đi đi theo nghiệp vụ bình thường. Đây là lỗi giả lập, không phải gián đoạn DynamoDB thật.
- `persistent`: cùng orderId mục tiêu, lỗi trước ghi ở mọi lượt. Dành cho W3-04; TC10–11 chưa được nghiệm thu ở W3-03.
- `ORDER_TEST_FAULT_ORDER_ID` chỉ khớp một ID dạng `W3dd-yyyyMMddHHmmss-FAULT` (d là chữ số). Không cho client nhận chế độ lỗi qua JSON, không ghi dữ liệu nhạy cảm vào log.
- Khi chưa bật partial batch ở W3-03, lỗi vẫn làm cả invocation thất bại; W3-05 sẽ thay đổi hành vi này. Thử nghiệm riêng với một message, queue cô lập, giữ nguyên cấu hình W2.
- Sau khi thử nghiệm xong, tắt chế độ lỗi, dừng mapping khi kết thúc phiên và kiểm tra message/tài nguyên còn lại. Không tự xóa bảng hoặc purge queue.

## TC09

Chạy unit test để chứng minh lỗi có kiểm soát không gọi repository và lượt sau đi tiếp. Kiểm thử AWS thật với một orderId mới, một SQS message; đối chiếu CloudWatch có FAILED ở lượt 1–2, SUCCESS ở lượt từ 3 trở đi, Orders có processingCount=1 và trạng thái PROCESSED. So sánh timestamp các lượt nhận, ghi rõ đây là khoảng thời gian quan sát chứ không phải thông số backoff được đảm bảo. Kiểm tra SQS/DLQ với số đếm gần đúng và lưu evidence. Script test: `scripts/test_retry_tc09.py` (mặc định chỉ đọc; cần `--apply` riêng để gửi một message).

Trạng thái ban đầu: code và thiết kế; AWS TC09 chưa được thực hiện cho đến khi có log thực tế.

> **Cập nhật thực nghiệm (19/12/2026):** TC09 đã thực nghiệm **PASS** trên AWS Learner Lab (`us-east-1`, Run ID `W303-20261219143135`, Git SHA `9760db8e630cdefc90ce4ffb9cbbe6f70229b745`, Consumer `CodeSHA256`: `0yyCRSdm1edPksQEsfdcONYpLbDaWJGxnHCuhb6ICO8=`): cùng một SQS message (`147fe43d-806b-4ae1-8804-a5bb0b1a0aa4`) thất bại ở lượt 1–2 và thành công ở lượt 3 với khoảng cách quan sát `59,427s` và `60,612s`, `processingCount = 1`, `totalAmount = 300000`, `status = PROCESSED` ([W3-03-TC09_logs.txt](../../evidence/week-03/W3-03/W3-03-TC09_logs.txt), [W3-03-final-verification_logs.txt](../../evidence/week-03/W3-03/W3-03-final-verification_logs.txt)).

## Tham khảo

- [Lambda/SQS error handling](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-errorhandling.html)
- [SQS event source configuration](https://docs.aws.amazon.com/lambda/latest/dg/services-sqs-configure.html)
