# Quy định bảo mật

Repository public. Kiểm tra diff, screenshots, templates và logs trước mỗi lần push.

## Không commit

- AWS access key, secret access key, session token, ~/.aws/credentials, Learner Lab credentials, private key, API token, .env thật.
- Dữ liệu khách hàng thật, PII, raw request bodies chứa secrets, URL chứa token, log/screenshot lộ credentials.
- ARN đầy đủ, tên tài nguyên hoặc endpoint lab đang hoạt động nếu không cần công khai. Account ID được phép xuất hiện trong minh chứng gốc theo yêu cầu GVHD; không phải mật khẩu.
- Dùng fixture giả lập và placeholders. Chọn ảnh/log gốc không chứa bí mật trước khi công khai; không sửa ảnh hoặc số liệu để làm minh chứng nộp.

## Bảo mật AWS và ứng dụng

- Chỉ LabRole/LabInstanceProfile được cấp; không tạo IAM user/role hoặc sửa policy trường quản lý. Không tìm cách né giới hạn.
- API có kiểm soát truy cập phù hợp (ưu tiên AWS_IAM nếu quyền cho phép), throttling và thời gian demo giới hạn. Không công bố endpoint mở có thể bị lạm dụng. Nếu hạn chế quyền, ghi nhận và xin hướng xử lý.
- Validate JSON, kiểu dữ liệu, kích thước, quantity/price và orderId; không nhận lệnh tùy ý từ người gọi. Chế độ lỗi giả lập chỉ bật trong môi trường thí nghiệm có kiểm soát, không nhận flag gây lỗi từ API công khai.
- Dùng encryption at rest được dịch vụ hỗ trợ, TLS khi gọi API; không đưa secret/PII vào logs. Không dùng X-Ray.
- CI chỉ build/lint/test local, permissions tối thiểu; không lưu AWS credentials vào GitHub, không deploy tự động từ CI.

## Minh chứng và sự cố

Minh chứng Console/CLI phải có Account ID, Region, ngày giờ và kết quả theo GVHD; ảnh gốc không crop/chỉnh sửa. Nếu ảnh/log gốc có credentials hoặc PII không cần thiết, không push; thu thập lại minh chứng an toàn hoặc trao đổi GVHD về kênh nộp riêng. Video cũng phải kiểm tra trước khi chia sẻ.

Nếu lộ credentials: ngừng sử dụng, báo chủ tài khoản/GVHD để thu hồi/đổi quyền; xóa khỏi commit mới không đủ vì lịch sử còn tồn tại. Xử lý lịch sử và bản sao sau khi vô hiệu hóa credentials; không tự force-push lịch sử chung.
