"""TC10 và TC11 trên Learner Lab: kiểm thử DLQ và native SQS redrive có kiểm soát.

TC10 preflight là chỉ đọc. TC11 preflight không kích hoạt redrive nhưng gọi
sqs:ReceiveMessage với VisibilityTimeout=0 trên DLQ để xác minh orderId mục tiêu;
thao tác này không xóa hoặc giữ ẩn message nhưng vẫn làm tăng
ApproximateReceiveCount trên DLQ nên không phải thao tác hoàn toàn chỉ đọc.

Chỉ gửi đúng một message (tc10) hoặc gọi native SQS StartMessageMoveTask (tc11)
khi truyền cờ --apply. Không deploy, không tự đổi cấu hình Lambda/mapping,
không purge queue, không dùng SendMessage thay cho native redrive nếu Learner Lab
chặn quyền.
"""
import argparse
from datetime import datetime, timezone
import json
import re
import sys
import time

try:
    import boto3
    from botocore.config import Config
    from botocore.exceptions import ClientError
except ImportError:  # Cho phép chạy unit test mock cục bộ khi không cài boto3.
    boto3 = None
    Config = None

    class ClientError(Exception):
        def __init__(self, error_response, operation_name="Unknown"):
            super().__init__(str(error_response))
            self.response = error_response
            self.operation_name = operation_name

PREFIX = "lambda-powertools-baseline"
CONSUMER = PREFIX + "-consumer"
TABLE = PREFIX + "-orders"
IDEMPOTENCY_TABLE = "lambda-powertools-improved-idempotency"
TAGS = {"Project": "lambda-powertools-order-processing", "Owner": "y0unglewis"}
ACCESS_DENIED_CODES = frozenset({
    "AccessDenied",
    "AccessDeniedException",
    "UnauthorizedOperation",
    "AWS.SimpleQueueService.AccessDenied",
})
SUPPORTED_FUNCTION_RESPONSE_TYPES = ((), ("ReportBatchItemFailures",))


class RedriveAccessDeniedError(RuntimeError):
    """Lỗi phân quyền khi Learner Lab từ chối API native SQS redrive."""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def is_exact_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def validate_function_response_types(mapping, expected_mode="any"):
    actual = tuple(mapping.get("FunctionResponseTypes") or ())
    if expected_mode == "report-batch-item-failures":
        require(
            actual == ("ReportBatchItemFailures",),
            f"Yêu cầu FunctionResponseTypes=['ReportBatchItemFailures'] nhưng thực tế là {list(actual)}",
        )
    elif expected_mode == "none":
        require(
            actual == (),
            f"Yêu cầu FunctionResponseTypes=[] nhưng thực tế là {list(actual)}",
        )
    elif expected_mode == "any":
        require(
            actual in SUPPORTED_FUNCTION_RESPONSE_TYPES,
            f"FunctionResponseTypes không được hỗ trợ cho W3-04/TC10-TC11: {list(actual)}",
        )
    else:
        raise RuntimeError(f"Chế độ --function-response-mode không hợp lệ: {expected_mode}")
    return list(actual)


def is_access_denied_error(exc):
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return False
    code = response.get("Error", {}).get("Code", "")
    return code in ACCESS_DENIED_CODES


def raise_redrive_client_error(operation, exc):
    response = getattr(exc, "response", {})
    err = response.get("Error", {}) if isinstance(response, dict) else {}
    code = err.get("Code", "Unknown")
    msg = err.get("Message", str(exc))
    if is_access_denied_error(exc):
        print(f"TC11 BLOCKED (Learner Lab) — {operation} bị từ chối quyền: {code}: {msg}", flush=True)
        print("Không dùng SendMessage thay thế cho native redrive; dừng để ghi nhận blocker.", flush=True)
        raise RedriveAccessDeniedError(f"{operation}: {code}: {msg}") from exc
    raise RuntimeError(f"Lỗi AWS API hoặc cấu hình khi gọi {operation} ({code}): {msg}") from exc


def parse_log(raw):
    if not isinstance(raw, str):
        return None
    # Hỗ trợ JSON Logger thuần và JSON bọc bởi Lambda runtime.
    for candidate in (raw.strip(), raw.split("\t", 3)[-1].strip()):
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        if "outcome" in data:
            return data
        nested = data.get("message")
        if isinstance(nested, str):
            try:
                nested = json.loads(nested)
            except ValueError:
                continue
        if isinstance(nested, dict) and "outcome" in nested:
            return nested
    return None


