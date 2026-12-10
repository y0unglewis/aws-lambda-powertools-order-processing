# Quy định bảo mật

Repository public. Kiểm tra diff, screenshots, templates và logs trước mỗi lần push.

## Không commit

- AWS access key, secret access key, session token, ~/.aws/credentials, Learner Lab credentials, private key, API token, .env thật.
- Dữ liệu khách hàng thật, PII, raw request bodies chứa secrets, URL chứa token, log/screenshot lộ credentials.
- Account ID/ARN đầy đủ, tên tài nguyên hoặc endpoint lab đang hoạt động nếu không cần công khai. Account ID không phải mật khẩu, nhưng hạn chế công bố.
- Dùng fixture giả lập và placeholders. Giữ bản bằng chứng gốc ở nơi riêng, không sửa số liệu khi làm bản che thông tin.

## Bảo mật AWS và ứng dụng

- Chỉ LabRole/LabInstanceProfile được cấp; không tạo IAM user/role hoặc sửa policy trường quản lý. Không tìm cách né giới hạn.
- API có kiểm soát truy cập phù hợp (ưu tiên AWS_IAM nếu quyền cho phép), throttling và thời gian demo giới hạn. Không công bố endpoint mở có thể bị lạm dụng. Nếu hạn chế quyền, ghi nhận và xin hướng xử lý.
- Validate JSON, kiểu dữ liệu, kích thước, quantity/price và orderId; không nhận lệnh tùy ý từ người gọi. Chế độ lỗi giả lập chỉ bật trong môi trường thí nghiệm có kiểm soát, không nhận flag gây lỗi từ API công khai.
- Dùng encryption at rest được dịch vụ hỗ trợ, TLS khi gọi API; không đưa secret/PII vào logs. Không dùng X-Ray.
- CI chỉ build/lint/test local, permissions tối thiểu; không lưu AWS credentials vào GitHub, không deploy tự động từ CI.

## Minh chứng và sự cố

Bản Console/CLI gốc phải có Account ID, Region, thời gian theo GVHD; lưu riêng để nộp. Bản công khai che thông tin định danh không cần thiết, credentials và endpoint; không thay đổi kết quả. Video cũng phải kiểm tra trước khi chia sẻ.

Nếu lộ credentials: ngừng sử dụng, báo chủ tài khoản/GVHD để thu hồi/đổi quyền; xóa khỏi commit mới không đủ vì lịch sử còn tồn tại. Xử lý lịch sử và bản sao sau khi vô hiệu hóa credentials; không tự force-push lịch sử chung.
