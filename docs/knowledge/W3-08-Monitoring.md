# W3-08 — CloudWatch Dashboard và Alarms

## Mục tiêu

Tạo và xác minh **một CloudWatch Dashboard** cùng **hai CloudWatch Alarms** phục vụ giám sát custom metrics từ W3-07 và native metrics của Lambda/SQS trong giới hạn ngân sách AWS Learner Lab. Không tạo SNS, không gửi notifications, không tạo Alarm Actions, không tạo IAM role/policy mới và không dùng X-Ray.

## Tài nguyên dự kiến (`scripts/manage_cloudwatch_monitoring.py`)

| Loại | Tên tài nguyên | Cơ chế ownership |
|---|---|---|
| Dashboard | `lambda-powertools-order-processing-monitoring` | Ownership marker `[MANAGED-BY:y0unglewis/lambda-powertools-order-processing/W3-08]` + `Account: <account>` trong text widget và manifest cục bộ |
| Alarm 1 (DLQ) | `lambda-powertools-order-processing-dlq-messages-alarm` | Tags: `Project`, `Owner`, `Task=W3-08`, `ManagedBy=manage_cloudwatch_monitoring` |
| Alarm 2 (Lambda errors) | `lambda-powertools-order-processing-lambda-errors-alarm` | Tags: `Project`, `Owner`, `Task=W3-08`, `ManagedBy=manage_cloudwatch_monitoring` |

## Thiết kế CloudWatch Dashboard

Không sử dụng dimension high-cardinality (`orderId`, `messageId`, `requestId`, `runId`, `timestamp`, `errorMessage`) và **không hardcode** số liệu lịch sử TC14 vào Dashboard.

| Nhóm widget | Namespace | Metrics | Dimension | Statistic | Period |
|---|---|---|---|---|---:|
| Tiếp nhận & xử lý | `OrderProcessing` | `OrdersReceived`, `OrdersProcessed` | `service=order-processing` | `Sum` | `60s` |
| Trùng lặp & xung đột | `OrderProcessing` | `DuplicateOrders`, `OrderConflicts` | `service=order-processing` | `Sum` | `60s` |
| Lỗi & thử lại | `OrderProcessing` | `OrderErrors`, `OrderRetries` | `service=order-processing` | `Sum` | `60s` |
| Thời gian xử lý | `OrderProcessing` | `ProcessingDuration` | `service=order-processing` | `Average` | `60s` |
| Lambda Consumer | `AWS/Lambda` | `Invocations`, `Errors`, `Duration` | `FunctionName=lambda-powertools-baseline-consumer` | `Sum`, `Sum`, `Average` | `60s` |
| SQS Source Queue | `AWS/SQS` | `ApproximateNumberOfMessagesVisible`, `ApproximateNumberOfMessagesNotVisible` | `QueueName=lambda-powertools-baseline-queue` | `Maximum` | `60s` |
| SQS DLQ | `AWS/SQS` | `ApproximateNumberOfMessagesVisible` | `QueueName=lambda-powertools-baseline-dlq` | `Maximum` | `60s` |

### Dữ liệu lịch sử tham chiếu từ TC14 (W3-07)

Dùng để đối chiếu khi chạy `--phase verify` (không hardcode vào Dashboard):

- Run ID: `W307-20261220133509` (`OrderProcessing`, `service=order-processing`)
- `OrdersReceived`: `12`, `OrdersProcessed`: `7`, `DuplicateOrders`: `3`, `OrderErrors`: `2`, `OrderRetries`: `2`
- `OrderConflicts`: không có datapoint trên CloudWatch (`null`, không quy đổi giả sang `0`)
- `ProcessingDuration`: `12` samples, Average `338.1517300833347 ms`

## Thiết kế CloudWatch Alarms