def queue_counts(sqs, url):
    names = [
        "ApproximateNumberOfMessages",
        "ApproximateNumberOfMessagesNotVisible",
        "ApproximateNumberOfMessagesDelayed",
    ]
    attrs = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=names)["Attributes"]
    return {name: int(attrs[name]) for name in names}


def owned(tags):
    return all(tags.get(key) == value for key, value in TAGS.items())


def task_identity_key(task):
    return (
        task.get("StartedTimestamp"),
        task.get("SourceArn"),
        task.get("DestinationArn"),
    )


def identify_redrive_task(
    tasks,
    task_handle,
    source_arn,
    destination_arn,
    pre_existing_handles,
    pre_existing_keys,
    min_started_ms,
    pinned_started_ts=None,
):
    """Xác định duy nhất native redrive task thuộc phiên hiện tại.

    Ưu tiên khớp chính xác TaskHandle khi AWS trả về (thường khi task đang RUNNING).
    Khi task đã hoàn tất và AWS không còn trả về TaskHandle, kết hợp snapshot trước
    khi khởi tạo, ARN nguồn/đích và StartedTimestamp để xác định duy nhất; dừng ngay
    nếu phát hiện nhiều ứng viên khớp.
    """
    handle_matches = [task for task in tasks if task.get("TaskHandle") == task_handle]
    if handle_matches:
        require(len(handle_matches) == 1,
                "Không thể xác định duy nhất redrive task: trùng lặp TaskHandle")
        matched = handle_matches[0]
        require(matched.get("SourceArn") == source_arn
                and matched.get("DestinationArn") == destination_arn,
                "Redrive task khớp TaskHandle nhưng sai SourceArn hoặc DestinationArn")
        started_ts = matched.get("StartedTimestamp")
        if is_exact_int(started_ts):
            if pinned_started_ts is not None:
                require(started_ts == pinned_started_ts,
                        "StartedTimestamp của redrive task không nhất quán giữa các lần truy vấn")
            pinned_started_ts = started_ts
        return matched, pinned_started_ts

    candidates = []
    for task in tasks:
        handle = task.get("TaskHandle")
        if handle:
            # Task đang có TaskHandle khác thuộc về một phiên/task khác.
            continue
        if task.get("SourceArn") != source_arn or task.get("DestinationArn") != destination_arn:
            continue
        started_ts = task.get("StartedTimestamp")
        if not is_exact_int(started_ts):
            continue
        if task_identity_key(task) in pre_existing_keys:
            continue
        if pinned_started_ts is not None:
            if started_ts != pinned_started_ts:
                continue
        elif started_ts < min_started_ms:
            continue
        candidates.append(task)

    if not candidates:
        return None, pinned_started_ts
    require(len(candidates) == 1,
            f"Không thể xác định duy nhất redrive task của phiên hiện tại (có {len(candidates)} ứng viên khớp)")
    matched = candidates[0]
    return matched, matched["StartedTimestamp"]


def peek_single_dlq_message(sqs, dlq_url, expected_order_id, expected_message_id=None, sleep_fn=time.sleep):
    # ReceiveMessage với VisibilityTimeout=0 không xóa và không giữ message ở trạng thái ẩn,
    # nhưng vẫn làm tăng ApproximateReceiveCount (và cập nhật ApproximateFirstReceiveTimestamp
    # nếu là lần nhận đầu trên DLQ) nên không phải thao tác hoàn toàn chỉ đọc.
    for _ in range(5):
        resp = sqs.receive_message(
            QueueUrl=dlq_url,
            MaxNumberOfMessages=1,
            VisibilityTimeout=0,
            WaitTimeSeconds=2,
            AttributeNames=["ApproximateReceiveCount", "SentTimestamp"],
        )
        messages = resp.get("Messages", [])
        if not messages:
            sleep_fn(2)
            continue
        msg = messages[0]
        try:
            body = json.loads(msg["Body"])
        except ValueError as exc:
            raise RuntimeError("Message trong DLQ không phải JSON hợp lệ") from exc
        require(body.get("orderId") == expected_order_id,
                f"Message trong DLQ không khớp orderId mục tiêu: {body.get('orderId')}")
        if expected_message_id is not None:
            require(msg["MessageId"] == expected_message_id,
                    f"MessageId trong DLQ ({msg['MessageId']}) không khớp message đã gửi ({expected_message_id})")
        return msg, body
    raise RuntimeError("Không đọc được message trong DLQ để xác minh phạm vi")


