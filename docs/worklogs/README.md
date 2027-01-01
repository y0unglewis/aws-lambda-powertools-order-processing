# Nhật ký công việc — Giai đoạn 1

Nguồn chính thức cho số giờ sinh viên: nhật ký tuần đã xác nhận. Issue theo dõi task và minh chứng; Projects chỉ hiển thị trạng thái; không cộng thời gian từ nhiều nơi để tránh trùng.

## Cách ghi mỗi phiên

Tính thời gian thực tế dành cho nghiên cứu, thảo luận với AI, soạn và điều chỉnh yêu cầu, đọc hiểu, rà soát, kiểm thử, sửa mã, nghiệm thu và hợp nhất PR. Chỉ loại trừ thời gian AI tự thực thi khi không trực tiếp tham gia và thời gian nghỉ. Không tính trùng, không lấy thời gian CI/commit làm giờ công; chỉ cộng số phút đã xác nhận.

1. Xác định task ID và GitHub Issue; ghi ngày thực tế, UTC+7, số phút thực sự làm (trừ nghỉ và thời gian AI chạy độc lập), nội dung, dịch vụ/tài nguyên AWS, lỗi/cách xử lý nếu có, evidence (PR/commit hoặc minh chứng).
2. Nếu thiếu thời gian hoặc ngày/tuần chính thức, ghi ngay vào PENDING.md, không cộng giờ. Khi sinh viên xác nhận, chuyển đúng một lần vào file weekly và đánh dấu pending đã chuyển.
3. Mỗi phiên có ID duy nhất. Với phiên liên nhiệm vụ chưa có phân bổ thực tế, ghi các mã task khác nhau cách nhau bằng dấu phẩy trong cùng một ô. Script tính phiên một lần và đưa số phút vào nhóm `MULTI-TASK`. Khi có số phút thực tế theo từng task, có thể ghi riêng từng phần với mã phiên duy nhất, bảo đảm tổng phút không đổi.
4. Ghi vào bảng Phiên làm việc của file đúng tuần thực tế, rồi chạy từ repo root:

```bash
python scripts/summarize_worklogs.py --write
python scripts/summarize_worklogs.py --check
python -m unittest discover -s tests -p "test_summarize_worklogs.py"
```

Windows có thể dùng py thay python. Script dùng Python 3 standard library, không cần AWS, không cài package. Mỗi tuần cần >=480 phút/sinh viên; không bù tuần thiếu bằng tuần khác. Lịch báo cáo và khoảng ngày quy ước tại [REPORT_SCHEDULE.md](../REPORT_SCHEDULE.md). Script kiểm tra định dạng, mã nhiệm vụ, mã phiên trùng, số phút và ngày hợp lệ; chưa tự kiểm tra ngày thuộc khoảng tuần, cần đối chiếu khi ghi. Số phút là số thực tế, không lấy estimate.

5. Cập nhật Issue bằng bình luận ngắn bằng tiếng Việt (mã phiên, phút đã xác nhận hoặc pending, evidence, tình trạng); chỉ đóng khi acceptance criteria thực sự đạt. Khi thay đổi worklog, dùng nhánh docs/task và PR theo CONTRIBUTING; không tự merge nếu chưa được phép.
6. Cuối tuần review tổng, khai báo AI đã duyệt, minh chứng AWS, chi phí, dọn dẹp và vướng mắc. Lưu evidence gốc có Account ID, Region, ngày giờ; ảnh không crop/chỉnh sửa; repo public không chứa secrets/PII ngoài thông tin được phép. Cuối kỳ tổng hợp theo Appendix A.

Ví dụ cú pháp (không phải dữ liệu thật, không copy vào weekly log):
`| w01-login-001 | 2026-12-07 | W1-02 | 45 | Đọc Lambda và ghi notes | docs note / commit | `

## Quy tắc ghi nhận trong chat

Khi sinh viên báo đã làm, assistant cần nhận diện task, ghi phần công việc/evidence ngay vào log hoặc pending, hỏi đúng phần giờ/ngày còn thiếu khi cần. Không đợi hết tuần mới ghi. Mỗi lần làm tiếp, đọc log gần nhất để tránh trùng; không suy ra giờ từ commit timestamps hoặc AI execution. Không tuyên bố đã ghi GitHub nếu chưa xác minh thay đổi. Nếu chat không có quyền GitHub, cung cấp dòng log để sinh viên cập nhật. Không có cơ chế theo dõi hoạt động ngoài chat tự động.

## GitHub Projects (thiết lập tài khoản)

Tạo Board ở [GitHub Projects](https://github.com/users/y0unglewis/projects), tên AWS Lambda Powertools – Phase 1, đặt private nếu muốn giữ thông tin quản lý nội bộ. Thêm 35 Issues #2–#33 và #42–#44 (lọc repo), status Todo/In Progress/Blocked/In Review/Done; fields Week (single select), Priority (single select), Estimated Hours (number), Actual Hours (number), Start/End Date (date). Assignees, Milestone, Labels lấy từ Issue. Actual Hours chỉ nhập tổng giờ đã xác nhận của task; đối chiếu nhật ký tuần để tránh tính trùng. Bật auto-add filter repo: chính xác repository này nếu muốn. Project thuộc tài khoản, không tạo bằng GitHub Actions repository token.

## Các mốc tiến độ

Bốn mốc tiến độ tương ứng với hạn báo cáo tuần 11/12, 18/12, 25/12/2026 và 01/01/2027. Để đồng bộ bốn mốc hiện có, chạy workflow cập nhật mốc tiến độ và kiểm tra nhật ký hoặc dùng gh CLI đã đăng nhập với quyền issues write. Nếu thiếu mốc, kiểm tra thủ công trước khi chạy:
`python scripts/setup_milestones.py`. Script chỉ thao tác metadata của repo này, không tạo AWS resources.

## Quy ước khi tổng hợp nhiều lượt trong tuần

Chỉ dùng tổng số phút sinh viên xác nhận. Nếu không có phân rã chính xác theo ngày, ghi mốc kết thúc/ghi nhận trong tuần vào cột Ngày và giải thích trong nhật ký; không giả định toàn bộ thời lượng diễn ra trong ngày đó. Thời gian chuẩn bị báo cáo được ghi riêng dưới mã W1-01 nếu chưa có mã độc lập, không cộng trùng. Khi sinh viên yêu cầu tự push, chuẩn bị bản nháp local và không ghi GitHub tự động.