| Alarm | Namespace / Metric | Dimension | Statistic | Ngưỡng | Period / Eval / Datapoints | TreatMissingData | Actions |
|---|---|---|---|---|---|---|---|
| `lambda-powertools-order-processing-dlq-messages-alarm` | `AWS/SQS` / `ApproximateNumberOfMessagesVisible` | `QueueName=lambda-powertools-baseline-dlq` | `Maximum` | `>= 1` | `60s` / `1` / `1` | `notBreaching` | `ActionsEnabled=False`, không SNS |
| `lambda-powertools-order-processing-lambda-errors-alarm` | `AWS/Lambda` / `Errors` | `FunctionName=lambda-powertools-baseline-consumer` | `Sum` | `>= 1` | `60s` / `1` / `1` | `notBreaching` | `ActionsEnabled=False`, không SNS |

### Phân biệt Partial Record Failure, `OrderErrors` và `AWS/Lambda Errors`

- **Partial record failure (`ReportBatchItemFailures`):** Khi batch có cả record thành công lẫn record lỗi, Consumer bắt lỗi từng record và trả `batchItemFailures` chứa `messageId` thất bại. Invocation vẫn kết thúc bình thường.
- **Custom `OrderErrors` (`OrderProcessing`):** Đếm **mỗi record attempt thất bại**, tăng kể cả khi chỉ một phần batch lỗi.
- **Native `AWS/Lambda Errors` (`AWS/Lambda`):** Chỉ tăng khi cả Lambda invocation thất bại (ví dụ `FullBatchFailureError` khi toàn bộ batch lỗi, lỗi cấu hình hoặc timeout). **Không khẳng định partial record failure luôn làm tăng `AWS/Lambda Errors`.**

## Hai mức kiểm chứng và kịch bản tối thiểu

1. **Mức 1 — Cấu hình và dữ liệu lịch sử (`--phase verify`):** Xác minh Dashboard (ownership, 7 nhóm metric, không high-cardinality dims), 2 Alarms (ngưỡng, tags, không SNS/AlarmActions) và đối chiếu datapoints lịch sử (`None` nếu thiếu datapoint).
2. **Mức 2 — Chuyển trạng thái `ALARM` thật bằng một workload duy nhất (không dùng `SetAlarmState`, không direct invoke JSON sai cú pháp):**
   - Không dùng `lambda:Invoke` với payload `{invalid-json`, vì Lambda Invoke API/CLI có thể từ chối JSON không hợp lệ trước khi hàm Lambda được thực thi nên không tạo được minh chứng lỗi runtime thật.
   - Tái sử dụng cơ chế **persistent fault injection** sẵn có của Consumer (không sửa `src/`): `src/config/fault-injection.ts` chấp nhận `ORDER_TEST_FAULT_ORDER_ID` theo mẫu `^W3\d{2}-\d{14}-FAULT$` và `src/handlers/consumer.handler.ts` gọi `processPartialResponse` với `throwOnFullBatchFailure: true`.
   - **Một workload kích hoạt cả hai Alarm:**
     1. Đảm bảo Source Queue và DLQ đều rỗng, bật `ORDER_TEST_FAULT_MODE=persistent` và `ORDER_TEST_FAULT_ORDER_ID=W308-<yyyyMMddHHmmss>-FAULT`, giữ `Event Source Mapping` ở trạng thái `Enabled`, rồi gửi **đúng một message hợp lệ** (đủ `schemaVersion: 1`, `submittedAt`) vào Source Queue.
     2. Do batch chỉ có 1 record và record đó lỗi `SimulatedPersistentError`, Powertools ném `FullBatchFailureError` → tăng `AWS/Lambda Errors >= 1` (`lambda-powertools-order-processing-lambda-errors-alarm` chuyển `ALARM`) đồng thời khối `finally` vẫn flush custom metrics (`OrderErrors`, `OrderRetries`).
     3. Sau 5 lần nhận thất bại (`maxReceiveCount=5`), SQS tự chuyển message đó sang DLQ (`ApproximateNumberOfMessagesVisible >= 1`) → `lambda-powertools-order-processing-dlq-messages-alarm` chuyển `ALARM`, không phát sinh bản ghi nghiệp vụ trong bảng `Orders`.
     4. **Phục hồi:** tắt fault injection (`ORDER_TEST_FAULT_MODE=off`, xóa `ORDER_TEST_FAULT_ORDER_ID`), thực hiện native SQS redrive có kiểm soát → đơn hàng xử lý thành công với `processingCount=1`, DLQ về `0`, tắt `Event Source Mapping`; khi không còn lỗi/message mới, cả hai Alarm tự quay về `OK` (`TreatMissingData=notBreaching`).
   - **Lưu ý tương thích script W3-04:** Không chạy trực tiếp `scripts/test_dlq_tc10_tc11.py` nguyên bản sau khi đã triển khai W3-05, vì script W3-04 kiểm tra `not mapping.get("FunctionResponseTypes")` (môi trường trước khi bật `ReportBatchItemFailures`) và chỉ chấp nhận `--run-id` tiền tố `W304-`. Do đó tái sử dụng cơ chế persistent fault injection của Consumer mà giữ nguyên `ReportBatchItemFailures` và không sửa mã nguồn W3-04 hay Consumer.

