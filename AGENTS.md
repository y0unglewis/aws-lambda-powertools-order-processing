# AGENTS.md — Quy tắc dành cho AI hỗ trợ lập trình

Áp dụng toàn repository. Trước mỗi task, đọc README, CONTRIBUTING, SECURITY, docs/PROJECT_REQUIREMENTS.md, docs/AWS_LAB_RULES.md và docs/TASK_BREAKDOWN.md. Yêu cầu GVHD được ưu tiên hơn lựa chọn nội bộ.

## Quyền hạn

- Chỉ làm task đã giao. Kiểm tra branch, trạng thái file, dependency và PR đang mở; không ghi đè các thay đổi chưa được kiểm tra.
- Không tự mở rộng scope, đổi kiến trúc, runtime, dependencies chính, cấu hình quyền hoặc repo settings khi chưa được chấp thuận.
- Không tự push main/develop, merge PR, force-push, xóa branch hoặc tạo issue ngoài yêu cầu. Dùng nhánh riêng khi được phép.
- Không tự sử dụng credentials, deploy, redrive, chạy load test AWS, sửa/xóa tài nguyên hoặc phát sinh chi phí nếu chưa được chỉ định cụ thể. Kiểm tra account, region, phạm vi tài nguyên và chi phí trước mỗi thao tác thật.
- Không tạo IAM user/role, không sửa LabRole/LabInstanceProfile, không tìm cách vượt quyền; báo lỗi quyền và blocker.
- Tuân thủ giới hạn Lambda tối đa 10 concurrent executions; kiểm chứng encryption, tags, budget và quyền triển khai thực tế. Không vượt quyền Lab.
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

- Tính thời gian thực tế dành cho nghiên cứu, thảo luận với AI, soạn và điều chỉnh yêu cầu, đọc hiểu, rà soát, kiểm thử, sửa mã, nghiệm thu và hợp nhất PR. Chỉ loại trừ thời gian AI tự thực thi khi không trực tiếp tham gia và thời gian nghỉ. Không tính trùng, không lấy thời gian CI/commit làm giờ công; chỉ cộng số phút đã xác nhận.
- Đối chiếu lịch báo cáo tại docs/REPORT_SCHEDULE.md; phân tuần theo ngày thực tế, không dựa vào mã nhiệm vụ.

- Đọc docs/worklogs/README.md (mục chờ xác nhận) và weekly log trước khi ghi; map đúng task ID/issue, người thực hiện, ngày thực tế, phút đã xác nhận, evidence, AI-assisted và trạng thái.
- Mỗi khi sinh viên báo đã làm/bắt đầu/kết thúc task, ghi tiến độ thực tế ngay (confirmed session hoặc pending), không đợi hết tuần; không coi yêu cầu agent làm thay là giờ sinh viên. Khi thiếu giờ hoặc lịch chính thức, lưu pending và hỏi ngắn phần thiếu; không bịa giờ hoặc lấy thời gian AI/commit làm giờ công.
- Dùng session ID duy nhất, tránh trùng; chuyển pending sang tuần thực tế một lần khi có xác nhận. Cập nhật SUMMARY bằng python scripts/summarize_worklogs.py --write, kiểm tra --check và ghi issue comment liên quan. Không tự đóng issue nếu acceptance criteria chưa đạt; không tự merge PR ngoài quyền đã giao.
- Worklog repo là nguồn bền vững giữa các phiên chat; không dựa vào trí nhớ hoặc tự theo dõi hoạt động ngoài chat. Báo rõ nếu chưa thể ghi GitHub.

## Khai báo AI và báo cáo tuần (bắt buộc)

Áp dụng cho mọi agent và mọi task có sử dụng AI. Báo cáo tuần theo form GVHD: công việc đã làm kèm minh chứng GitHub, nhiệm vụ và số giờ thực tế, kết quả và vướng mắc, kế hoạch tuần tiếp theo, khai báo AI. Nhập toàn bộ báo cáo Markdown tuần trực tiếp vào website, không đính kèm bất kỳ tệp nào. Ảnh/log thật lưu ở evidence/week-XX/ và dẫn link trong báo cáo. Mỗi bước AWS có Account ID, Region, ngày giờ, kết quả; ảnh nguyên bản không crop/chỉnh sửa; không đưa credentials, session token, mật khẩu hoặc cookie lên Git. Commit đều trong tuần. Báo cáo cuối kỳ theo Rubric, khác báo cáo tuần.

### Quy trình duyệt AI log trước khi lưu

