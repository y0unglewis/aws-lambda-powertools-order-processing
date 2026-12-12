# Quy định đóng góp

Áp dụng cho mọi thay đổi của dự án. Đọc TASK_BREAKDOWN trước khi chọn nhiệm vụ và tự kiểm tra thay đổi trước khi tạo PR.

## Quy trình Git

- main: bản ổn định để báo cáo/demo.
- develop: nhánh tích hợp, tạo sau khi PR khởi tạo được duyệt.
- feature/<task-id>-<name>, fix/<task-id>-<name>, docs/<task-id>-<name>, test/<task-id>-<name>, chore/<task-id>-<name>: tách từ develop.
- Ngoại lệ duy nhất cho PR tài liệu khởi tạo: tách từ main khi develop chưa có. Sau đó không push trực tiếp main/develop; PR nhánh task vào develop, PR develop vào main khi release.
- Tự kiểm tra thay đổi theo danh sách kiểm tra; không giả mạo thông tin người duyệt. Quy ước này không đồng nghĩa branch protection đã bật.

```bash
git switch develop
git pull --ff-only origin develop
git switch -c feature/w2-04-order-api
# sửa code, chạy kiểm thử, xem git diff
git add <changed-files>
git commit -m "feat: implement order submission API"
git push -u origin feature/w2-04-order-api
```

Tạo PR, ghi task ID, phạm vi, kết quả kiểm thử, AI-assisted work và AWS impact. Không merge khi test lỗi hoặc chưa xử lý conflict; nếu kiểm thử AWS chưa thể chạy phải ghi BLOCKED, không báo đạt.

## Mã nguồn và commit

- Prefix: feat, fix, docs, test, refactor, chore. Commit nhỏ, tập trung vào một thay đổi.
- TypeScript strict, định dạng nhất quán, tên hàm/biến/lớp bằng tiếng Anh; tài liệu và chú thích bằng tiếng Việt, không dùng any tùy tiện; không thêm package nếu chưa cần. Giữ package-lock.json.
- Cấu hình theo environment variables, cung cấp ví dụ không có secrets. Tách logic nghiệp vụ khỏi SDK để unit test dễ.
- Không commit node_modules, dist, coverage, credentials hoặc artifact lớn; chỉ commit log/ảnh minh chứng cần thiết, nguyên bản và không chứa bí mật. Thêm .gitignore trước khi khởi tạo source.
- Test logic thay đổi, failure scenarios và tính tương thích API; IaC kiểm tra tài nguyên IAM bị cấm, tags, region và chi phí.
- Baseline và improved có commit/tag riêng, không force-push hoặc sửa tag đã dùng cho báo cáo. PR review không đồng nghĩa quyền deploy.

## Điều kiện hoàn thành

Acceptance criteria đạt; diff được review; test thật có minh chứng hoặc ghi rõ chưa chạy; docs, worklog và phần AI hỗ trợ được cập nhật; không còn lỗi/blocker ảnh hưởng task. Chỉ maintainer xác nhận merge và nghiệm thu.