## Quy tắc an toàn và xử lý blocker

- Mặc định `deploy` và `cleanup` chỉ chạy dry-run; chỉ thay đổi AWS khi có `--apply`.
- Kiểm tra va chạm tên + ownership (Dashboard kiểm tra khớp dòng chính xác marker, `Account`, `Region`, và `period=60`; Alarm kiểm tra ARN đúng `region/account` và đủ tags ownership; không chấp nhận `Metrics` hoặc `ExtendedStatistic`) trước mọi thao tác ghi/xóa; không tự cleanup sau `verify` để giữ tài nguyên phục vụ nghiệm thu.
- **Idempotency `PutMetricAlarm` và an toàn partial deploy/cleanup:** Script chỉ truyền `Tags` khi tạo mới Alarm và bỏ qua `Tags` khi cập nhật Alarm W3-08 đã tồn tại. Manifest được lưu atomically sau từng tài nguyên (`IN_PROGRESS` → `PARTIAL` nếu lỗi giữa chừng kèm `failedStep` và `deployedResources`, hoặc `COMPLETE` khi xong); `PutDashboard` trả `DashboardValidationMessages` sẽ xác minh lại Dashboard thực tế trước khi ghi manifest và báo lỗi. `cleanup` đối chiếu `deployedResources` với tài nguyên thực tế + ownership trước khi xóa và dừng fail-fast nếu không nhất quán hoặc có va chạm tài nguyên lạ.
- Nếu Learner Lab trả về mã lỗi phân quyền (`AccessDenied`, `AccessDeniedException`, `UnauthorizedOperation`), script thoát với mã `2` và ghi nhận `W3-08 BLOCKED (Learner Lab)` để báo GVHD; không tạo IAM role/policy thay thế.

## Kết quả triển khai và kiểm thử trên AWS Learner Lab (20/12/2026)

- **Môi trường:** Account `507796976785`, Region `us-east-1`
- **Git SHA triển khai monitoring:** `7e5d551221375512fb0f93d0546c6daf39f3c794`
- **Consumer CodeSHA256:** `E5vAYjy521dB+85th5pxgB0tswSX4xJ9ujPXIuuD14I=`
- **Run ID:** `W308-20261220153243`
- **Order ID kiểm thử:** `W308-20261220153243-FAULT`
- **Dashboard:** `lambda-powertools-order-processing-monitoring` (8 widgets: 1 text ownership + 7 metric widgets)
- **Trạng thái nghiệm thu AWS:** `W3-08 ALARM RECOVERY PASS` (`Exit code: 0`), không sử dụng `SetAlarmState`, không cấu hình notification actions.

### 1. Quy trình triển khai