def check_common(args, session=None):
    require(re.fullmatch(r"\d{12}", args.account), "Account ID không hợp lệ")
    require(
        re.fullmatch(r"(?:W304|W401)-\d{14}", args.run_id),
        "Run ID không hợp lệ (cần dạng W304-yyyyMMddHHmmss hoặc W401-yyyyMMddHHmmss)",
    )
    require(re.fullmatch(r"[0-9a-f]{40}", args.git_sha), "Git SHA không hợp lệ")
    require(re.fullmatch(r"[A-Za-z0-9+/]{43}=", args.zip_sha256_base64),
            "Code SHA256 base64 không hợp lệ")

    order_id = args.run_id + "-FAULT"
    if session is None:
        require(boto3 is not None and Config is not None, "Thiếu thư viện boto3/botocore để gọi AWS")
        session = boto3.Session(region_name=args.region)
        config = Config(retries={"total_max_attempts": 1})
    else:
        config = None

    def make_client(service):
        return session.client(service, config=config) if config is not None else session.client(service)

    sts = make_client("sts")
    require(sts.get_caller_identity()["Account"] == args.account, "Sai AWS Account")

    if args.apply:
        mode_label = "APPLY"
    elif args.phase == "tc10":
        mode_label = "PREFLIGHT (chỉ đọc)"
    else:
        mode_label = "PREFLIGHT (không redrive; có ReceiveMessage VisibilityTimeout=0 trên DLQ)"

    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Git SHA:", args.git_sha)
    print("Run ID:", args.run_id)
    if args.run_id.startswith("W401-"):
        print(
            "Lưu ý: tag đóng băng v0.2.0-reliable chỉ chấp nhận ^W3\\d{2}-\\d{14}-FAULT$ "
            "trong readFaultConfig(); trên v0.2.0-reliable phải dùng Run ID dạng W304-yyyyMMddHHmmss."
        )
    print("Phase:", args.phase.upper())
    print("Mode:", mode_label, flush=True)

    lam = make_client("lambda")
    sqs = make_client("sqs")
    logs = make_client("logs")
    ddb = make_client("dynamodb")

    fn = lam.get_function_configuration(FunctionName=CONSUMER)
    require(fn["FunctionArn"] == f"arn:aws:lambda:{args.region}:{args.account}:function:{CONSUMER}",
            "Sai Consumer ARN")
    require(owned(lam.list_tags(Resource=fn["FunctionArn"])["Tags"]), "Sai tags Consumer")
    require(fn["CodeSha256"] == args.zip_sha256_base64, "Sai ZIP đã triển khai")
    require(fn["State"] == "Active" and fn["LastUpdateStatus"] == "Successful",
            "Lambda chưa sẵn sàng")
    require(fn["Role"] == f"arn:aws:iam::{args.account}:role/LabRole", "Sai LabRole")
    require(fn["Runtime"] == "nodejs22.x" and fn["Timeout"] == 10, "Sai runtime/timeout")
    env = fn["Environment"]["Variables"]
    require(env.get("ORDERS_TABLE_NAME") == TABLE
            and env.get("IDEMPOTENCY_TABLE_NAME") == IDEMPOTENCY_TABLE, "Sai bảng dữ liệu")
    require(
        env.get("POWERTOOLS_LOG_LEVEL", "INFO") == "INFO"
        and not env.get("ORDER_TEST_TIMEOUT_DELAY_MS"),
        "Sai cấu hình logger hoặc còn sót ORDER_TEST_TIMEOUT_DELAY_MS",
    )
    print("CodeSHA256:", fn["CodeSha256"])

    for name in (TABLE, IDEMPOTENCY_TABLE):
        table = ddb.describe_table(TableName=name)["Table"]
        require(table["TableStatus"] == "ACTIVE", "Bảng chưa sẵn sàng")
        tags = ddb.list_tags_of_resource(ResourceArn=table["TableArn"])["Tags"]
        require(owned({tag["Key"]: tag["Value"] for tag in tags}), "Sai tags bảng " + name)

    queue_url = sqs.get_queue_url(QueueName=PREFIX + "-queue")["QueueUrl"]
    dlq_url = sqs.get_queue_url(QueueName=PREFIX + "-dlq")["QueueUrl"]
    queue_arn = f"arn:aws:sqs:{args.region}:{args.account}:{PREFIX}-queue"
    dlq_arn = f"arn:aws:sqs:{args.region}:{args.account}:{PREFIX}-dlq"
    source = None
    for url, arn in ((queue_url, queue_arn), (dlq_url, dlq_arn)):
        require(owned(sqs.list_queue_tags(QueueUrl=url).get("Tags", {})), "Sai tags queue")
        attrs = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]
        require(attrs["QueueArn"] == arn and attrs.get("FifoQueue", "false") == "false",
                "Sai queue ARN hoặc loại queue")
        require(attrs.get("SqsManagedSseEnabled") == "true" or attrs.get("KmsMasterKeyId"),
                "Queue chưa xác minh encryption")
        if arn == queue_arn:
            source = attrs

    policy = json.loads(source["RedrivePolicy"])
    max_receive_count = int(policy["maxReceiveCount"])
    require(policy["deadLetterTargetArn"] == dlq_arn and max_receive_count == 5,
            "Sai redrive policy")
    mappings = [mapping for page in lam.get_paginator("list_event_source_mappings").paginate(
        FunctionName=CONSUMER) for mapping in page["EventSourceMappings"]]
    require(len(mappings) == 1, "Số mapping không đúng")
    mapping = mappings[0]
    fn_resp_types = validate_function_response_types(
        mapping,
        getattr(args, "function_response_mode", "any"),
    )
    partial_batch_enabled = fn_resp_types == ["ReportBatchItemFailures"]
    require(mapping["EventSourceArn"] == queue_arn
            and mapping["FunctionArn"] == fn["FunctionArn"]
            and mapping["BatchSize"] == 5
            and mapping["MaximumBatchingWindowInSeconds"] == 0, "Sai mapping W3-04")
    require(int(source["VisibilityTimeout"]) >= 6 * fn["Timeout"] + mapping["MaximumBatchingWindowInSeconds"],
            "Visibility timeout không đủ")
    require(mapping.get("ScalingConfig", {}).get("MaximumConcurrency") == 5
            and lam.get_function_concurrency(FunctionName=CONSUMER).get("ReservedConcurrentExecutions") == 5
            and lam.get_function_concurrency(FunctionName=PREFIX + "-api").get("ReservedConcurrentExecutions") == 2,
            "Sai concurrency so với W2")
    require(mapping["State"] in ("Enabled", "Disabled"), "Mapping đang chuyển trạng thái")
    print("Mapping:", mapping["UUID"], mapping["State"])
    print("VisibilityTimeout:", source["VisibilityTimeout"], "maxReceiveCount:", max_receive_count)
    print("BatchSize:", mapping["BatchSize"], "FunctionResponseTypes:", fn_resp_types)
    print("PartialBatchResponse:", "Enabled" if partial_batch_enabled else "Disabled")

    return {
        "order_id": order_id,
        "env": env,
        "mapping": mapping,
        "function_response_types": fn_resp_types,
        "partial_batch_enabled": partial_batch_enabled,
        "max_receive_count": max_receive_count,
        "queue_url": queue_url,
        "dlq_url": dlq_url,
        "queue_arn": queue_arn,
        "dlq_arn": dlq_arn,
        "sqs": sqs,
        "logs": logs,
        "ddb": ddb,
    }


