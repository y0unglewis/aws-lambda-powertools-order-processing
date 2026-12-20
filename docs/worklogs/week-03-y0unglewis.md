# Nhật ký công việc — Tuần 3

- Khoảng ngày ghi nhật ký (UTC+7, quy ước nội bộ): 19/12/2026–25/12/2026
- Hạn báo cáo: 25/12/2026
- Mục tiêu tuần: Hoàn thiện retry/DLQ/batch/metrics, security, automation và kiểm thử nâng cao.

## Phiên làm việc

| Mã phiên | Ngày | Mã nhiệm vụ | Phút thực tế | Công việc | Minh chứng |
|---|---|---|---:|---|---|
| w03-y0unglewis-001 | 2026-12-19 | W3-03 | 180 | Triển khai cơ chế giả lập lỗi có kiểm soát (transient/persistent fault injection theo orderId qua biến môi trường), viết tài liệu W3-03-Retry-Backoff, bổ sung unit test (76/76 PASS, 9/9 suites), đóng gói và triển khai Lambda Consumer Improved trên AWS Learner Lab, chạy preflight và kiểm thử TC09 (xác minh 3 lần nhận với khoảng cách 59.427s và 60.612s, processingCount=1), thu thập minh chứng và khôi phục cấu hình cuối phiên | [Issue #20](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/20), commit `9760db8`, [Minh chứng](../../evidence/week-03/W3-03/) |
| w03-y0unglewis-002 | 2026-12-20 | W3-04 | 70 | Triển khai và kiểm thử cơ chế DLQ, native SQS redrive (TC10, TC11); kiểm tra retry khi xảy ra lỗi kéo dài, xác minh message chuyển vào DLQ và xử lý thành công sau redrive. Rà soát, cải thiện script kiểm thử, bổ sung regression tests, thu thập minh chứng và khôi phục cấu hình AWS sau kiểm thử. | [Issue #21](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/21), commit `30923d7`, [Minh chứng](../../evidence/week-03/W3-04/) |
| w03-y0unglewis-003 | 2026-12-20 | W3-05 | 190 | Tích hợp @aws-lambda-powertools/batch 2.37.0 và ReportBatchItemFailures cho Lambda Consumer, cập nhật unit test (80/80 PASS) và CI regression tests; deploy Consumer lên AWS Learner Lab, kiểm thử TC12 (attempt01 ghi nhận split batch, attempt02 PASS với mixed invocation thực tế, retry 1..5 vào DLQ và native redrive phục hồi processingCount=1), kiểm thử all-batch failure (FullBatchFailureError, phân tích payload thiếu schemaVersion/submittedAt, cleanup 3 message test không purge, corrected replay qua API Gateway với 3 HTTP 202 và processingCount=1), tổng hợp minh chứng và khôi phục cấu hình cuối phiên | [Issue #22](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/22), commit `047ba7f`, [Minh chứng](../../evidence/week-03/W3-05/) |

