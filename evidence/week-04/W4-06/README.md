# W4-06 — Minh chứng demo và kiểm tra bổ sung

Sinh viên trực tiếp thực nghiệm và ghi hình trên AWS ngày 31/12/2026. Do chất lượng âm thanh và thời lượng bản ghi ban đầu chưa phù hợp, video nộp được dựng lại bằng phần thuyết minh mới, log thực nghiệm gốc, ảnh AWS Console và biểu đồ benchmark. [Video demo](https://youtu.be/Zi709KuhsOo).

- Learner Lab account `507796976785`, `us-east-1`, demo 31/12/2026. Timestamps và múi giờ được giữ trong log. [Manifest](original/manifests/w4-06-improved-manifest.json).
- Archive `Downloads/W4-06-demo-evidence.tar.gz` có SHA256 `88347F2035EC8D78BAA4F0FB2C1AB1C13BC9CCD0D6D30376D2C66EC5BC910016`, khớp [log CloudShell đầy đủ tải riêng](W4-06-evidence-backup_logs.txt). Có 42 tệp thường, gồm 23 log, 8 script, 4 run ID, 3 state, 3 manifest và 1 checksum index. Đối chiếu lại 42/42 tệp trong `original/` khớp nguyên byte với archive. Khớp 41/41 mục trong [checksum evidence](original/EVIDENCE-SHA256SUMS.txt). Khớp 13/13 mục trong [checksum bundle](original/manifests/SHA256SUMS.txt) với gói `Downloads/W4-06-demo-bundle.tar.gz`.
- `original/` giữ nội dung và mtime từ archive. Các PNG demo gốc được giữ nguyên vị trí. Đã bỏ 11 bản sao trùng byte (5 file chi phí giữ ở W4-03 và 6 log giữ trong `original/logs/`). Hai log rời khác nội dung với bản trong archive được giữ nguyên. Rà trực quan các PNG, quét mẫu secret trong tệp text. Ảnh AWS có thể hiển thị thông tin tài khoản hoặc định danh của chính sinh viên theo chính sách evidence hiện hành.

## Các log rời khác bản trong archive

- [Bản trong archive](original/logs/W4-06-evidence-backup_logs.txt) có 30 bytes, chỉ ghi dòng bắt đầu thu gom log. File được sao chép khi backup đang chạy. Nội dung và checksum nội bộ được giữ nguyên.
- [Bản hoàn chỉnh tải riêng từ CloudShell](W4-06-evidence-backup_logs.txt) có 2.248 bytes, ghi đủ số tệp, SHA256 archive, đường dẫn tải và kết quả `EVIDENCE BACKUP PASS`. Bản đã có ở thư mục W4-06 khớp bản tải trong Downloads, SHA256 `F700559A0051E10D2C50F35FF0D0C245520A0A5C2F277498FC979860EC94F793`.

- [Normal order tải riêng](W4-06-normal-order_logs.txt) và [normal order trong archive](original/logs/W4-06-normal-order_logs.txt): cùng kích thước 850 bytes nhưng khác nội dung; giữ cả hai bản.

## Log và trạng thái demo 31/12

| Kịch bản | Tệp nguồn |
|---|---|
| Triển khai và normal order | [Fresh deploy](original/logs/W4-06-fresh-deploy_logs.txt) · [Stack](original/logs/W4-06-stack-verification_logs.txt) · [Normal](original/logs/W4-06-normal-order_logs.txt) · [Retake](original/logs/W4-06-normal-order-retake_logs.txt) |
| Idempotency | [Duplicate](original/logs/W4-06-duplicate-order_logs.txt) |
| TC09, TC10, TC11 | [Retry](original/logs/W4-06-tc09-retry_logs.txt) · [DLQ](original/logs/W4-06-tc10-dlq_logs.txt) · [Redrive](original/logs/W4-06-tc11-redrive_logs.txt) |
| TC12 attempt 01 INCONCLUSIVE | [Diagnostics](original/logs/W4-06-tc12-attempt01-diagnostics_logs.txt) · [Recovery](original/logs/W4-06-tc12-attempt01-recovery_logs.txt) · [State](original/state/W305-20261231154321-tc12.json) |
| TC12 attempt 02 PASS | [Mixed batch](original/logs/W4-06-tc12-attempt02_logs.txt) · [Timeout khi verify](original/logs/W4-06-tc12-final-recovery_logs.txt) · [Diagnostics sau redrive](original/logs/W4-06-tc12-redrive-diagnostics_logs.txt) · [Khôi phục cấu hình](original/logs/W4-06-tc12-restore-config_logs.txt) |
| TC14 | [Monitoring](original/logs/W4-06-tc14-monitoring_logs.txt) · [State](original/state/W307-20261231164937.json) |

## Ảnh gốc

Ảnh 01–07 ghi lại ngân sách đầu phiên, bundle, môi trường, dry run, triển khai, stack và normal order. Ảnh 30–31 ghi kiểm kê và đóng gói. Ảnh 32–42 là lần kiểm tra bổ sung ngày 01/01 sau demo. Benchmark và cleanup 25/12 thuộc [W4-01](../W4-01/README.md). Ảnh và CSV chi phí được lập chỉ mục tại [W4-03](../W4-03/README.md).

- [W4-06-01-learner-lab-budget-before](W4-06-01-learner-lab-budget-before.png)
- [W4-06-02-bundle-verification](W4-06-02-bundle-verification.png)
- [W4-06-03-environment-verification](W4-06-03-environment-verification.png)
- [W4-06-04-preflight-dry-run](W4-06-04-preflight-dry-run.png)
- [W4-06-05-fresh-deploy](W4-06-05-fresh-deploy.png)
- [W4-06-06-stack-verification](W4-06-06-stack-verification.png)
- [W4-06-07-normal-order](W4-06-07-normal-order.png)
- [W4-06-30-evidence-inventory](W4-06-30-evidence-inventory.png)
- [W4-06-31-evidence-backup](W4-06-31-evidence-backup.png)
- [W4-06-32-lambda-functions](W4-06-32-lambda-functions.png)
- [W4-06-33-api-routes](W4-06-33-api-routes.png)
- [W4-06-34-sqs-queues](W4-06-34-sqs-queues.png)
- [W4-06-35-idempotency-table](W4-06-35-idempotency-table.png)
- [W4-06-36-consumer-log-group](W4-06-36-consumer-log-group.png)
- [W4-06-37-orders-table](W4-06-37-orders-table.png)
- [W4-06-38-cloudwatch-dashboard-list](W4-06-38-cloudwatch-dashboard-list.png)
- [W4-06-39-cloudwatch-alarms](W4-06-39-cloudwatch-alarms.png)
- [W4-06-40-idempotency-result](W4-06-40-idempotency-result.png)
- [W4-06-41-partial-batch-result](W4-06-41-partial-batch-result.png)
- [W4-06-42-cloudwatch-dashboard-metrics](W4-06-42-cloudwatch-dashboard-metrics.png)
