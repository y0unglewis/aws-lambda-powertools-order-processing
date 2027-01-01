# Khai báo sử dụng AI — Tuần 4

- Công cụ: ChatGPT, Antigravity, Codex
- Model: GPT-6.2 Sol High, Gemini Neon High, GPT-6, GPT-6

## AI-01 — W4-01, W4-02, W4-03, W4-08

- **Công cụ AI:** ChatGPT
- **Phiên bản/model:** GPT-6.2 Sol High
- **Trạng thái:** APPROVED (ngày duyệt: 27/12/2026)

**Prompt đã dùng:** Hướng dẫn thực nghiệm so sánh Baseline và Improved trên AWS, xử lý lỗi kiểm thử, thu thập minh chứng, xây dựng prompt triển khai và nghiệm thu kết quả benchmark, biểu đồ, phân tích chi phí và sơ đồ kiến trúc.

**Nội dung AI tạo ra:** Hướng dẫn thực nghiệm, prompt cho Antigravity, phân tích số liệu và đánh giá kết quả.

**Phần em đã sửa và hoàn thiện:** Trực tiếp thao tác trên AWS CloudShell, thực hiện các kịch bản kiểm thử, cung cấp ảnh và log thực tế, sao lưu minh chứng, dọn dẹp tài nguyên và kết thúc Learner Lab.

