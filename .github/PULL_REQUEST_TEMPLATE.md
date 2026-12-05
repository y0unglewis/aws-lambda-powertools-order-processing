## Mục tiêu

Task ID / issue (nếu có):

## Thay đổi

- 

## Kiểm thử

Lệnh, kết quả thực tế, environment (local/AWS), Git SHA và evidence. Nếu chưa chạy, ghi NOT RUN/BLOCKED và lý do; không tự đánh PASS.

## AWS impact

Region, tài nguyên bị ảnh hưởng, quyền cần, chi phí dự kiến, approval và cleanup. Ghi N/A nếu chỉ sửa docs/local.

## AI-assisted

Phần AI hỗ trợ và cách sinh viên tự kiểm tra/chỉnh sửa:

## Checklist

- [ ] Đúng scope task, tự review diff; không ghi đè việc của người khác.
- [ ] Không credentials, PII, raw logs hoặc thông tin lab nhạy cảm.
- [ ] Lint/build/typecheck/unit tests liên quan đã chạy hoặc ghi rõ lý do chưa áp dụng.
- [ ] Nếu đổi IaC: không tạo IAM user/role, đúng region, tags, không X-Ray.
- [ ] Nếu đổi logic reliability: kiểm tra duplicate, failure/retry, partial batch liên quan; không nuốt lỗi.
- [ ] Nếu thao tác AWS: đã được phép, có evidence thật, chi phí/cleanup được ghi.
- [ ] Baseline và kết quả đối chứng không bị ghi đè; docs/worklog cập nhật nếu cần.
- [ ] Sinh viên có thể giải thích code/cấu hình thay đổi.