1. **Preflight attempt 01 (phát hiện và khắc phục):** Lần chạy đầu dừng với `RuntimeError: Git SHA không hợp lệ` (`Exit code: 1`); được giữ nguyên tại [W3-08-preflight-attempt01-failed_logs.txt](../../evidence/week-03/W3-08/W3-08-preflight-attempt01-failed_logs.txt) làm minh chứng phát hiện và khắc phục tham số trước khi gọi AWS mutation.
2. **Preflight PASS (`15:13:08 UTC`):** Chế độ chỉ đọc xác nhận `Total dashboards in region: 0`, không va chạm tên Alarm, phát hiện 6 custom metrics trong `OrderProcessing` (`DuplicateOrders`, `OrderErrors`, `OrderRetries`, `OrdersProcessed`, `OrdersReceived`, `ProcessingDuration`) ([log](../../evidence/week-03/W3-08/W3-08-preflight_logs.txt), [ảnh](../../evidence/week-03/W3-08/02-w3-08-preflight.png)).
3. **Deploy dry-run PASS (`15:13:34 UTC`):** Xác nhận kế hoạch tạo mới 1 Dashboard (8 widgets) và 2 Alarms mà chưa thay đổi AWS ([log](../../evidence/week-03/W3-08/W3-08-deploy-dry-run_logs.txt), [ảnh](../../evidence/week-03/W3-08/03-w3-08-deploy-dry-run.png)).
4. **Deploy `--apply` PASS (`15:14:03 UTC`):** Tạo idempotent 1 Dashboard và 2 Alarms, lưu manifest cục bộ tại `/home/cloudshell-user/.w3-08-monitoring-manifest.json` ([log](../../evidence/week-03/W3-08/W3-08-deploy_logs.txt), [ảnh](../../evidence/week-03/W3-08/04-w3-08-monitoring-deployed.png)).
5. **Verification PASS (`15:14:23 UTC`):** Cả Dashboard và 2 Alarms hợp lệ (ban đầu ở trạng thái `INSUFFICIENT_DATA` do mới tạo). Truy vấn 24h lịch sử ghi nhận `OrderProcessing` (`OrdersReceived=12.0`, `OrdersProcessed=7.0`, `DuplicateOrders=3.0`, `OrderConflicts=null`, `OrderErrors=2.0`, `OrderRetries=2.0`, `ProcessingDuration SampleCount=12.0 Average=338.1517300833347`), `AWS/Lambda/Errors` (`datapoints=34`, `Sum=40.0`) và `AWS/SQS/DLQVisible` (`datapoints=1101`, `Maximum=3.0`) ([log](../../evidence/week-03/W3-08/W3-08-verification_logs.txt), [ảnh](../../evidence/week-03/W3-08/05-w3-08-monitoring-verification.png)).

### 2. Kiểm thử bằng lỗi thực tế và quá trình chuyển trạng thái Alarm

- **Alarm test preflight (`15:32:52 UTC`):** Xác minh lại cấu hình monitoring, Consumer `Active`/`Successful` (`FaultMode: off`, `FaultTarget: null`), mapping `Disabled` (`BatchSize: 5`, `ReportBatchItemFailures`), cả hai queue rỗng (`0/0/0`), 2 Alarms đang `OK` ([log](../../evidence/week-03/W3-08/W3-08-alarm-test-preflight_logs.txt), [ảnh](../../evidence/week-03/W3-08/14-w3-08-alarm-test-preflight.png)).
- **Alarm workload (`15:33:50 UTC`):** Bật `ORDER_TEST_FAULT_MODE=persistent` nhắm `W308-20261220153243-FAULT`, bật Event Source Mapping (`Enabled`), gửi 1 message hợp lệ `0c9d6092-bfee-41c5-a6cc-43512820ff4f` ([log](../../evidence/week-03/W3-08/W3-08-alarm-workload_logs.txt), [ảnh](../../evidence/week-03/W3-08/15-w3-08-alarm-workload.png)).
- **Quan sát thực tế ([log](../../evidence/week-03/W3-08/W3-08-alarm-observation_logs.txt)):** Lúc `15:35:27 UTC` message đang xử lý trên source queue (`[0, 1, 0]`, `Orders item: null`, 2 Alarms `OK`); lúc `15:37:08 UTC` `lambda-errors-alarm` đã chuyển `ALARM`; lúc `15:41:13 UTC` message đã vào DLQ (`[1, 0, 0]`, `Orders item: null`).

