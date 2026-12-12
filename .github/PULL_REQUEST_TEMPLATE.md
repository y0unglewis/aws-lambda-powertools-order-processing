## Mục tiêu

Task ID / issue (nếu có):

## Thay đổi

- 

## Kiểm thử

Lệnh, kết quả thực tế, environment (local/AWS), Git SHA và evidence. Nếu chưa chạy, ghi NOT RUN/BLOCKED và lý do; không tự đánh PASS.

## Ảnh hưởng đến AWS

Region, tài nguyên bị ảnh hưởng, quyền cần, chi phí dự kiến, approval và cleanup. Ghi N/A nếu chỉ sửa docs/local.

## Sử dụng AI

Nội dung AI hỗ trợ và trạng thái duyệt khai báo. Không đăng prompt hoặc phần sinh viên tự chỉnh sửa chưa được duyệt.

## Danh sách kiểm tra

- [ ] Đúng scope task, tự review diff; không ghi đè thay đổi chưa được kiểm tra.
- [ ] Không credentials, PII hoặc thông tin lab nhạy cảm; chỉ dùng log/ảnh gốc an toàn theo yêu cầu GVHD.
- [ ] Lint/build/typecheck/unit tests liên quan đã chạy hoặc ghi rõ lý do chưa áp dụng.
- [ ] Nếu đổi IaC: không tạo IAM user/role, đúng region, tags, không X-Ray.
- [ ] Nếu đổi logic reliability: kiểm tra duplicate, failure/retry, partial batch liên quan; không nuốt lỗi.
- [ ] Nếu thao tác AWS: đã được phép, evidence gốc có Account ID/Region/ngày giờ, chi phí/cleanup được ghi; không crop/chỉnh sửa ảnh.
- [ ] Baseline và kết quả đối chứng không bị ghi đè; docs/worklog cập nhật nếu cần.
- [ ] Sinh viên có thể giải thích code/cấu hình thay đổi.
