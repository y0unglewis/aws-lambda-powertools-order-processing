# Idempotency, Retry, and Error-Handling Patterns with AWS Lambda Powertools

**Đồ án môn Điện toán đám mây (Cloud Computing) — Nhóm đề tài Serverless**

| Thông tin | Nội dung |
|---|---|
| Sinh viên | Nguyễn Thị Như Ý |
| MSSV | 24110070 |
| Giảng viên hướng dẫn | Huỳnh Xuân Phụng |
| Học kỳ | HK1, năm học 2026–2027 — đợt 2 |

## Giới thiệu

Đồ án xây dựng hệ thống xử lý đơn hàng giả lập trên AWS theo mô hình Serverless, nhằm nghiên cứu khả năng chịu lỗi và tính nhất quán khi các yêu cầu được gửi lại nhiều lần. Hệ thống sử dụng AWS Lambda, API Gateway, Amazon SQS, Amazon DynamoDB, Amazon CloudWatch và AWS Lambda Powertools.

Hai phiên bản Baseline và Improved được so sánh bằng cùng dữ liệu và điều kiện kiểm thử để đánh giá Idempotency, retry/backoff, xử lý lỗi và phục hồi message.

## Theo dõi tiến độ

| Tuần | Nội dung chính | Hạn báo cáo | Báo cáo / nhật ký |
|---|---|---|---|
| 1 | Nghiên cứu, thiết kế và chuẩn bị môi trường | 11/12/2026 | [Báo cáo](docs/reports/week-01.md) · [Worklog](docs/worklogs/week-01-y0unglewis.md) |
| 2 | Triển khai Baseline, Idempotency và Logger; kiểm thử E2E | 18/12/2026 | [Báo cáo](docs/reports/week-02.md) · [Worklog](docs/worklogs/week-02-y0unglewis.md) |
| 3 | Retry, DLQ, Partial Batch, Metrics, bảo mật và tự động hóa | 25/12/2026 | [Báo cáo](docs/reports/week-03.md) · [Worklog](docs/worklogs/week-03-y0unglewis.md) |
| 4 | Đánh giá, sơ đồ AWS, chi phí, báo cáo và demo | 01/01/2027 | [Worklog](docs/worklogs/week-04-y0unglewis.md) |

[Issues](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues) · [Milestones](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/milestones) · [Tổng hợp giờ công](docs/worklogs/SUMMARY.md) · [Lịch báo cáo](docs/REPORT_SCHEDULE.md)

## Kết quả tuần 2

- [Baseline v0.1.0-baseline](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/tree/v0.1.0-baseline) và Improved đã được triển khai, kiểm thử trên Learner Lab.
- Gửi trùng đơn hàng ba lần qua API Gateway: processingCount giảm từ 3 xuống 1 trong kịch bản kiểm thử. Không suy ra mức giảm chi phí hoặc exactly-once toàn hệ thống.
- 61/61 unit test và 8/8 test suite PASS; [CI](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/49737882102).
- [Minh chứng tuần 1](evidence/week-01/learner-lab/) · [Minh chứng tuần 2](evidence/week-02/) · [Baseline](evidence/week-02/W2-08/BASELINE.md) · [Improved E2E](evidence/week-02/W2-11/W2-11-improved-e2e_logs.txt).

## Kết quả tuần 3