def _safe_log_row(row):
    safe = {
        key: row.get(key)
        for key in ("orderId", "messageId", "runId", "attempt", "outcome", "errorType", "processingCount")
    }
    for extra_key in ("requestId", "batchSize", "created"):
        if extra_key in row:
            safe[extra_key] = row.get(extra_key)
    return safe


def read_order(ddb, order_id):
    return ddb.get_item(TableName=TABLE, Key={"orderId": {"S": order_id}},
                        ConsistentRead=True).get("Item")


def run_tc10(args, ctx, sleep_fn=time.sleep, monotonic_fn=time.monotonic, time_fn=time.time,
             timeout_seconds=720, check_interval_seconds=10):
    order_id = ctx["order_id"]
    env = ctx["env"]
    sqs = ctx["sqs"]
    logs = ctx["logs"]
    ddb = ctx["ddb"]
    max_receive_count = ctx.get("max_receive_count", 5)
    expected_attempts = set(range(1, max_receive_count + 1))

    require(env.get("ORDER_TEST_FAULT_MODE") == "persistent"
            and env.get("ORDER_TEST_FAULT_ORDER_ID") == order_id,
            "TC10 yêu cầu ORDER_TEST_FAULT_MODE=persistent và đúng ORDER_TEST_FAULT_ORDER_ID")
    print("Fault mode: persistent; target:", order_id)

    require(read_order(ddb, order_id) is None, "Order ID đã tồn tại; không thử lại bằng ID cũ")
    for label, url in (("Orders", ctx["queue_url"]), ("DLQ", ctx["dlq_url"])):
        counts = queue_counts(sqs, url)
        print(label, "initial", counts, flush=True)
        require(not any(counts.values()), "Queue chưa rỗng; dừng để kiểm tra")

    if not args.apply:
        print("TC10 PREFLIGHT PASS — chưa gửi message, chưa nghiệm thu TC10")
        return

    require(ctx["mapping"]["State"] == "Enabled", "Phải bật đúng mapping mới được gửi TC10")
    start_ms = int(time_fn() * 1000)
    event = {
        "orderId": order_id,
        "productId": "PROD-001",
        "quantity": 2,
        "unitPrice": 150000,
        "schemaVersion": 1,
        "submittedAt": datetime.now(timezone.utc).isoformat(),
    }
    message_id = sqs.send_message(QueueUrl=ctx["queue_url"], MessageBody=json.dumps(event))["MessageId"]
    print("Sent one message:", message_id, flush=True)

    deadline = monotonic_fn() + timeout_seconds
    seen = {}
    dlq_ready_checks = 0
    next_check = 0

    while monotonic_fn() < deadline:
        for page in logs.get_paginator("filter_log_events").paginate(
                logGroupName=f"/aws/lambda/{CONSUMER}", startTime=start_ms):
            for entry in page.get("events", []):
                if entry["timestamp"] < start_ms:
                    continue
                row = parse_log(entry["message"])
                if not row or row.get("orderId") != order_id:
                    continue
                require(row.get("runId") == args.run_id,
                        f"Lỗi tương quan TC10: runId không khớp ({row.get('runId')} != {args.run_id})")
                require(row.get("messageId") == message_id,
                        f"Lỗi tương quan TC10: messageId không khớp ({row.get('messageId')} != {message_id})")
                if entry["eventId"] in seen:
                    continue
                safe = _safe_log_row(row)
                seen[entry["eventId"]] = (entry["timestamp"], safe)
                print("CloudWatch", datetime.fromtimestamp(entry["timestamp"] / 1000, timezone.utc).isoformat(),
                      json.dumps(safe), flush=True)

        unexpected_success = [row for _, row in seen.values() if row["outcome"] in ("EXECUTED", "SUCCESS")]
        require(not unexpected_success, "Lỗi TC10: phát hiện ghi nghiệp vụ khi đang bật persistent fault")
        require(read_order(ddb, order_id) is None, "Lỗi TC10: bảng Orders đã có bản ghi khi persistent fault")

        failures = set()
        for _, row in seen.values():
            if row["outcome"] != "FAILED":
                continue
            require(row["errorType"] == "SimulatedPersistentError",
                    f"Lỗi TC10: loại lỗi không đúng kỳ vọng ({row['errorType']})")
            attempt = row["attempt"]
            require(is_exact_int(attempt) and attempt in expected_attempts,
                    f"Lỗi TC10: attempt không nằm trong phạm vi 1..{max_receive_count} ({attempt})")
            failures.add(attempt)

        if failures == expected_attempts and monotonic_fn() >= next_check:
            src_counts = queue_counts(sqs, ctx["queue_url"])
            dlq_counts = queue_counts(sqs, ctx["dlq_url"])
            print("Queue counts:", {"Orders": src_counts, "DLQ": dlq_counts}, flush=True)
            is_in_dlq = (
                not any(src_counts.values())
                and dlq_counts["ApproximateNumberOfMessages"] == 1
                and dlq_counts["ApproximateNumberOfMessagesNotVisible"] == 0
                and dlq_counts["ApproximateNumberOfMessagesDelayed"] == 0
            )
            dlq_ready_checks = dlq_ready_checks + 1 if is_in_dlq else 0
            next_check = monotonic_fn() + check_interval_seconds

        if dlq_ready_checks >= 2:
            require(failures == expected_attempts,
                    f"Lỗi TC10: tập attempt quan sát {sorted(failures)} không khớp 1..{max_receive_count}")
            dlq_msg, _ = peek_single_dlq_message(
                sqs, ctx["dlq_url"], order_id, expected_message_id=message_id, sleep_fn=sleep_fn
            )
            require(read_order(ddb, order_id) is None, "Lỗi TC10: Orders không được tồn tại sau khi vào DLQ")
            times = {}
            for ts, row in sorted(seen.values(), key=lambda pair: pair[0]):
                if row["outcome"] == "FAILED" and is_exact_int(row["attempt"]):
                    times.setdefault(row["attempt"], ts)
            attempts = sorted(times)
            require(attempts == list(range(1, max_receive_count + 1)),
                    f"Lỗi TC10: danh sách attempt {attempts} không khớp [1..{max_receive_count}]")
            print("Observed receives:", attempts)
            print("Observed intervals (seconds):",
                  [(a, b, (times[b] - times[a]) / 1000) for a, b in zip(attempts, attempts[1:])])
            print("DLQ verified message:", json.dumps({
                "messageId": dlq_msg["MessageId"],
                "orderId": order_id,
                "dlqReceiveCount": dlq_msg.get("Attributes", {}).get("ApproximateReceiveCount"),
            }))
            print("Orders item:", None)
            print("TC10 PASS — xác minh lỗi kéo dài, không ghi Orders và message đã chuyển vào DLQ", flush=True)
            return

        sleep_fn(8)

    raise RuntimeError(f"TC10 chưa đủ minh chứng sau {timeout_seconds}s; không tự gửi thêm. Kiểm tra logs/SQS/DLQ.")


