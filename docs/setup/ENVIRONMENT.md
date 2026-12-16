# Môi trường phát triển

## 1. Công cụ

| Công cụ | Yêu cầu | Mục đích |
|---|---|---|
| Node.js | 22 LTS (>=22.13, <23) | Runtime local và Lambda nodejs22.x |
| npm | >=10 | Quản lý dependencies theo lockfile |
| TypeScript | 5.9.3 | Kiểm tra kiểu và biên dịch |
| ESLint | 10.x | Kiểm tra mã nguồn |
| Jest | 30.x | Unit tests |
| Git | Phiên bản được hỗ trợ | Quản lý mã nguồn |
| AWS CLI | v2 hoặc AWS CloudShell | Thao tác với Learner Lab |
| Python | 3.10+ | Công cụ tổng hợp Worklog |
| VS Code / Postman | Tùy chọn | Soạn mã và kiểm thử API |

Phiên bản dependencies chính xác được quản lý trong `package-lock.json`. Tham khảo [Lambda runtimes](https://docs.aws.amazon.com/lambda/latest/dg/lambda-runtimes.html).

## 2. Thiết lập trên Windows

Kiểm tra công cụ hiện có; chỉ cài công cụ còn thiếu.

```powershell
git --version
node --version
npm.cmd --version
py -3 --version
```

Nếu dùng AWS CLI trên máy cá nhân, kiểm tra thêm `aws --version`. Có thể dùng CloudShell thay thế.

```powershell
git clone https://github.com/y0unglewis/aws-lambda-powertools-order-processing.git
cd aws-lambda-powertools-order-processing
git switch develop
npm.cmd ci --ignore-scripts
```

Nếu đã clone, bỏ qua bước clone và cập nhật nhánh develop bằng `git pull --ff-only origin develop` sau khi kiểm tra trạng thái local. Dùng Node.js 22, giữ nguyên lockfile khi cài lại. Thư viện AWS SDK v3 và Powertools được bổ sung theo các nhiệm vụ triển khai; không cài trước toàn bộ.

## 3. Build và kiểm thử

```powershell
npm.cmd run check
py -3 -m unittest discover -s tests -p "test_summarize_worklogs.py"
py -3 scripts/summarize_worklogs.py --check
```

`npm run check` thực hiện typecheck, lint, build và Jest. `dist/` là kết quả biên dịch, chưa phải gói triển khai Lambda. Các kiểm thử local không sử dụng AWS credentials. Xem [GitHub Actions](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions).

Khi bổ sung dependencies, kiểm tra `npm audit` và advisory liên quan; không tự động dùng `npm audit fix --force`. CI tuần 1 từng ghi nhận 18 cảnh báo Moderate trong dependencies phát triển ([lượt chạy](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/48212529119)); cần xác minh lại trước khi triển khai, không coi đây là kết quả audit hiện tại.

## 4. AWS Learner Lab

Dùng LabRole có sẵn, Region được phép và thông tin xác thực tạm thời theo hướng dẫn AWS Academy; ưu tiên CloudShell nếu phù hợp. Không lưu credentials trong repository. Xem [kiểm tra Learner Lab](LEARNER_LAB_PREFLIGHT.md) và [quy định AWS](../AWS_LAB_RULES.md). Việc triển khai và xác minh quyền tạo tài nguyên thuộc các nhiệm vụ tuần 2.
