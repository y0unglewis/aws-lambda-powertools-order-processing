# Worklogs — Phase 1

Nguồn chính thức cho số giờ sinh viên: weekly worklog đã xác nhận. Issue theo dõi task và minh chứng; Projects chỉ hiển thị trạng thái; không cộng thời gian từ nhiều nơi để tránh trùng.

## Cách ghi mỗi phiên

1. Xác định task ID và GitHub Issue; ghi ngày thực tế, UTC+7, số phút thực sự làm (trừ nghỉ và thời gian AI chạy độc lập), nội dung, evidence (PR/commit/notes hoặc tham chiếu minh chứng lưu riêng).
2. Nếu thiếu thời gian hoặc ngày/tuần chính thức, ghi ngay vào PENDING.md, không cộng giờ. Khi sinh viên xác nhận, chuyển đúng một lần vào file weekly và đánh dấu pending đã chuyển.
3. Mỗi phiên có ID duy nhất. Nếu nhiều task, chia phút thực tế, không tính trùng. Mỗi người ghi riêng, kể cả khi làm cùng nhau.
4. Ghi vào bảng Sessions của file đúng tuần thực tế, rồi chạy từ repo root:

```bash
python scripts/summarize_worklogs.py --write
python scripts/summarize_worklogs.py --check
python -m unittest discover -s tests -p "test_summarize_worklogs.py"
```

Windows có thể dùng py thay python. Script dùng Python 3 standard library, không cần AWS, không cài package. Mỗi tuần cần >=480 phút/sinh viên; không bù tuần thiếu bằng tuần khác. Ngày bắt đầu chính thức chưa xác nhận: cập nhật khoảng ngày từng file trước khi phân tuần. Script kiểm tra format, task ID, session ID trùng, phút và ngày hợp lệ; không xác minh ngày thuộc tuần khi chưa có lịch xác nhận, sinh viên/agent phải kiểm tra. Số phút là số thực tế, không lấy estimate.

5. Cập nhật Issue bằng comment ngắn (session ID, phút đã xác nhận hoặc pending, evidence, tình trạng); chỉ đóng khi acceptance criteria thực sự đạt. Khi thay đổi worklog, dùng nhánh docs/task và PR theo CONTRIBUTING; không tự merge nếu chưa được phép.
6. Cuối tuần review tổng, AI-assisted disclosure, AWS evidence, chi phí/cleanup, blockers. Giữ evidence gốc riêng; repo public không chứa secrets/PII.

Ví dụ cú pháp (không phải dữ liệu thật, không copy vào weekly log):
`| w01-login-001 | 2026-12-07 | W1-02 | 45 | Đọc Lambda và ghi notes | docs note / commit | `

## Quy tắc ghi nhận trong chat

Khi sinh viên báo đã làm, assistant cần nhận diện task, ghi phần công việc/evidence ngay vào log hoặc pending, hỏi đúng phần giờ/ngày còn thiếu khi cần. Không đợi hết tuần mới ghi. Mỗi lần làm tiếp, đọc log gần nhất để tránh trùng; không suy ra giờ từ commit timestamps hoặc AI execution. Không tuyên bố đã ghi GitHub nếu chưa xác minh thay đổi. Nếu chat không có quyền GitHub, cung cấp dòng log để sinh viên cập nhật. Không có cơ chế theo dõi hoạt động ngoài chat tự động.

## GitHub Projects (thiết lập tài khoản)

Tạo Board ở [GitHub Projects](https://github.com/users/y0unglewis/projects), tên AWS Lambda Powertools – Phase 1, đặt private nếu muốn giữ thông tin quản lý nội bộ. Thêm 32 Issues #2–#33 (lọc repo), status Todo/In Progress/Blocked/In Review/Done; fields Week (single select), Priority (single select), Estimated Hours (number), Actual Hours (number), Start/End Date (date). Assignees, Milestone, Labels lấy từ Issue. Actual Hours chỉ nhập tổng giờ đã xác nhận của task; nếu hai người cùng làm vẫn phân riêng trong worklogs. Bật auto-add filter repo: chính xác repository này nếu muốn. Project thuộc tài khoản, không tạo bằng GitHub Actions repository token.

## Milestones

Bốn milestones tương ứng roadmap, chưa đặt due dates vì chưa có lịch GVHD. Nếu chưa được tạo, chạy workflow Initialize project milestones and verify worklogs hoặc dùng gh CLI đã đăng nhập với quyền issues write:
`python scripts/setup_milestones.py`. Script chỉ thao tác metadata của repo này, không tạo AWS resources.