1. Khi hỗ trợ một task, ghi nhận công cụ AI, phiên bản/model nếu xác định được, task ID, nội dung AI thực sự tạo ra và evidence. Nếu model chưa xác định, ghi chưa xác nhận, không suy đoán.
2. Soạn bản nháp khai báo trong cuộc trò chuyện riêng với sinh viên: **Công cụ AI**, **Phiên bản/model**, **Prompt đã dùng**, **Nội dung AI tạo ra**, **Phần bạn đã sửa/hoàn thiện**. Phần prompt có thể được chuẩn hóa chính tả, cách xưng hô và ngôn từ thiếu trang trọng nhưng phải giữ đúng yêu cầu thực tế; đánh dấu rõ là bản diễn đạt lại/tóm tắt đã chuẩn hóa, không trình bày như trích nguyên văn. Không tạo prompt giả hoặc che giấu mức độ AI hỗ trợ. Nếu GVHD yêu cầu nguyên văn, trao đổi với sinh viên để khai báo đúng yêu cầu bằng kênh phù hợp.
3. Hai trường **Prompt đã dùng** và **Phần bạn đã sửa/hoàn thiện** bắt buộc phải được chính sinh viên duyệt nội dung cụ thể trước khi ghi log. Chỉ ghi phần sinh viên đã thực hiện/kiểm tra/sửa có căn cứ; nếu chưa thực hiện hoặc chưa xác nhận, ghi đúng tình trạng, không suy diễn. Việc giao task, cho phép viết code, commit, merge PR hoặc duyệt một log khác không đồng nghĩa duyệt hai trường này. Có thể duyệt theo lô nếu sinh viên đã xem và chấp thuận rõ từng mục.
4. Trước khi được duyệt, chỉ trình bày bản nháp trong chat; không lưu prompt nguyên văn, prompt đã chỉnh, hay nội dung sinh viên tự sửa chưa duyệt vào bất kỳ file log, worklog, report, commit, branch, PR, issue/comment, artifact hoặc nơi lưu công khai nào. Repo public: PR nháp và branch riêng vẫn có thể công khai. Chỉ được ghi trạng thái trung tính `AI disclosure: PENDING_APPROVAL`, task ID, công cụ/model đã xác minh, mô tả đầu ra AI và evidence kỹ thuật không chứa hai trường chờ duyệt hoặc thông tin nhạy cảm. Worklog công việc và số phút thực tế vẫn ghi theo quy trình hiện có, không cần đợi duyệt AI log nếu không chứa hai trường trên.
5. Sau khi sinh viên duyệt, lưu đúng phiên bản được duyệt vào `docs/ai-logs/week-XX.md` cùng ngày duyệt, task ID, evidence, trạng thái `APPROVED` và nhãn nguyên văn/diễn đạt lại. Không tự thay đổi hai trường sau duyệt; mọi thay đổi nội dung phải duyệt lại. Chỉ lưu những nội dung an toàn để công khai: **tuyệt đối không** secrets, AWS credentials (`AKIA...`/`ASIA...`/secret access key/session token), mật khẩu, cookie, private key hoặc thông tin riêng tư của người khác, kể cả khi được duyệt. **Ngoại lệ đã được chủ repository xác nhận:** thông tin của chính chủ repository xuất hiện trong evidence học thuật phục vụ đồ án (họ tên, MSSV, email sinh viên, AWS Account ID, Learner Lab username, thông tin khóa học, địa chỉ IP nội bộ và đường dẫn máy cá nhân thuộc chủ repository) được phép công khai trong evidence đã rà soát. Không mở rộng ngoại lệ sang bí mật bảo mật hoặc dữ liệu của bên thứ ba. Giữ nguyên quy trình secret scanning.
6. Nếu sinh viên chưa duyệt, không tự hoàn thiện thay, không đánh dấu APPROVED, không đưa hai trường vào bản báo cáo được lưu trên repo hoặc gửi GVHD. Khi chuẩn bị báo cáo, liệt kê các mục còn chờ duyệt để sinh viên hoàn tất; không bỏ qua hoặc khai báo không dùng AI khi thực tế có sử dụng.

### Tổng hợp báo cáo tuần

- Đối chiếu worklog, SUMMARY, task Issues, PR/commit, CI và bằng chứng AWS thực tế. Ghi rõ trạng thái hoàn thành, chưa hoàn thành, blocked hoặc AI-assisted; số giờ dự kiến không phải giờ thực tế. Chỉ ghi kết quả kiểm thử đã xác minh.
- Chuẩn bị `docs/reports/week-XX.md` và phần khai báo AI theo từng công cụ/model; dùng các AI log đã duyệt, không đưa hai trường chưa duyệt vào nội dung lưu trữ. Sinh viên xem lại trước khi nộp form. Không tự nộp báo cáo lên hệ thống GVHD.
- Không tự tạo số liệu, prompt, đóng góp cá nhân hoặc bằng chứng. Nếu ngày/tuần chính thức chưa xác nhận, ghi rõ pending; không gán tuần theo suy đoán. Việc ghi nhận giờ và bằng chứng vẫn tiếp tục theo quy định worklog.

## Quy định bổ sung về tổng hợp nhật ký

- Khi sinh viên muốn tự push hoặc gom cuối tuần, ghi nhận tiến độ trong chat hoặc bản nháp local; không tự sửa GitHub. Chỉ chuyển vào worklog chính thức sau khi xác nhận. Khoản thời gian nhiều lượt đã xác nhận trong cùng tuần nhưng không có phân rã theo ngày được ghi một lần ở mốc kết thúc/ghi nhận, nêu rõ khoảng thời gian và không suy ra thời gian làm liên tục. Thời gian chuẩn bị báo cáo được ghi riêng dưới W1-01 nếu chưa có mã quản lý báo cáo độc lập; không cộng trùng.
- Minh chứng thật trong evidence/week-XX/. Chủ repository đã xác nhận cho phép công khai thông tin cá nhân của chính mình xuất hiện trong evidence phục vụ đồ án (họ tên, MSSV, email sinh viên, AWS Account ID, Learner Lab username, thông tin khóa học, địa chỉ IP nội bộ và đường dẫn máy cá nhân của chủ repository). Vẫn nghiêm cấm công khai credentials, secret access key, session token, mật khẩu, cookie, private key, `.env` thật và thông tin riêng tư của người khác; không vô hiệu hóa secret scanning. Nếu ảnh gốc có credentials/bí mật, không push và chụp lại an toàn; không chỉnh sửa ảnh để nộp. Không backdate commit, không đưa dữ liệu người khác vào làm minh chứng.
- Authorship Check: ưu tiên giải thích từng đoạn code/cấu hình, sinh viên trực tiếp thực hành trên AWS; chuẩn bị khả năng giải thích 5 mục ngẫu nhiên, không dùng AI/Internet khi vấn đáp. Tham chiếu yêu cầu cuối kỳ trong docs/PROJECT_REQUIREMENTS.md.