**Minh chứng:** [Issue #27](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/27), [Issue #28](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/28), [Issue #29](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/29), [Issue #44](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/44), [W4-01](../knowledge/W4-01-Benchmark-And-Verification.md), [W4-02](../knowledge/W4-02-Metrics-And-Charts.md), [W4-03](../knowledge/W4-03-Cost-Analysis.md), [W4-08](../architecture/W4-08-Architecture-Diagrams.md).

## AI-02 — W4-01, W4-02, W4-03, W4-08

- **Công cụ AI:** Antigravity
- **Phiên bản/model:** Gemini Neon High
- **Trạng thái:** APPROVED (ngày duyệt: 27/12/2026)

**Prompt đã dùng:** Xây dựng script benchmark, tổng hợp kết quả, tạo biểu đồ, mô phỏng chi phí, hoàn thiện sơ đồ kiến trúc AWS và khắc phục lỗi phát hiện trong quá trình nghiệm thu.

**Nội dung AI tạo ra:** Script Python, regression tests, tài liệu kỹ thuật, biểu đồ, bảng chi phí và sơ đồ kiến trúc Draw.io/PNG/PDF.

**Phần em đã sửa và hoàn thiện:** Soạn và điều chỉnh yêu cầu triển khai, cung cấp dữ liệu thực nghiệm AWS, tiếp nhận các gói nghiệm thu và phối hợp rà soát kết quả trước khi đưa lên GitHub.

**Minh chứng:** [Issue #27](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/27), [Issue #28](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/28), [Issue #29](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/29), [Issue #44](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/44), `scripts/benchmark_w4_01.py`, `scripts/generate_w4_02_charts.py`, `scripts/test_w4_01_resilience.py`, `tests/test_w4_02_analysis.py`, `docs/architecture/`.


## AI-03 — W4-04

- **Công cụ AI:** Antigravity
- **Phiên bản/model:** Chưa xác nhận phiên bản cụ thể cho lượt W4-04.
- **Trạng thái:** APPROVED (ngày duyệt: 01/01/2027)

**Prompt đã dùng (tóm tắt):** Hỗ trợ xây dựng báo cáo Word cuối kỳ từ mẫu báo cáo có sẵn, tổng hợp kết quả thực nghiệm, chuẩn hóa định dạng, cập nhật quy định lưu trữ minh chứng có thông tin cá nhân và khôi phục 39 ảnh minh chứng W4-01.

**Nội dung AI tạo ra:** Bản dự thảo báo cáo Word, bảng biểu, mục lục tự động, phụ lục worklog và khai báo AI; cập nhật tài liệu liên quan đến PII và khôi phục ảnh minh chứng.

**Phần em đã sửa và hoàn thiện:** Em cung cấp mẫu Word, xác định phạm vi thông tin cá nhân được phép công khai, kiểm tra bố cục và nội dung dự thảo; yêu cầu sửa lỗi ngắt trang giữa các chương, giữ nguyên bìa và định dạng báo cáo.

**Minh chứng:** [Issue #30](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/30), báo cáo Word cuối kỳ, `evidence/week-04/W4-01/`.

## AI-04 — W4-03, W4-04, W4-06, W4-07

- **Công cụ AI:** ChatGPT
- **Phiên bản/model:** GPT-6.2 (cần đối chiếu các biến thể sử dụng trong từng lượt).
- **Trạng thái:** APPROVED (ngày duyệt: 01/01/2027)

**Prompt đã dùng (tóm tắt):** Hướng dẫn triển khai lại hệ thống AWS để quay video demo, chuẩn bị kịch bản và lời thoại, kiểm thử từng chức năng, phân tích lỗi thực nghiệm, hướng dẫn thu thập minh chứng, kiểm tra chi phí, cleanup tài nguyên và cập nhật báo cáo cuối kỳ.

**Nội dung AI tạo ra:** Kịch bản quay và lời thoại; câu lệnh triển khai, kiểm thử và xác minh kết quả; hướng dẫn xử lý TC12 lần đầu INCONCLUSIVE, tái kiểm thử và phục hồi DLQ; phân tích CloudWatch metrics, Cost Explorer và ảnh ngân sách; hướng dẫn sao lưu minh chứng và cleanup; chỉnh sửa báo cáo Word cuối kỳ, gồm cập nhật video, worklog, chi phí và giới hạn thực nghiệm.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp triển khai và kiểm thử trên AWS Learner Lab ngày 31/12/2026, cung cấp kết quả log thực tế, xử lý lỗi theo hướng dẫn, quay và dựng video demo từ minh chứng thực nghiệm, thu âm lại lời thuyết minh, thu thập ảnh và log, kiểm tra Cost Explorer và thực hiện final cleanup ngày 01/01/2027. Em đã rà soát và yêu cầu chỉnh sửa bố cục báo cáo; bản Word cuối được AI cập nhật theo các dữ liệu em cung cấp.

**Minh chứng:** [Issue #29](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/29), [Issue #30](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/30), [Issue #32](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/32), [Issue #33](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/33), `evidence/week-04/W4-03/`, `evidence/week-04/W4-06/`, `evidence/week-04/W4-07/`, [Video demo](https://youtu.be/Zi709KuhsOo).

## AI-05 — W4-03, W4-06, W4-07 và báo cáo tuần 4

- **Công cụ AI:** OpenAI Codex
- **Phiên bản/model:** GPT-6
- **Trạng thái:** APPROVED (ngày duyệt: 01/01/2027)

**Prompt đã dùng:** *(Diễn đạt lại)* Hoàn thiện báo cáo tuần 4 theo mẫu tuần 3 trước hạn nộp. Kiểm tra gói demo và minh chứng cleanup, cập nhật chi phí, video và README, rà điều kiện nghiệm thu issue và chuẩn bị bản nháp khai báo AI để sinh viên duyệt riêng.

**Nội dung AI tạo ra:** Đối chiếu SHA256 và tệp gốc, lập chỉ mục cleanup, cập nhật tài liệu chi phí, chỉ mục demo, README và báo cáo tuần 4. Chạy lại kiểm thử local, kiểm tra tổng giờ công và đọc tiêu chí nghiệm thu trên GitHub.

**Phần em đã sửa và hoàn thiện:** Em trực tiếp thực nghiệm và ghi hình trên AWS ngày 31/12/2026, hoàn thành video demo, xác nhận kết quả cleanup và cung cấp minh chứng. Em đã trực tiếp chỉnh sửa README trước lượt hỗ trợ này. Phần rà soát bản Markdown cuối chưa được em xác nhận.

**Minh chứng:** [Báo cáo tuần 4](../reports/week-04.md) · [Chỉ mục demo](../../evidence/week-04/W4-06/README.md) · [Chỉ mục cleanup](../../evidence/week-04/W4-07/README.md)

## Đối chiếu worklog tuần 4

| Nhiệm vụ | Phiên đã xác nhận | Phút |
|---|---|---:|
| W1-01 — Chuẩn bị báo cáo tuần 3, ghi vào tuần 4 theo yêu cầu GVHD | 001 | 90 |
| W4-04 — Soạn, chỉnh sửa và rà soát báo cáo cuối kỳ | 002, 005 | 290 |
| W4-06 — Chuẩn bị, thực nghiệm và quay demo | 003, 004 | 350 |
| W4-01, W4-02, W4-03, W4-08 — Trao đổi AI, benchmark, chi phí và kiến trúc | 006 | 60 |
| W4-03, W4-06 — Thu hồi minh chứng và kiểm tra chi phí | 007 | 60 |
| **Tổng tuần 4** | **7 phiên** | **850 (14 giờ 10 phút)** |

Hai phiên liên nhiệm vụ tổng cộng 120 phút được tính một lần theo từng phiên. Lũy kế bốn tuần là **3.185 phút (53 giờ 05 phút)**, với **4/4 tuần** đạt mốc 480 phút. [Worklog tuần 4](../worklogs/week-04-y0unglewis.md) · [SUMMARY](../worklogs/SUMMARY.md) · [Mục chờ xác nhận](../worklogs/README.md#lưu-vết-các-mục-chờ-xác-nhận)


### Bổ sung hậu kiểm W4-07

AI disclosure: `PENDING_APPROVAL` — ChatGPT (mức Medium do sinh viên xác nhận); hỗ trợ đối chiếu và chỉnh tài liệu bàn giao, dọn bản sao evidence và xử lý liên kết. Chưa lưu hai trường cần duyệt.