| Alarm | Metric / Statistic / Threshold | Evaluation | Chuyển `ALARM` (UTC) | Phục hồi `OK` (UTC) |
|---|---|---|---|---|
| `lambda-powertools-order-processing-lambda-errors-alarm` | `AWS/Lambda` / `Errors` / `Sum >= 1` | `1` datapoint / `60s` | `15:35:53` (`15:35:53.795Z`) | `15:45:53` (`15:45:53.796Z`) |
| `lambda-powertools-order-processing-dlq-messages-alarm` | `AWS/SQS` / `ApproximateNumberOfMessagesVisible` / `Maximum >= 1` | `1` datapoint / `60s` | `15:42:37` (`15:42:37.991Z`) | `15:54:37` (`15:54:37.979Z`) |

### 3. Native SQS Redrive và kết quả phục hồi

- **Khởi tạo redrive (`15:50:26 UTC`):** Xác minh đúng `W308-20261220153243-FAULT` trong DLQ, tắt fault mode (`Fault mode: off`), khởi chạy native SQS redrive ([log](../../evidence/week-03/W3-08/W3-08-native-redrive_logs.txt), [ảnh](../../evidence/week-03/W3-08/20-w3-08-native-redrive.png)).
- **Kết quả redrive:** Task mới nhất (`StartedTimestamp: 1797781842871`) đạt `Status: COMPLETED`, `ApproximateNumberOfMessagesMoved: 1`, `ApproximateNumberOfMessagesToMove: 1` ([log](../../evidence/week-03/W3-08/W3-08-redrive-completed_logs.txt), [ảnh](../../evidence/week-03/W3-08/21-w3-08-redrive-completed.png)).
- **Bản ghi DynamoDB Orders sau phục hồi (`16:04:22 UTC`):** `orderId = W308-20261220153243-FAULT`, `productId = PROD-001`, `quantity = 2`, `unitPrice = 150000`, `totalAmount = 300000`, `status = PROCESSED`, `processingCount = 1`, `processedAt = 2026-12-20T15:50:44.148Z` ([log](../../evidence/week-03/W3-08/W3-08-alarm-recovery_logs.txt), [ảnh](../../evidence/week-03/W3-08/22-w3-08-alarm-recovery-verification.png)).

### 4. Kiểm tra trạng thái tài nguyên cuối phiên

- **2 Alarms:** cả `lambda-powertools-order-processing-dlq-messages-alarm` và `lambda-powertools-order-processing-lambda-errors-alarm` đều ở trạng thái `OK`.
- **Queues và Mapping:** Source queue counts `[0, 0, 0]`, DLQ counts `[0, 0, 0]`, Event Source Mapping `Disabled` ([ảnh queues](../../evidence/week-03/W3-08/27-w3-08-final-queues.png)).
- **Tổng kết:** `W3-08 ALARM RECOVERY PASS`, `Exit code: 0`.
- **Ngân sách Learner Lab:** hiển thị `$0/$50` đầu phiên ([ảnh](../../evidence/week-03/W3-08/01-w3-08-lab-budget.png)) và cuối phiên ([ảnh](../../evidence/week-03/W3-08/28-w3-08-final-budget.png)); không khẳng định chi phí thực tế tuyệt đối bằng `0`.
- **Trạng thái sau phiên:** Dashboard và 2 Alarms được giữ lại, chưa cleanup monitoring; Learner Lab đã End Lab.

## Evidence (`evidence/week-03/W3-08/`)

