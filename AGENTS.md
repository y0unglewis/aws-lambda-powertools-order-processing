# AGENTS.md — Quy tắc dành cho AI hỗ trợ lập trình

Áp dụng toàn repository. Trước mỗi task, đọc README, CONTRIBUTING, SECURITY, docs/PROJECT_REQUIREMENTS.md, docs/AWS_LAB_RULES.md và docs/TASK_BREAKDOWN.md. Yêu cầu GVHD được ưu tiên hơn lựa chọn nội bộ.

## Quyền hạn

- Chỉ làm task đã giao. Kiểm tra branch, trạng thái file, dependency và PR đang mở; không ghi đè các thay đổi chưa được kiểm tra.
- Không tự mở rộng scope, đổi kiến trúc, runtime, dependencies chính, cấu hình quyền hoặc repo settings khi chưa được chấp thuận.
- Không tự push main/develop, merge PR, force-push, xóa branch hoặc tạo issue ngoài yêu cầu. Dùng nhánh riêng khi được phép.
- Không tự sử dụng credentials, deploy, redrive, chạy load test AWS, sửa/xóa tài nguyên hoặc phát sinh chi phí nếu chưa được chỉ định cụ thể. Kiểm tra account, region, phạm vi tài nguyên và chi phí trước mỗi thao tác thật.
- Không tạo IAM user/role, không sửa LabRole/LabInstanceProfile, không tìm cách vượt quyền; báo lỗi quyền và blocker.
- Không dùng X-Ray, không bổ sung dịch vụ ngoài danh sách đề tài khi chưa được GVHD đồng ý.

## Quy tắc viết mã nguồn

- Tài liệu Markdown, nội dung Issue/PR, bình luận GitHub, chú thích trong mã nguồn và mô tả kiểm thử sử dụng tiếng Việt rõ ràng, phù hợp môi trường học tập. Giữ nguyên tên dịch vụ AWS, thuật ngữ kỹ thuật cần thiết, lệnh và định dạng dữ liệu.
- Đặt tên hàm, biến, lớp, kiểu dữ liệu, hằng số, module và tên tệp mã nguồn bằng tiếng Anh có nghĩa; dùng camelCase cho hàm/biến, PascalCase cho lớp/kiểu, UPPER_SNAKE_CASE cho hằng số phù hợp. Không Việt hóa tên API hoặc định danh của thư viện.

- TypeScript strict, tên hàm và biến bằng tiếng Anh, rõ nghĩa, ưu tiên hàm nhỏ và code sinh viên có thể giải thích; tránh abstraction không cần thiết.
- Tách handlers, nghiệp vụ, repository và config; tái sử dụng SDK clients ngoài handler khi phù hợp. Dùng AWS SDK v3 và Powertools chính thức, pin dependency qua lockfile.
- Không hardcode credentials, account ID, queue URL, table ARN hoặc region trong nghiệp vụ. Kiểm tra input/config; không ghi PII hoặc payload nhạy cảm vào logs.
- API trả 202 sau khi SQS nhận thành công, không tuyên bố đơn đã hoàn tất; lỗi input trả 400. Xác định rõ semantics GET và lỗi đơn chưa tồn tại.
- SQS Standard có at-least-once delivery; không giả định exactly-once. Idempotency key dựa trên orderId nghiệp vụ (không dùng SQS messageId), kiểm tra payload ổn định và phát hiện cùng ID nhưng nội dung khác.
- Powertools bọc từng record; kiểm tra tình huống crash sau khi ghi dữ liệu. Dùng conditional write hoặc cơ chế giao dịch phù hợp để bảo vệ side effect ở bản improved; không ghi đè đơn đã xử lý. Không thực hiện thanh toán/gửi hàng thật.
- Phân biệt lỗi tạm thời, lỗi kéo dài và input lỗi. Retry có giới hạn; tránh vòng lặp lồng nhau hoặc sleep không cần thiết. SQS/Lambda đã có retry/backoff; không gọi đó là tính năng riêng của Powertools.
- Partial batch: bật ReportBatchItemFailures, trả đúng message identifier bị lỗi; không nuốt lỗi thành công giả. Đo backoff riêng với partial batch vì hành vi backoff thay đổi.
- Dùng Logger/Metrics, correlation theo orderId/messageId; không dùng orderId làm metric dimension (cardinality cao).
- Giữ baseline cố định, cùng fixtures với improved; baseline chỉ chạy trong lab với dữ liệu giả lập. Không cố tình làm sai bản improved để tạo kết quả đẹp.

## Kiểm thử và bàn giao

- Khi đã có source: chạy lint, typecheck/build, unit tests và validate template nếu liên quan; CI không cần credentials AWS. Ghi rõ lệnh thực sự chạy, exit code, kết quả và lý do chưa chạy.
- Phân biệt test local, AWS thật và mô phỏng; không đánh dấu PASS nếu thiếu minh chứng. Không bịa giờ công, logs, chi phí, số liệu hay trạng thái deploy.
- Worklog ghi phần AI hỗ trợ, phần sinh viên tự kiểm tra/sửa và tài liệu tham khảo. Sinh viên phải giải thích được mọi cấu hình và đoạn code khi vấn đáp.
- Bàn giao: task ID, files thay đổi, lý do, tests/evidence, blocker, chi phí/tài nguyên nếu có, nội dung AI-assisted; không tự chuyển task kế tiếp ngoài phạm vi.

## Bắt buộc ghi worklog khi sinh viên báo làm nhiệm vụ

- Đọc docs/worklogs/README.md, PENDING.md và weekly log trước khi ghi; map đúng task ID/issue, người thực hiện, ngày thực tế, phút đã xác nhận, evidence, AI-assisted và trạng thái.
- Mỗi khi sinh viên báo đã làm/bắt đầu/kết thúc task, ghi tiến độ thực tế ngay (confirmed session hoặc pending), không đợi hết tuần; không coi yêu cầu agent làm thay là giờ sinh viên. Khi thiếu giờ hoặc lịch chính thức, lưu pending và hỏi ngắn phần thiếu; không bịa giờ hoặc lấy thời gian AI/commit làm giờ công.
- Dùng session ID duy nhất, tránh trùng; chuyển pending sang tuần thực tế một lần khi có xác nhận. Cập nhật SUMMARY bằng python scripts/summarize_worklogs.py --write, kiểm tra --check và ghi issue comment liên quan. Không tự đóng issue nếu acceptance criteria chưa đạt; không tự merge PR ngoài quyền đã giao.
- Worklog repo là nguồn bền vững giữa các phiên chat; không dựa vào trí nhớ hoặc tự theo dõi hoạt động ngoài chat. Báo rõ nếu chưa thể ghi GitHub.
