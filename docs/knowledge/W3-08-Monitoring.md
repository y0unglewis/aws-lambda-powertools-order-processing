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

## Quy tắc an toàn, xử lý blocker và trạng thái hiện tại

- Mặc định `deploy` và `cleanup` chỉ chạy dry-run; chỉ thay đổi AWS khi có `--apply`.
- Kiểm tra va chạm tên + ownership (Dashboard kiểm tra khớp dòng chính xác marker, `Account`, `Region`, và `period=60`; Alarm kiểm tra ARN đúng `region/account` và đủ tags ownership; không chấp nhận `Metrics` hoặc `ExtendedStatistic`) trước mọi thao tác ghi/xóa; không tự cleanup sau `verify` để giữ tài nguyên phục vụ nghiệm thu.
- **Idempotency `PutMetricAlarm` và an toàn partial deploy:** Script chỉ truyền `Tags` khi tạo mới Alarm và bỏ qua `Tags` khi cập nhật Alarm W3-08 đã tồn tại (tránh lỗi AWS CloudWatch khi cập nhật tags qua `PutMetricAlarm`). Manifest được lưu tăng dần sau từng tài nguyên tạo/cập nhật (`IN_PROGRESS` → `PARTIAL` nếu lỗi giữa chừng kèm `failedStep` và `deployedResources`, hoặc `COMPLETE` khi xong). Nếu deploy chỉ thành công một phần, có thể chạy `--phase cleanup --apply` để xóa sạch đúng các tài nguyên W3-08 đã tạo (cập nhật manifest sang `CLEANED`, chạy lặp idempotent) hoặc chạy lại `--phase deploy --apply` để hoàn tất. Nếu phát hiện va chạm tài nguyên lạ ở bất kỳ tên nào, `cleanup` dừng fail-fast và không xóa tài nguyên nào.
- Nếu Learner Lab trả về mã lỗi phân quyền (`AccessDenied`, `AccessDeniedException`, `UnauthorizedOperation`), script thoát với mã `2` và ghi nhận `W3-08 BLOCKED (Learner Lab)` để báo GVHD; không tạo IAM role/policy thay thế.
- **Trạng thái hiện tại:** **Chưa triển khai và chưa kiểm thử trên AWS Learner Lab.** Mới hoàn thiện mã script, unit/regression tests mock (`tests/test_cloudwatch_monitoring.py`) và tích hợp CI.

## Tham khảo

- [Amazon CloudWatch Dashboards](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/CloudWatch_Dashboards.html)
- [Using Amazon CloudWatch Alarms](https://docs.aws.amazon.com/AmazonCloudWatch/latest/monitoring/AlarmThatSendsEmail.html)