def run_tc11(args, ctx, sleep_fn=time.sleep, monotonic_fn=time.monotonic, time_fn=time.time,
             move_timeout_seconds=180, process_timeout_seconds=300, check_interval_seconds=10):
    order_id = ctx["order_id"]
    env = ctx["env"]
    sqs = ctx["sqs"]
    logs = ctx["logs"]
    ddb = ctx["ddb"]

    require(env.get("ORDER_TEST_FAULT_MODE", "off") == "off"
            and not env.get("ORDER_TEST_FAULT_ORDER_ID"),
            "TC11 yêu cầu tắt fault injection (ORDER_TEST_FAULT_MODE=off và xóa ORDER_TEST_FAULT_ORDER_ID)")
    print("Fault mode: off; target cleared")

    require(read_order(ddb, order_id) is None, "Orders đã có bản ghi trước khi redrive; dừng để kiểm tra")
    src_counts = queue_counts(sqs, ctx["queue_url"])
    dlq_counts = queue_counts(sqs, ctx["dlq_url"])
    print("Orders initial", src_counts, flush=True)
    print("DLQ initial", dlq_counts, flush=True)
    require(not any(src_counts.values()), "Source Queue chưa rỗng trước TC11; dừng để kiểm tra")
    require(dlq_counts["ApproximateNumberOfMessages"] == 1
            and dlq_counts["ApproximateNumberOfMessagesNotVisible"] == 0
            and dlq_counts["ApproximateNumberOfMessagesDelayed"] == 0,
            "Phạm vi DLQ không hợp lệ: chỉ cho phép redrive khi DLQ có đúng 1 message sẵn sàng")

    dlq_msg, _ = peek_single_dlq_message(sqs, ctx["dlq_url"], order_id, sleep_fn=sleep_fn)
    pre_redrive_message_id = dlq_msg["MessageId"]
    print("DLQ scope verified:", json.dumps({
        "messageId": pre_redrive_message_id,
        "orderId": order_id,
        "dlqReceiveCount": dlq_msg.get("Attributes", {}).get("ApproximateReceiveCount"),
    }), flush=True)

    if not args.apply:
        print(
            "TC11 PREFLIGHT PASS — đã xác minh phạm vi 1 message trong DLQ "
            "(chưa redrive; ReceiveMessage VisibilityTimeout=0 có thể làm tăng ApproximateReceiveCount trên DLQ)"
        )
        return

    require(ctx["mapping"]["State"] == "Enabled", "Phải bật đúng mapping mới được redrive TC11")

    try:
        pre_tasks = sqs.list_message_move_tasks(SourceArn=ctx["dlq_arn"], MaxResults=10).get("Results", [])
    except ClientError as exc:
        raise_redrive_client_error("sqs:ListMessageMoveTasks", exc)

    active_pre_tasks = [task for task in pre_tasks if task.get("Status") in ("RUNNING", "CANCELLING")]
    require(not active_pre_tasks, "Đang có native redrive task khác hoạt động trên DLQ; dừng để tránh xung đột")
    pre_existing_handles = {task["TaskHandle"] for task in pre_tasks if task.get("TaskHandle")}
    pre_existing_keys = {task_identity_key(task) for task in pre_tasks if is_exact_int(task.get("StartedTimestamp"))}

    before_start_ms = int(time_fn() * 1000)
    min_started_ms = before_start_ms - 5000
    start_ms = before_start_ms

    try:
        redrive = sqs.start_message_move_task(
            SourceArn=ctx["dlq_arn"],
            DestinationArn=ctx["queue_arn"],
            MaxNumberOfMessagesPerSecond=1,
        )
    except ClientError as exc:
        raise_redrive_client_error("sqs:StartMessageMoveTask", exc)

    task_handle = redrive.get("TaskHandle")
    require(isinstance(task_handle, str) and bool(task_handle.strip()),
            "StartMessageMoveTask không trả về TaskHandle hợp lệ")
    require(task_handle not in pre_existing_handles,
            "TaskHandle mới trùng với task đã tồn tại trước khi khởi tạo")
    print("Started native SQS redrive task:", task_handle, flush=True)

    move_deadline = monotonic_fn() + move_timeout_seconds
    move_completed = False
    pinned_started_ts = None
    while monotonic_fn() < move_deadline:
        try:
            tasks = sqs.list_message_move_tasks(SourceArn=ctx["dlq_arn"], MaxResults=10).get("Results", [])
        except ClientError as exc:
            raise_redrive_client_error("sqs:ListMessageMoveTasks", exc)

        matched_task, pinned_started_ts = identify_redrive_task(
            tasks=tasks,
            task_handle=task_handle,
            source_arn=ctx["dlq_arn"],
            destination_arn=ctx["queue_arn"],
            pre_existing_handles=pre_existing_handles,
            pre_existing_keys=pre_existing_keys,
            min_started_ms=min_started_ms,
            pinned_started_ts=pinned_started_ts,
        )

        if matched_task is not None:
            status = matched_task.get("Status")
            moved = matched_task.get("ApproximateNumberOfMessagesMoved")
            to_move = matched_task.get("ApproximateNumberOfMessagesToMove")
            print("Redrive task status:", json.dumps({
                "Status": status,
                "Moved": moved,
                "ToMove": to_move,
                "StartedTimestamp": matched_task.get("StartedTimestamp"),
                "MatchedByHandle": matched_task.get("TaskHandle") == task_handle,
            }), flush=True)
            if status == "COMPLETED":
                require(is_exact_int(moved) and moved == 1,
                        f"Redrive COMPLETED nhưng số message được chuyển không bằng 1 (thực tế: {moved})")
                if to_move is not None:
                    require(is_exact_int(to_move) and to_move == 1,
                            f"Redrive COMPLETED nhưng ApproximateNumberOfMessagesToMove không bằng 1 (thực tế: {to_move})")
                move_completed = True
                break
            if status in ("FAILED", "CANCELLED", "CANCELLING"):
                raise RuntimeError(f"Native SQS redrive thất bại với trạng thái: {status}")
        sleep_fn(5)

    require(move_completed,
            f"Không xác minh được native SQS redrive task của phiên hiện tại COMPLETED trong {move_timeout_seconds}s")

    deadline = monotonic_fn() + process_timeout_seconds
    seen = {}
    empty_checks = 0
    next_check = 0

    while monotonic_fn() < deadline:
        for page in logs.get_paginator("filter_log_events").paginate(
                logGroupName=f"/aws/lambda/{CONSUMER}", startTime=start_ms):
            for entry in page.get("events", []):
                if entry["timestamp"] < start_ms:
                    continue
                row = parse_log(entry["message"])
                if not row or row.get("orderId") != order_id:
                    continue
                require(row.get("runId") == args.run_id,
                        f"Lỗi tương quan TC11: runId không khớp ({row.get('runId')} != {args.run_id})")
                msg_id = row.get("messageId")
                require(isinstance(msg_id, str) and bool(msg_id.strip()),
                        "Lỗi tương quan TC11: thiếu messageId trong CloudWatch Log")
                if entry["eventId"] in seen:
                    continue
                safe = _safe_log_row(row)
                seen[entry["eventId"]] = (entry["timestamp"], safe)
                print("CloudWatch", datetime.fromtimestamp(entry["timestamp"] / 1000, timezone.utc).isoformat(),
                      json.dumps(safe), flush=True)

        failed_after_redrive = [row for _, row in seen.values() if row["outcome"] == "FAILED"]
        if failed_after_redrive:
            raise RuntimeError(
                f"Lỗi TC11: phát hiện xử lý thất bại sau redrive ({failed_after_redrive[0].get('errorType')})"
            )

        executed_ids = set()
        success_ids = set()
        for _, row in seen.values():
            if row["outcome"] in ("EXECUTED", "SUCCESS"):
                require(is_exact_int(row["processingCount"]) and row["processingCount"] == 1,
                        f"Lỗi TC11: processingCount trong log không bằng 1 ({row['processingCount']})")
                if row["outcome"] == "EXECUTED":
                    executed_ids.add(row["messageId"])
                else:
                    success_ids.add(row["messageId"])

        executed_rows = [row for _, row in seen.values() if row["outcome"] == "EXECUTED"]
        has_valid_created = True
        if executed_rows and any("created" in row for row in executed_rows):
            has_valid_created = any(row.get("created") is True for row in executed_rows)
        all_post_ids = executed_ids | success_ids
        require(len(all_post_ids) <= 1,
                f"Lỗi tương quan TC11: EXECUTED và SUCCESS không thuộc cùng một messageId ({sorted(all_post_ids)})")
        common_ids = executed_ids & success_ids
        item = read_order(ddb, order_id)

        if len(common_ids) == 1 and has_valid_created and item:
            post_redrive_message_id = next(iter(common_ids))
            require(item["processingCount"]["N"] == "1" and item["totalAmount"]["N"] == "300000"
                    and item["status"]["S"] == "PROCESSED", "Sai kết quả nghiệp vụ sau redrive")
            if monotonic_fn() >= next_check:
                counts = [queue_counts(sqs, ctx["queue_url"]), queue_counts(sqs, ctx["dlq_url"])]
                print("Queue counts after redrive:", counts, flush=True)
                empty_checks = empty_checks + 1 if all(not any(c.values()) for c in counts) else 0
                next_check = monotonic_fn() + check_interval_seconds
            if empty_checks >= 2:
                print("Redrive message correlation:", json.dumps({
                    "preRedriveMessageId": pre_redrive_message_id,
                    "postRedriveMessageId": post_redrive_message_id,
                    "orderId": order_id,
                    "runId": args.run_id,
                }))
                print("Orders:", json.dumps({key: item[key] for key in
                      ("orderId", "processingCount", "totalAmount", "status")}))
                print("TC11 PASS — xác minh native SQS redrive có kiểm soát và processingCount=1", flush=True)
                return

        sleep_fn(5)

    raise RuntimeError(
        f"TC11 chưa đủ minh chứng sau {process_timeout_seconds}s; kiểm tra CloudWatch Logs, Orders và SQS/DLQ."
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["tc10", "tc11"], required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--zip-sha256-base64", required=True)
    parser.add_argument(
        "--function-response-mode",
        choices=["any", "none", "report-batch-item-failures"],
        default="any",
        help="Kiểm tra FunctionResponseTypes của Event Source Mapping (mặc định: any).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Cho phép gửi 1 message (tc10) hoặc chạy native SQS redrive (tc11); "
             "không có --apply thì tc10 chỉ đọc, còn tc11 xác minh phạm vi DLQ bằng ReceiveMessage VisibilityTimeout=0.",
    )
    args = parser.parse_args()

    try:
        ctx = check_common(args)
        if args.phase == "tc10":
            run_tc10(args, ctx)
        else:
            run_tc11(args, ctx)
    except RedriveAccessDeniedError:
        sys.exit(2)


if __name__ == "__main__":
    main()