Tổng cộng **28 ảnh PNG** (định dạng gốc PNG hợp lệ, đã sử dụng ảnh 24 và 26 chụp lại) và **11 file log TXT**, không có file rỗng, không có file trùng hậu tố `(1)` và không phát hiện secrets/credentials.

### Logs (11 TXT)

- [W3-08-preflight-attempt01-failed_logs.txt](../../evidence/week-03/W3-08/W3-08-preflight-attempt01-failed_logs.txt) — lỗi `Git SHA không hợp lệ` ở lần chạy đầu.
- [W3-08-preflight_logs.txt](../../evidence/week-03/W3-08/W3-08-preflight_logs.txt) — preflight chỉ đọc PASS.
- [W3-08-deploy-dry-run_logs.txt](../../evidence/week-03/W3-08/W3-08-deploy-dry-run_logs.txt) — kế hoạch tạo 1 Dashboard (8 widgets) và 2 Alarms.
- [W3-08-deploy_logs.txt](../../evidence/week-03/W3-08/W3-08-deploy_logs.txt) — triển khai `--apply` PASS và lưu manifest.
- [W3-08-verification_logs.txt](../../evidence/week-03/W3-08/W3-08-verification_logs.txt) — xác minh cấu hình và datapoints 24h lịch sử.
- [W3-08-alarm-test-preflight_logs.txt](../../evidence/week-03/W3-08/W3-08-alarm-test-preflight_logs.txt) — preflight trước khi chạy workload lỗi.
- [W3-08-alarm-workload_logs.txt](../../evidence/week-03/W3-08/W3-08-alarm-workload_logs.txt) — bật persistent fault, mapping `Enabled`, gửi 1 message.
- [W3-08-alarm-observation_logs.txt](../../evidence/week-03/W3-08/W3-08-alarm-observation_logs.txt) — quan sát lỗi, chuyển `ALARM` và message vào DLQ.
- [W3-08-native-redrive_logs.txt](../../evidence/week-03/W3-08/W3-08-native-redrive_logs.txt) — tắt fault và khởi chạy native SQS redrive.
- [W3-08-redrive-completed_logs.txt](../../evidence/week-03/W3-08/W3-08-redrive-completed_logs.txt) — xác minh task redrive `COMPLETED` (`1/1` message).
- [W3-08-alarm-recovery_logs.txt](../../evidence/week-03/W3-08/W3-08-alarm-recovery_logs.txt) — xác minh DynamoDB, 2 Alarms `OK`, queues rỗng, mapping `Disabled`.

### Ảnh chụp màn hình (28 PNG)

