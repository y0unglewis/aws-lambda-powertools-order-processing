# Môi trường phát triển — W1-06 / W2-01 (một phần)

## Công cụ

| Công cụ | Yêu cầu | Mục đích |
|---|---|---|
| Node.js | 22 LTS (>=22.13), bản vá mới nhất của 22.x | Chạy cục bộ; runtime Lambda dự kiến nodejs22.x |
| npm | 10+ tương thích Node 22 | Cài đặt dependencies theo lockfile |
| TypeScript | 5.9.3 | Kiểm tra kiểu nghiêm ngặt và biên dịch sang JavaScript |
| ESLint | 10.x | Kiểm tra mã nguồn |
| Jest | 30.x | Kiểm thử đơn vị trên máy cá nhân |
| Git | Phiên bản còn được hỗ trợ | Quản lý nhánh và PR |
| AWS CLI | v2 | Kiểm tra Learner Lab và triển khai sau |
| Python | 3.10+ | Chỉ dùng cho công cụ tổng hợp nhật ký |
| VS Code / Postman | Tùy chọn | Soạn mã và kiểm thử API sau |

AWS Lambda hỗ trợ Node 22 tại thời điểm lập kế hoạch. Kiểm tra runtime trong Learner Lab trước khi triển khai. Xem [runtime của Lambda](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html). Thiết lập cục bộ không gọi AWS, không cần thông tin xác thực. Chưa cần cài CDK, Docker, SAM hoặc Powertools; bổ sung thư viện runtime ở nhiệm vụ triển khai tương ứng.

## Thiết lập trên Windows

Mở PowerShell, kiểm tra công cụ hiện có trước khi cài:

```powershell
git --version
node --version
npm.cmd --version
aws --version
py -3 --version
```

Chỉ cài công cụ còn thiếu: [Git cho Windows](https://git-scm.com/download/win), [Node.js 22](https://nodejs.org/en/download), [AWS CLI v2](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html), [Python](https://www.python.org/downloads/windows/). Chọn bản vá mới nhất thuộc dòng Node 22. Mở lại terminal sau khi cài. Không thay đổi chính sách thực thi PowerShell; nếu npm.ps1 bị chặn thì dùng npm.cmd.

Nếu đã clone repository, chỉ cần fetch và chuyển nhánh. Nếu chưa:

```powershell
git clone https://github.com/y0unglewis/aws-lambda-powertools-order-processing.git
cd aws-lambda-powertools-order-processing
git fetch origin
git switch --track origin/chore/w1-06-dev-environment
```

Nếu đã có nhánh trên máy: git switch chore/w1-06-dev-environment. Sau khi PR được hợp nhất, dùng develop.

```powershell
npm.cmd ci --ignore-scripts
npm.cmd run typecheck
npm.cmd run lint
npm.cmd run build
npm.cmd test
py -3 -m unittest discover -s tests -p "test_summarize_worklogs.py"
py -3 scripts/summarize_worklogs.py --check
```

Thư mục dist/ là kết quả biên dịch, không phải gói triển khai Lambda. Kiểm thử dùng TypeScript đã biên dịch, không cần bộ chuyển đổi riêng cho Jest. Ví dụ kiểm tra khu vực AWS chỉ là kiểm tra cục bộ ban đầu, chưa phải ứng dụng xử lý đơn hàng.

## AWS CLI

Nhiệm vụ này chỉ yêu cầu cài CLI và kiểm tra aws --version. W1-08 sẽ xác minh danh tính, quyền, vai trò và ngân sách bằng thông tin xác thực tạm thời chính thức của Learner Lab. Không tạo thông tin xác thực IAM, không cấu hình tài khoản AWS cá nhân và không commit bí mật. Không dán thông tin xác thực hoặc kết quả danh tính nguyên bản vào chat/GitHub.

## Điều kiện nghiệm thu (chưa hoàn thành)

- [ ] Xác nhận phiên bản Node/npm/Git/AWS CLI/Python trên máy cá nhân.
- [ ] npm ci cài đặt thành công từ lockfile đã commit.
- [ ] typecheck/lint/build/test chạy thành công trên máy cá nhân.
- [ ] Hiểu mục đích mỗi lệnh và kiểm tra lại mã do AI hỗ trợ.
- [ ] Ghi số phút thực tế và minh chứng vào nhật ký; không tính thời gian AI tự chạy.
- [ ] W1-07 được duyệt về kiến trúc, API và định dạng dữ liệu trước khi nghiệm thu W2-01.

## Công việc được AI hỗ trợ

Ngày 09/12/2026: ChatGPT chuẩn bị cấu hình môi trường, kiểm thử khu vực trên máy cục bộ, CI và hướng dẫn Windows. Trạng thái khai báo AI: PENDING_APPROVAL. Chưa xác nhận cài đặt, chạy công cụ hoặc kiểm tra mã trên máy cá nhân; chưa ghi giờ công, chưa triển khai AWS. W1-06 và W2-01 chưa đóng.

## Minh chứng CI đã xác minh (09/12/2026)

- Lượt chạy đầu [48212115632](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/48212115632) lỗi vì quy tắc lint TypeScript không cho dùng require trong kiểm thử CommonJS. Đã sửa riêng phạm vi kiểm thử và nâng ESLint từ 9 (hết hỗ trợ) lên 10.
- Lượt tạo lockfile [48212271744](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/48212271744): Node 22.23.5, npm 10.9.9; tạo và commit lockfile v3; cài đặt, typecheck, lint, build, 4 bài Jest, 4 bài kiểm thử Python và kiểm tra SUMMARY đều đạt. Phiên bản trong lockfile: TypeScript 5.9.3, ESLint 10.16.0, Jest 30.5.2, typescript-eslint 8.75.0.
- Lượt CI [48212529119](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/48212529119) đạt; npm báo 18 lỗ hổng mức Moderate trong cây dependencies phát triển và cảnh báo glob đã deprecated. Cần kiểm tra advisory trước khi thêm thư viện triển khai; chưa có kết luận kiểm toán bảo mật đầy đủ.
- Đã xóa workflow tạm tạo lockfile. CI thường xuyên chỉ có quyền contents: read, không truy cập AWS.
- Chưa xác minh máy Windows, AWS CLI hoặc Learner Lab. CI không thay thế nghiệm thu trên máy cá nhân hay triển khai AWS. Không suy diễn giờ công.
