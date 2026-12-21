# W3-09 — Bảo mật, tích hợp và cố định phiên bản cải tiến

- **Issue:** [#26](https://github.com/y0unglewis/aws-lambda-powertools-order-processing/issues/26)
- **Branch:** `feature/w3-09-security-integration`
- **Trạng thái kiểm thử AWS mới (TC05, TC08, TC15, security audit, tái triển khai và cleanup):** **`NOT_RUN`** (chỉ hoàn thiện mã nguồn, script và kiểm thử mock tại local; chờ sinh viên thực nghiệm trên AWS Learner Lab).
- **Tag phát hành `v0.2.0-reliable`:** **Chưa tạo** — chỉ đề xuất tạo sau khi thực nghiệm AWS thành công và nghiệm thu đầy đủ Issue #26.

## 1. Mục tiêu và phạm vi

- Kiểm tra bảo mật chỉ đọc toàn hệ thống Improved (`scripts/improved_aws.py --phase security-audit`).
- Hoàn thiện tự động hóa deploy, verify, tái triển khai từ source sạch theo Git SHA và cleanup có kiểm soát cho toàn bộ 10 thành phần Improved (API Gateway, API Lambda, Consumer Lambda, SQS source queue & DLQ, DynamoDB Orders & Idempotency, Event Source Mapping, CloudWatch Log Groups, Dashboard và 2 Alarms), tái sử dụng trực tiếp thiết kế từ `scripts/manage_cloudwatch_monitoring.py`.
- Chuẩn bị cơ chế kiểm thử và script AWS cho **TC05** (concurrent duplicate), **TC08** (controlled post-write exception sau ghi `Orders`) và **TC15** (tích hợp các pattern và kiểm soát truy cập).
- Giữ nguyên Baseline `v0.1.0-baseline`, không thêm dịch vụ ngoài phạm vi, không tạo IAM role/policy mới, không dùng X-Ray.

## 2. Cấu hình không nhất quán phát hiện từ stack W2/W3 hiện hữu

1. **Stage throttling API Gateway:** Stack HTTP API tạo ở W2 (`scripts/baseline_aws.py`) chưa cấu hình `DefaultRouteSettings` tường minh nên đang dùng mức mặc định AWS. `scripts/improved_aws.py` thiết lập rõ `ThrottlingBurstLimit = 10`, `ThrottlingRateLimit = 5.0` khi `deploy --apply` và kiểm tra cả `RouteSettings` overrides trong `security-audit`/`verify`.
2. **CloudWatch Log Groups cũ từ W2:** Log groups `/aws/lambda/lambda-powertools-baseline-api` và `/aws/lambda/lambda-powertools-baseline-consumer` chưa có ownership tags `Project`/`Owner` và chưa đặt `retentionInDays` (theo `evidence/week-02/W2-11/W2-11-cleanup-preflight_logs.txt`). Script **không bao giờ tự đổi retention hoặc xóa** log group chưa xác minh ownership. Thay vào đó, cung cấp phase migration riêng `--phase migrate-logs` (mặc định chỉ đọc và xuất `--migration-snapshot`; chỉ gắn ownership tags khi sinh viên xác nhận rõ `--apply --confirm-adopt-log-groups --evidence-saved-ref <PATH> --migration-snapshot <SNAPSHOT>`, không đổi retention, không xóa; nếu không xác minh được hoặc `AccessDenied` thì báo `BLOCKED` và giữ nguyên log groups).
3. **Tên tài nguyên lịch sử và phạm vi W3-08:** Ưu tiên cập nhật tại chỗ stack tiền tố mặc định `--prefix lambda-powertools-baseline` (cùng `--allow-existing-update`) thay vì dựng stack song song vượt giới hạn concurrency Learner Lab (`<= 10`). Khi đã có Dashboard/Alarms do W3-08 quản lý, cần truyền `--monitoring-manifest` để đồng bộ phạm vi mà không tự nhận ownership tài nguyên ngoài dự án.

## 3. Bảo mật và giới hạn least privilege của `LabRole`

Các hạng mục được `scripts/improved_aws.py --phase security-audit` kiểm tra chỉ đọc (không báo PASS nếu bất kỳ kiểm tra bắt buộc nào còn thiếu; phân biệt rõ kiểm tra cấu hình với `liveThrottling429Test: NOT_RUN`):

- Account ID, Region (`us-east-1`/`us-west-2`), ownership tags `Project`/`Owner` và ARN `LabRole`.
- API Gateway HTTP API: tất cả route (`GET /health`, `POST /orders`, `GET /orders/{orderId}`) dùng `AuthorizationType = AWS_IAM`, đúng 1 integration `AWS_PROXY` 2.0 trỏ tới API Lambda của project, endpoint TLS `https://`, `DefaultRouteSettings` (`Burst = 10`, `Rate = 5.0`) và không có `RouteSettings` override vượt mức.
- Lambda: API Lambda resource policy chỉ cho `apigateway.amazonaws.com` với `AWS:SourceArn` và `AWS:SourceAccount`; Consumer Lambda **không có** resource policy ngoài thiết kế; xác minh **không bật Function URL** trên cả API và Consumer; đối chiếu `CodeSha256` của **cả API Lambda và Consumer Lambda**, biến môi trường (`ORDER_TEST_FAULT_MODE=off`, không còn `ORDER_TEST_FAULT_ORDER_ID`), ESM và TTL `expiration` (`86400s`).
- Encryption at rest: SQS source queue và DLQ (`SqsManagedSseEnabled = true` hoặc `KmsMasterKeyId`); DynamoDB Orders và Idempotency (`SSEType` KMS/AES256 hoặc AWS-owned encryption mặc định).
- Concurrency: API `= 2`, Consumer `= 5`, Event Source Mapping `MaximumConcurrency = 5`, tổng reserved concurrency toàn account `<= 10` (giới hạn Learner Lab).
- Dashboard và 2 Alarms: xác minh đúng metrics thực tế (`OrderProcessing`/`service=order-processing`, `AWS/Lambda`, `AWS/SQS`), statistics và ngưỡng.
- Quét secrets (`--phase secret-scan` chạy offline hoặc nằm trong `security-audit`): quét git-tracked files, file mới liên quan, root config (`package.json`, `.env.*`), `evidence/` text và nội dung text bên trong ZIP artifacts; báo `INCOMPLETE` nếu thiếu phạm vi bắt buộc, tuyệt đối không in giá trị secret.

**Giới hạn least privilege của `LabRole`:** AWS Learner Lab chỉ cấp `LabRole` dùng chung và cấm tạo/sửa IAM user/role/policy. Do đó API Lambda và Consumer Lambda không thể tách hai execution role least-privilege riêng biệt cho từng bảng/queue. Biện pháp giảm thiểu gồm xác thực `AWS_IAM` trên HTTP API, không bật Function URL, validate JSON/schema nghiêm ngặt, conditional write `attribute_not_exists(orderId)`, ẩn dữ liệu nhạy cảm trong error logs và giới hạn concurrency.

## 4. Tự động hóa deploy, migration, verify và cleanup (`scripts/improved_aws.py`)

Giữ nguyên toàn bộ cấu hình đã nghiệm thu: `nodejs22.x`, timeout `10s`, memory `256 MB`, concurrency API `= 2` / Consumer `= 5` / ESM `= 5`, `BatchSize = 5`, `MaximumBatchingWindowInSeconds = 0`, `VisibilityTimeout = 60s`, `maxReceiveCount = 5`, `ReportBatchItemFailures`, Idempotency TTL `86400s`, Powertools Logger/Metrics/Batch/Idempotency.

- Mặc định `deploy`, `migrate-logs` và `cleanup` chỉ chạy dry-run; mọi AWS mutation yêu cầu `--apply`.
- Trước mutation đầu tiên, đối chiếu: tổng reserved concurrency toàn account `<= 10`, ESM theo cả Consumer và source queue (và API Lambda không có ESM), DLQ không có source queue ngoài dự án, không có workload đang xử lý, account/region/ownership và checksum cả hai artifact ZIP (`--api-zip-sha256-base64`, `--consumer-zip-sha256-base64` bắt buộc trên `deploy --apply`, `verify`, `security-audit`).
- Manifest cục bộ được lưu **atomically** trước mutation đầu tiên (`IN_PROGRESS`) và checkpoint ngay sau từng API tạo tài nguyên thành công (trước waiter và trước tài nguyên phụ như `CreateIntegration`/`CreateRoute`/`CreateStage`), chuyển `PARTIAL` nếu lỗi giữa chừng để hỗ trợ resume an toàn, và `COMPLETE` khi hoàn tất.
- `cleanup --apply` **không bao giờ gọi `purge_queue`**, không tự redrive, **chỉ xóa queue khi visible, not-visible và delayed counts đều bằng `0` và ổn định**, không in `CLEANUP PASS` nếu queue chưa rỗng, xác minh tài nguyên thực sự biến mất bằng polling hữu hạn trước khi ghi `CLEANED`. Nếu xóa `Orders` hoặc `Idempotency`, **bắt buộc** truyền cả `--confirm-data-destruction` và `--evidence-saved-ref`.
- Hỗ trợ tái triển khai từ source sạch có Git SHA xác định (checkout source/tag → `scripts/package_baseline.py --variant improved` → `scripts/improved_aws.py --phase deploy --apply`).
- Do CloudFormation không mặc định được Learner Lab cho phép với `LabRole`, dự án sử dụng script Python/AWS SDK (`boto3`).

## 5. Kịch bản kiểm thử AWS mới (`scripts/test_w3_09_integration.py`) — `NOT_RUN`

Manifest mỗi lần chạy bắt buộc khớp `account`, `region`, `prefix`, `runId`, `gitSha`, cả hai artifact hashes (`--api-zip-sha256-base64` và `--zip-sha256-base64`) và `targets`.

### TC05 — Concurrent Duplicate (10 yêu cầu đồng thời)

- Gửi đồng thời 10 `POST /orders` thực sự cùng `orderId` (`<run-id>-DUP10`) qua `threading.Barrier` và SigV4, **không tự retry** để không che giấu HTTP `429` hoặc lỗi HTTP khác.
- Chấp nhận không giả định 10 lần gửi luôn tạo đúng 10 Lambda invocations; xử lý hợp lý `IdempotencyAlreadyInProgressError` và SQS retry.
- Kỳ vọng `verify`: 10 HTTP `202 ACCEPTED` đã ký SigV4, `Orders.processingCount = 1`, `totalAmount = 300000`, `payloadFingerprint` khớp, ít nhất `10` `messageId` phân biệt `SUCCESS` và đúng `1` log `EXECUTED(created=true)`, queues rỗng.

### TC08 — Controlled Post-Write Exception sau ghi `Orders`

- Cơ chế fault injection cũ (W3-03/W3-04/W3-05) ném lỗi **trước** Idempotency và trước `Orders` nên **không** dùng để kết luận TC08.
- Đã bổ sung chế độ test-only `ORDER_TEST_FAULT_MODE=post_write_crash` (mặc định `off`, chỉ đọc từ Lambda environment, giới hạn regex `^W3\d{2}-\d{14}-FAULT$` và lần nhận đầu tiên) trong `src/config/fault-injection.ts` và gọi `injectPostWriteFault` ngay sau `repository.saveOnceWithOutcome(order)` bên trong callback `makeIdempotent` (`src/handlers/consumer.handler.ts`).
- `verify` bắt buộc chứng minh chuỗi tương quan cùng `messageId`/`orderId`/`runId` và đúng `requestId` từng invocation: `EXECUTED(attempt=1, created=true)` → `FAILED(attempt=1, SimulatedPostWriteCrashError)` cùng `requestId` lần 1, sau đó `EXECUTED(attempt>=2, created=false)` → `SUCCESS(attempt>=2, created=false)` cùng `requestId` lần retry khác, `processingCount = 1`, payload không đổi, **và bắt buộc có `conflictCheck` đạt chuẩn** (`FullBatchFailureError` với `recordErrors` sanitized `"Order processing failed."`, `IdempotencyValidationError`/`OrderPayloadConflictError`, tương quan `runId`/`orderId`/`messageId`/`requestId`, không rò `existingRecord`/`responseData`/payload, hỗ trợ polling CloudWatch Logs hữu hạn khi `Tail` bị thiếu).
- **Phân biệt rõ:** TC08 mô phỏng **controlled post-write exception**, **không** phải hard runtime crash (như `SIGKILL` hoặc hết bộ nhớ đột ngột).

### TC15 — Integration và Security

- Phân biệt rõ **evidence lịch sử** (đã nghiệm thu ở các task trước) với **kết quả TC15 mới (`NOT_RUN`)**:
  - Evidence lịch sử tái sử dụng tham chiếu: Retry/backoff (`evidence/week-03/W3-03/`), DLQ & native redrive (`evidence/week-03/W3-04/`), Partial Batch Failure (`evidence/week-03/W3-05/`), Powertools Metrics (`evidence/week-03/W3-07/`), Dashboard & Alarms (`evidence/week-03/W3-08/`).
  - Kiểm thử TC15 mới cần chạy trên AWS: request không xác thực bị từ chối `AWS_IAM` (`403` không phải expired token/not found), request SigV4 hợp lệ (`200`/`202`/`404`), input không hợp lệ (`400`), luồng E2E API → SQS → Lambda → DynamoDB (`processingCount = 1`), duplicate và structured logs (`initial created=true` và `duplicate created=false` khác `messageId`), conflict sanitized (`FullBatchFailureError` + `recordErrors` + polling CloudWatch fallback), EMF namespace `OrderProcessing` (`service=order-processing`, `OrdersReceived`/`OrdersProcessed`/`DuplicateOrders`) có polling độ trễ CloudWatch, và `security-audit` toàn diện. Không flood API để cố tạo HTTP `429`.

## 6. Trạng thái tài nguyên từ phiên W3-08

- CloudWatch Dashboard `lambda-powertools-order-processing-monitoring` (8 widgets) và 2 Alarms (`lambda-powertools-order-processing-dlq-messages-alarm`, `lambda-powertools-order-processing-lambda-errors-alarm`) đang được giữ lại, chưa cleanup monitoring.
- Learner Lab đã End Lab sau phiên W3-08; phiên W3-09 cần kiểm tra lại trạng thái thực tế bằng `preflight` và `security-audit` trước khi thực nghiệm hoặc cleanup.

## 7. Tiêu chí nghiệm thu Issue #26

- [ ] Kiểm tra LabRole, API access control/throttling, encryption SQS/DynamoDB, giới hạn concurrency, không secrets; giải thích giới hạn least privilege của LabRole (`NOT_RUN` trên AWS).
- [ ] Script deploy/verify/cleanup toàn bộ Improved và tái triển khai từ source/tag sạch trên Learner Lab; README có hướng dẫn deploy/cleanup (`READY_LOCAL`, chưa chạy AWS).
- [ ] Kiểm thử TC05 và TC08 trên AWS thật (`NOT_RUN` trên AWS; unit/mock tests local đã PASS).
- [ ] Kiểm thử tích hợp TC15 trên AWS thật (`NOT_RUN` trên AWS; mock tests local đã PASS).
- [ ] Cố định tag `v0.2.0-reliable`, lưu evidence, worklog, AI log và cleanup sau khi nghiệm thu đầy đủ (`PENDING`).
