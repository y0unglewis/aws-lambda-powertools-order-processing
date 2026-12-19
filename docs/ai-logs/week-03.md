# Khai báo sử dụng AI — Tuần 3

- Công cụ: ChatGPT
- Model: GPT-6.2 Sol Medium
- Các prompt được chuẩn hóa cách diễn đạt, giữ nguyên nội dung yêu cầu thực tế.
- Ngày duyệt: 19/12/2026

## AI-01 — W3-03

- **Công cụ AI:** ChatGPT
- **Phiên bản/model:** GPT-6.2 Sol Medium
- **Trạng thái:** APPROVED (ngày duyệt: 19/12/2026)

**Prompt đã dùng:** Hướng dẫn triển khai W3-03 về cơ chế retry, backoff và giả lập lỗi có kiểm soát (transient/persistent fault injection) cho Lambda Consumer, viết script kiểm thử TC09 trên AWS Learner Lab, thu thập minh chứng và khôi phục cấu hình sau kiểm thử.

**Nội dung AI tạo ra:** Đề xuất cấu hình biến môi trường cho fault injection (`src/config/fault-injection.ts`), cập nhật `src/handlers/consumer.handler.ts`, bổ sung unit test (`tests/unit/fault-injection.test.cjs`), tài liệu `docs/knowledge/W3-03-Retry-Backoff.md`, script kiểm thử `scripts/test_retry_tc09.py` và hướng dẫn các lệnh deploy/verify/cleanup trên AWS.

**Phần em đã sửa và hoàn thiện:** Em rà soát mã nguồn và tài liệu, chạy typecheck/lint/build và 76/76 unit tests (9/9 suites) trên máy cá nhân, trực tiếp đóng gói và deploy Lambda Consumer Improved trên AWS Learner Lab, cấu hình fault injection, chạy preflight và kiểm thử TC09 xác nhận 3 lần nhận (khoảng cách 59.427s và 60.612s) với `processingCount = 1`, lưu ảnh/log minh chứng và tắt fault injection cùng Event Source Mapping sau khi kiểm thử.

**Minh chứng:** [Issue #20](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/20), commit `9760db8`, `evidence/week-03/W3-03/`.