- Đầu phiên & triển khai: [01 budget](../../evidence/week-03/W3-08/01-w3-08-lab-budget.png), [02 preflight](../../evidence/week-03/W3-08/02-w3-08-preflight.png), [03 dry-run](../../evidence/week-03/W3-08/03-w3-08-deploy-dry-run.png), [04 deployed](../../evidence/week-03/W3-08/04-w3-08-monitoring-deployed.png), [05 verify](../../evidence/week-03/W3-08/05-w3-08-monitoring-verification.png).
- Dashboard & metrics trên Console: [06 dashboard list](../../evidence/week-03/W3-08/06-w3-08-dashboard-list.png), [07 dashboard overview](../../evidence/week-03/W3-08/07-w3-08-dashboard-overview.png), [08 custom metrics](../../evidence/week-03/W3-08/08-w3-08-custom-metrics.png), [09 lambda metrics](../../evidence/week-03/W3-08/09-w3-08-lambda-metrics.png), [10 sqs metrics](../../evidence/week-03/W3-08/10-w3-08-sqs-metrics.png).
- Cấu hình & kích hoạt Alarm: [11 alarms list](../../evidence/week-03/W3-08/11-w3-08-alarms-list.png), [12 DLQ alarm config](../../evidence/week-03/W3-08/12-w3-08-dlq-alarm-config.png), [13 Lambda errors alarm config](../../evidence/week-03/W3-08/13-w3-08-lambda-errors-alarm-config.png), [14 alarm test preflight](../../evidence/week-03/W3-08/14-w3-08-alarm-test-preflight.png), [15 alarm workload](../../evidence/week-03/W3-08/15-w3-08-alarm-workload.png), [16 Lambda errors ALARM](../../evidence/week-03/W3-08/16-w3-08-lambda-errors-alarm-triggered.png), [17 Lambda errors history](../../evidence/week-03/W3-08/17-w3-08-lambda-errors-alarm-history.png), [18 DLQ ALARM](../../evidence/week-03/W3-08/18-w3-08-dlq-alarm-triggered.png), [19 DLQ history](../../evidence/week-03/W3-08/19-w3-08-dlq-alarm-history.png).
- Redrive, phục hồi & cuối phiên: [20 native redrive](../../evidence/week-03/W3-08/20-w3-08-native-redrive.png), [21 redrive completed](../../evidence/week-03/W3-08/21-w3-08-redrive-completed.png), [22 recovery verification](../../evidence/week-03/W3-08/22-w3-08-alarm-recovery-verification.png), [23 alarms recovered](../../evidence/week-03/W3-08/23-w3-08-alarms-recovered.png), [24 Lambda alarm recovery history](../../evidence/week-03/W3-08/24-w3-08-lambda-alarm-recovery-history.png), [25 DLQ alarm recovery history](../../evidence/week-03/W3-08/25-w3-08-dlq-alarm-recovery-history.png), [26 final dashboard](../../evidence/week-03/W3-08/26-w3-08-final-dashboard.png), [27 final queues](../../evidence/week-03/W3-08/27-w3-08-final-queues.png), [28 final budget](../../evidence/week-03/W3-08/28-w3-08-final-budget.png).

## Hạn chế và kết luận

- **Hạn chế:**
  1. `OrderConflicts` chưa có datapoint trên CloudWatch (`null`); không diễn giải thiếu datapoint thành số `0` đo được.
  2. Custom metrics (`OrderProcessing` / `OrderErrors`) và native `AWS/Lambda Errors` có ngữ nghĩa khác nhau; partial record failure không đồng nghĩa làm tăng `AWS/Lambda Errors`.
  3. Dashboard hiển thị dữ liệu lịch sử 24h của nhiều workload (ví dụ `AWS/Lambda/Errors = 40.0`, `AWS/SQS/DLQVisible Maximum = 3.0`, các `OrderProcessing` datapoints từ TC14); không quy toàn bộ datapoints cho W3-08.
  4. Trạng thái Alarm `OK` chỉ phản ánh kỳ đánh giá gần nhất không vượt ngưỡng (hoặc `notBreaching` khi thiếu datapoint), không đồng nghĩa mọi lần xử lý trước đó đều thành công.
  5. Không tạo SNS hoặc notification actions nên chưa kiểm thử gửi thông báo cảnh báo.
  6. Ngân sách Learner Lab hiển thị `$0/$50` không khẳng định chi phí thực tế tuyệt đối bằng `0`.
  7. Dashboard và 2 Alarms được giữ lại, chưa cleanup monitoring; Learner Lab đã End Lab.
- **Kết luận:** Đã hoàn tất triển khai và xác minh thực tế 1 CloudWatch Dashboard (8 widgets) cùng 2 Alarms trên AWS Learner Lab; cả hai Alarm đã chuyển `ALARM` từ lỗi thật và tự phục hồi `OK` sau native SQS redrive (`W3-08 ALARM RECOVERY PASS`, `Exit code: 0`). AI Log (`AI-09`, `AI-10`) đã được sinh viên duyệt (`APPROVED`). Chưa đóng Issue #25 cho đến khi nghiệm thu và hợp nhất PR.

## Tham khảo

- [Amazon CloudWatch Dashboards](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Dashboards.html)
- [Using Amazon CloudWatch Alarms](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/AlarmThatSendsEmail.html)