- **Tiến độ & triển khai Improved:** Hoàn thành 6 nhiệm vụ tuần 3 (`W3-03`, `W3-04`, `W3-05`, `W3-07`, `W3-08`, `W3-09`) qua các PR `#59`–`#64` đã hợp nhất vào `develop`; tổng giờ công thực tế tuần 3 là `800` phút (`13` giờ `20` phút, lũy kế `2.155` phút). Toàn bộ tài nguyên AWS (kể cả Dashboard & 2 Alarms W3-08) đã được full cleanup (`CLEANED`, `totalReserved = 0`).
- **Kết quả kiểm thử (phân biệt rõ PASS / FAIL / NOT_RUN):**
  - **PASS:** `TC09` (retry/backoff), `TC10–11` (DLQ & native SQS redrive), `TC12 attempt02` (mixed invocation thật với `ReportBatchItemFailures`), `TC14` (Powertools Metrics `OrderProcessing`), CloudWatch Dashboard (8 widgets) & 2 Alarms (`ALARM → OK` thật), `TC05 attempt02` (`client-retry`: `initial 2/10`, `final 10/10`, `1` side effect), `TC08 attempt02` (controlled post-write exception), `TC15`, `security-audit`, `secret-scan`, redeploy tại chỗ và full cleanup. Kiểm thử local: `100/100` Jest unit tests (`10/10` suites), `80/80` Python regression tests PASS; [CI của PR #65](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/actions/runs/50747839052).
  - **FAIL (bảo toàn lịch sử):** `TC05 attempt01` (`strict`: `2` HTTP `202`, `8` HTTP `503` do `API reservedConcurrency = 2`); `TC08 attempt01` (verifier cũ chưa xử lý generic `FullBatchFailureError` envelope của Node.js 22.x); `TC12 attempt01` (split batch, không kết luận PASS).
  - **NOT_RUN:** `live HTTP 429` throttling, fresh deployment từ trạng thái AWS trống hoàn toàn, Lambda runtime timeout `10s` thật trên AWS (chỉ mô phỏng unit test), và hard runtime crash (`SIGKILL`/`OOM`).
- **Hạn chế còn lại & trạng thái phiên bản:** Dùng chung `LabRole` của Learner Lab (giới hạn least privilege), không dùng X-Ray/SNS; rà soát OCR + trực tiếp phát hiện `88/100` ảnh PNG lịch sử (PR `#59`–`#63`) hiển thị email phiên Lab ở thanh tài khoản (đã sao lưu nguyên bản ngoại tuyến; sinh viên quyết định giữ nguyên ảnh lịch sử, không coi toàn bộ minh chứng công khai là sạch PII). **Phiên bản bàn giao tuần 3:** `v0.2.0-reliable` (annotated tag tại commit phát hành trên `main` theo `CONTRIBUTING.md`).
- [Báo cáo tuần 3](docs/reports/week-03.md) · [Minh chứng tuần 3](evidence/week-03/) · [Minh chứng công khai W3-09 (58 tệp sạch PII)](evidence/week-03/W3-09/README.md).

## Thiết lập, triển khai và dọn dẹp

- [Môi trường phát triển và kiểm thử local](docs/setup/ENVIRONMENT.md).
- **Baseline (`v0.1.0-baseline`):** [Script đóng gói](scripts/package_baseline.py), [deploy/verify/cleanup Baseline](scripts/baseline_aws.py), [script E2E](scripts/test_baseline_e2e.py). Khi đóng gói Baseline, dùng mã nguồn từ tag `v0.1.0-baseline`; tham số `--variant` chỉ thay đổi tên gói, không tự chuyển mã nguồn.
- **Improved (W3-09):** [Script tự động hóa và security audit](scripts/improved_aws.py), [script kiểm thử TC05/TC08/TC15](scripts/test_w3_09_integration.py), [quản lý Dashboard/Alarms](scripts/manage_cloudwatch_monitoring.py) và [tài liệu W3-09](docs/knowledge/W3-09-Security-Integration.md).
  - Đóng gói artifacts từ source/tag sạch: `python3 scripts/package_baseline.py --variant improved` (sinh `artifacts/improved/improved-api.zip` và `artifacts/improved/improved-consumer.zip`).
  - Quét secret offline (source + evidence + nội dung ZIP): `python3 scripts/improved_aws.py --phase secret-scan --repo-root . --artifacts artifacts/improved`.
  - Kiểm tra chỉ đọc trước khi chạy: `python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase preflight` và `--phase security-audit --api-zip-sha256-base64 <API_SHA_B64> --consumer-zip-sha256-base64 <CONSUMER_SHA_B64>`.
  - Adoption ownership tags cho 2 CloudWatch Log Groups W2 (mặc định chỉ đọc, không đổi retention, không xóa): `python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase migrate-logs --migration-snapshot .w3-09-logs-snapshot.json [--apply --confirm-adopt-log-groups --evidence-saved-ref <EVIDENCE_PATH>]`.
  - Triển khai (mặc định dry-run, chỉ thay đổi AWS khi thêm `--apply`, cập nhật tại chỗ cần thêm `--allow-existing-update` và `--monitoring-manifest` nếu đã có monitoring W3-08): `python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase deploy --git-sha <40_HEX_SHA> --artifacts artifacts/improved --api-zip-sha256-base64 <API_SHA_B64> --consumer-zip-sha256-base64 <CONSUMER_SHA_B64> [--apply --allow-existing-update]`.
  - Xác minh toàn bộ cấu hình: `python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase verify --api-zip-sha256-base64 <API_SHA_B64> --consumer-zip-sha256-base64 <CONSUMER_SHA_B64>`.
  - Kiểm thử tích hợp TC05/TC08/TC15: `python3 scripts/test_w3_09_integration.py --account <ACCOUNT_ID> --region us-east-1 --run-id W309-<yyyyMMddHHmmss> --git-sha <40_HEX_SHA> --api-zip-sha256-base64 <API_SHA_B64> --zip-sha256-base64 <CONSUMER_SHA_B64> --case tc05|tc08|tc15 [--tc05-mode strict|client-retry] --phase preflight|run|verify|cleanup [--apply]`.
  - Dọn dẹp (mặc định dry-run, không bao giờ gọi `purge_queue`, chỉ xóa queue khi rỗng ổn định): `python3 scripts/improved_aws.py --account <ACCOUNT_ID> --region us-east-1 --phase cleanup --manifest <MANIFEST_PATH> [--apply --confirm-data-destruction --evidence-saved-ref <EVIDENCE_PATH>]`. Bắt buộc lưu evidence và truyền cả `--confirm-data-destruction` lẫn `--evidence-saved-ref` nếu phạm vi xóa có bảng DynamoDB `Orders`/`Idempotency`.
- [Minh chứng triển khai Improved W2](evidence/week-02/W2-11/) · [Minh chứng bảo mật, tích hợp và cleanup W3-09](evidence/week-03/W3-09/README.md) · [Quy định Learner Lab](docs/AWS_LAB_RULES.md).

Không chạy `cleanup --apply` khi chưa xác minh phạm vi, lưu minh chứng và được phép. Kết quả thực nghiệm AWS ngày 21/12/2026 cho W3-09 đã PASS đối với `security-audit` (cấu hình throttling `rate=5, burst=10`, `liveThrottling429Test: NOT_RUN`), TC05 biến thể `client-retry` (attempt01 `strict` FAIL do `API reservedConcurrency=2`), TC08 (controlled post-write exception), TC15, redeploy cập nhật tại chỗ và full cleanup (`CLEANED`); fresh deployment từ trạng thái AWS trống hoàn toàn và live HTTP `429` test vẫn ở trạng thái **`NOT_RUN`**, và tag `v0.2.0-reliable` chưa được tạo.

## Cấu trúc repository

```text
aws-lambda-powertools-order-processing/
├── .github/                 # Quy trình GitHub và CI
├── src/                     # Mã nguồn TypeScript
├── tests/                   # Kiểm thử unit và integration
├── scripts/                 # Đóng gói, triển khai, kiểm thử AWS và Worklog
├── docs/
│   ├── architecture/        # Thiết kế hệ thống và dữ liệu kiểm thử
│   ├── knowledge/           # Ghi chú kiến thức AWS
│   ├── setup/               # Môi trường phát triển và Learner Lab
│   ├── worklogs/            # Nhật ký, tổng hợp giờ công
│   ├── ai-logs/             # Khai báo AI
│   └── reports/             # Báo cáo tiến độ
├── evidence/                # Ảnh, log và minh chứng theo tuần
├── AGENTS.md                # Quy định hỗ trợ bằng AI
└── README.md
```

## Tài liệu dành cho giảng viên

| Tài liệu | Nội dung |
|---|---|
| [Yêu cầu đồ án](docs/PROJECT_REQUIREMENTS.md) | Yêu cầu và tiêu chí nghiệm thu |
| [Kế hoạch thực hiện](docs/ROADMAP.md) | Lộ trình 4 tuần |
| [Danh sách nhiệm vụ](docs/TASK_BREAKDOWN.md) | Nhiệm vụ và tiêu chí hoàn thành |
| [Thiết kế kiến trúc](docs/architecture/ARCHITECTURE.md) | Luồng xử lý, API, dữ liệu và kiểm thử |
| [Ghi chú kiến thức](docs/knowledge/README.md) | Tài liệu nghiên cứu |
| [Quy định Learner Lab](docs/AWS_LAB_RULES.md) | Quyền hạn, chi phí và dọn dẹp |
| [Khai báo sử dụng AI](docs/ai-logs/README.md) | Công cụ hỗ trợ và nhật ký |
| [Quy trình làm việc](CONTRIBUTING.md) | Quy trình Git và review |
