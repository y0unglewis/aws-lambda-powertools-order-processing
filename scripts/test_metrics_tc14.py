"""TC14 trên Learner Lab: kiểm thử Powertools Metrics và CloudWatch EMF/Metrics.

Quản lý 5 phase qua --phase preflight|deploy|run|verify|cleanup:
- preflight: chỉ đọc; kiểm tra account, region, tags, LabRole, encryption, queues,
  concurrency, mapping, fault config, artifact hash và 7 đơn mục tiêu chưa tồn tại.
- deploy: yêu cầu --apply và --zip; cập nhật Consumer code khi mapping Disabled,
  chờ hoàn tất và đối chiếu CodeSha256.
- run: yêu cầu --apply; cấu hình transient fault cho đúng orderId thuộc run hiện tại,
  bật mapping, gửi 7 đơn wave 1 (6 hợp lệ + 1 transient), chờ xử lý xong rồi gửi
  3 duplicate wave 2 của đơn OK1; lưu manifest cục bộ theo run ID (không lưu credentials).
- verify: chỉ đọc; không gửi thêm message hoặc thay đổi AWS; đối chiếu DynamoDB,
  structured logs, EMF và CloudWatch GetMetricStatistics thật trong time window của run.
  Không coi thiếu datapoint là số 0.
- cleanup: yêu cầu --apply; tắt fault injection, disable mapping, xác minh trạng thái
  cuối. Không purge queue hoặc xóa tài nguyên AWS.
"""
import argparse
import base64
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
import time

try:
    import boto3
    from botocore.config import Config
    from botocore.exceptions import ClientError
except ImportError:  # Cho phép chạy unit/regression test mock cục bộ khi không cài boto3.
    boto3 = None
    Config = None

    class ClientError(Exception):
        def __init__(self, error_response, operation_name="Unknown"):
            super().__init__(str(error_response))
            self.response = error_response
            self.operation_name = operation_name

PREFIX = "lambda-powertools-baseline"
API_FUNCTION = PREFIX + "-api"
CONSUMER = PREFIX + "-consumer"
TABLE = PREFIX + "-orders"
IDEMPOTENCY_TABLE = "lambda-powertools-improved-idempotency"
TAGS = {"Project": "lambda-powertools-order-processing", "Owner": "y0unglewis"}

METRICS_NAMESPACE = "OrderProcessing"
METRICS_SERVICE_NAME = "order-processing"
FORBIDDEN_DIMENSIONS = frozenset({
    "orderId",
    "messageId",
    "requestId",
    "runId",
    "timestamp",
    "errorMessage",
})
COUNT_METRICS = (
    "OrdersReceived",
    "OrdersProcessed",
    "DuplicateOrders",
    "OrderErrors",
    "OrderRetries",
    "OrderConflicts",
)
DURATION_METRIC = "ProcessingDuration"
REQUIRED_DATAPOINT_METRICS = (
    "OrdersReceived",
    "OrdersProcessed",
    "DuplicateOrders",
    "OrderErrors",
    "OrderRetries",
    DURATION_METRIC,
)
EXPECTED_TC14 = {
    "OrdersReceived": 12,
    "OrdersProcessed": 7,
    "DuplicateOrders": 3,
    "OrderErrors": 2,
    "OrderRetries": 2,
    "OrderConflicts": 0,
}
ACCESS_DENIED_CODES = frozenset({
    "AccessDenied",
    "AccessDeniedException",
    "UnauthorizedOperation",
    "AWS.SimpleQueueService.AccessDenied",
})


class MetricsAccessDeniedError(RuntimeError):
    """Lỗi phân quyền khi Learner Lab từ chối thao tác AWS API trong TC14."""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def is_exact_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def is_access_denied_error(exc):
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return False
    code = response.get("Error", {}).get("Code", "")
    return code in ACCESS_DENIED_CODES


def handle_client_error(operation, exc):
    response = getattr(exc, "response", {})
    err = response.get("Error", {}) if isinstance(response, dict) else {}
    code = err.get("Code", "Unknown")
    msg = err.get("Message", str(exc))
    if is_access_denied_error(exc):
        print(f"TC14 BLOCKED (Learner Lab) — {operation} bị từ chối quyền: {code}: {msg}", flush=True)
        raise MetricsAccessDeniedError(f"{operation}: {code}: {msg}") from exc
    raise RuntimeError(f"Lỗi AWS API hoặc cấu hình khi gọi {operation} ({code}): {msg}") from exc


def call_aws(operation, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ClientError as exc:
        handle_client_error(operation, exc)


def owned(tags):
    return all(tags.get(key) == value for key, value in TAGS.items())


def sha256_base64(path):
    digest = hashlib.sha256(Path(path).read_bytes()).digest()
    return base64.b64encode(digest).decode("ascii")


def verify_zip_artifact(zip_path, expected_sha_b64):
    path = Path(zip_path)
    require(path.is_file(), f"Không tìm thấy artifact ZIP: {zip_path}")
    actual = sha256_base64(path)
    require(actual == expected_sha_b64,
            f"SHA256 artifact không khớp ({actual} != {expected_sha_b64})")
    return actual


def target_order_ids(run_id):
    valid_ids = [f"{run_id}-OK{i}" for i in range(1, 7)]
    fault_id = f"{run_id}-FAULT"
    return {
        "valid": valid_ids,
        "fault": fault_id,
        "duplicate_target": valid_ids[0],
        "all": valid_ids + [fault_id],
    }


def make_order_payload(order_id, product_id="PROD-001", quantity=2, unit_price=150000):
    return {
        "orderId": order_id,
        "productId": product_id,
        "quantity": quantity,
        "unitPrice": unit_price,
        "schemaVersion": 1,
        "submittedAt": datetime.now(timezone.utc).isoformat(),
    }


def queue_counts(sqs, url):
    names = [
        "ApproximateNumberOfMessages",
        "ApproximateNumberOfMessagesNotVisible",
        "ApproximateNumberOfMessagesDelayed",
    ]
    attrs = call_aws(
        "sqs:GetQueueAttributes",
        sqs.get_queue_attributes,
        QueueUrl=url,
        AttributeNames=names,
    )["Attributes"]
    return {name: int(attrs[name]) for name in names}


def read_order(ddb, order_id):
    return call_aws(
        "dynamodb:GetItem",
        ddb.get_item,
        TableName=TABLE,
        Key={"orderId": {"S": order_id}},
        ConsistentRead=True,
    ).get("Item")


def parse_json_payload(raw):
    # Hỗ trợ JSON thuần từ stdout và dòng JSON bọc bởi Lambda runtime.
    for candidate in (raw.strip(), raw.split("\t", 3)[-1].strip()):
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if isinstance(data, dict):
            return data
    return None


def parse_structured_log(raw):
    data = parse_json_payload(raw)
    if not data:
        return None
    if "outcome" in data:
        return data
    nested = data.get("message")
    if isinstance(nested, str):
        try:
            nested = json.loads(nested)
        except ValueError:
            return None
        if isinstance(nested, dict) and "outcome" in nested:
            return nested
    return None


def parse_emf_log(raw):
    data = parse_json_payload(raw)
    if not data:
        return None
    aws_meta = data.get("_aws")
    if isinstance(aws_meta, dict) and isinstance(aws_meta.get("CloudWatchMetrics"), list):
        return data
    return None


def validate_emf_envelope(emf):
    cw_metrics = emf.get("_aws", {}).get("CloudWatchMetrics", [])
    require(len(cw_metrics) == 1, "EMF phải chứa đúng 1 khối CloudWatchMetrics")
    block = cw_metrics[0]
    require(block.get("Namespace") == METRICS_NAMESPACE,
            f"Sai EMF Namespace: {block.get('Namespace')} (kỳ vọng {METRICS_NAMESPACE})")
    dims = block.get("Dimensions")
    require(isinstance(dims, list), f"Sai EMF Dimensions: {dims}")
    all_dim_keys = {key for group in dims if isinstance(group, list) for key in group}
    for forbidden in FORBIDDEN_DIMENSIONS:
        require(forbidden not in all_dim_keys,
                f"Phát hiện metric dimension bị cấm trong EMF: {forbidden}")
        require(forbidden not in emf,
                f"Phát hiện thuộc tính cardinality cao ở top-level EMF: {forbidden}")
    require(dims == [["service"]],
            f"Sai EMF Dimensions: {dims} (kỳ vọng [['service']])")
    require(emf.get("service") == METRICS_SERVICE_NAME,
            f"Sai giá trị dimension service: {emf.get('service')}")
    return block


def metric_values_from_emf(emf, name):
    raw = emf.get(name)
    if raw is None:
        return []
    values = raw if isinstance(raw, list) else [raw]
    for value in values:
        require(isinstance(value, (int, float)) and not isinstance(value, bool),
                f"Giá trị metric không hợp lệ trong EMF cho {name}: {value}")
    return values


def manifest_path(state_dir, run_id):
    return Path(state_dir) / f"{run_id}.json"


def save_manifest(state_dir, run_id, data):
    directory = Path(state_dir)
    directory.mkdir(parents=True, exist_ok=True)
    path = manifest_path(state_dir, run_id)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def load_manifest(state_dir, run_id):
    path = manifest_path(state_dir, run_id)
    require(path.is_file(), f"Không tìm thấy manifest cho run {run_id}: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def make_session(region, session=None):
    if session is not None:
        return session, None
    require(boto3 is not None and Config is not None, "Thiếu thư viện boto3/botocore để gọi AWS")
    return boto3.Session(region_name=region), Config(retries={"total_max_attempts": 1})


def make_client(session, config, service):
    return session.client(service, config=config) if config is not None else session.client(service)


def wait_lambda_ready(lam, sleep_fn=time.sleep, monotonic_fn=time.monotonic, timeout_seconds=180):
    deadline = monotonic_fn() + timeout_seconds
    while monotonic_fn() < deadline:
        cfg = call_aws("lambda:GetFunctionConfiguration", lam.get_function_configuration, FunctionName=CONSUMER)
        status = cfg.get("LastUpdateStatus")
        state = cfg.get("State")
        if state == "Active" and status == "Successful":
            return cfg
        require(status != "Failed", f"Lambda update thất bại: {cfg.get('LastUpdateStatusReason')}")
        sleep_fn(3)
    raise RuntimeError(f"Lambda chưa trở về Active/Successful sau {timeout_seconds}s")


def wait_mapping_state(lam, uuid, target_state, sleep_fn=time.sleep, monotonic_fn=time.monotonic,
                       timeout_seconds=120):
    deadline = monotonic_fn() + timeout_seconds
    while monotonic_fn() < deadline:
        mapping = call_aws("lambda:GetEventSourceMapping", lam.get_event_source_mapping, UUID=uuid)
        state = mapping.get("State")
        if state == target_state:
            return mapping
        sleep_fn(3)
    raise RuntimeError(f"Event Source Mapping chưa đạt trạng thái {target_state} sau {timeout_seconds}s")


def update_consumer_fault_env(lam, mode, fault_order_id=None, sleep_fn=time.sleep, monotonic_fn=time.monotonic):
    cfg = call_aws("lambda:GetFunctionConfiguration", lam.get_function_configuration, FunctionName=CONSUMER)
    env = dict(cfg.get("Environment", {}).get("Variables", {}))
    env["ORDER_TEST_FAULT_MODE"] = mode
    if mode == "off":
        env.pop("ORDER_TEST_FAULT_ORDER_ID", None)
    else:
        require(bool(fault_order_id), "Thiếu fault_order_id khi bật chế độ fault")
        env["ORDER_TEST_FAULT_ORDER_ID"] = fault_order_id
    call_aws(
        "lambda:UpdateFunctionConfiguration",
        lam.update_function_configuration,
        FunctionName=CONSUMER,
        Environment={"Variables": env},
    )
    return wait_lambda_ready(lam, sleep_fn=sleep_fn, monotonic_fn=monotonic_fn)


def inspect_environment(args, session=None, require_code_hash=True, require_fault_off=False):
    require(re.fullmatch(r"\d{12}", args.account), "Account ID không hợp lệ")
    require(re.fullmatch(r"W307-\d{14}", args.run_id), "Run ID không hợp lệ (cần dạng W307-yyyyMMddHHmmss)")
    require(re.fullmatch(r"[0-9a-f]{40}", args.git_sha), "Git SHA không hợp lệ")
    require(re.fullmatch(r"[A-Za-z0-9+/]{43}=", args.zip_sha256_base64),
            "Code SHA256 base64 không hợp lệ")

    sess, config = make_session(args.region, session)
    sts = make_client(sess, config, "sts")
    account = call_aws("sts:GetCallerIdentity", sts.get_caller_identity)["Account"]
    require(account == args.account, "Sai AWS Account")

    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Git SHA:", args.git_sha)
    print("Run ID:", args.run_id)
    print("Phase:", args.phase.upper())
    print("Apply:", bool(args.apply), flush=True)

    lam = make_client(sess, config, "lambda")
    sqs = make_client(sess, config, "sqs")
    logs = make_client(sess, config, "logs")
    ddb = make_client(sess, config, "dynamodb")
    cw = make_client(sess, config, "cloudwatch")

    fn = call_aws("lambda:GetFunctionConfiguration", lam.get_function_configuration, FunctionName=CONSUMER)
    expected_arn = f"arn:aws:lambda:{args.region}:{args.account}:function:{CONSUMER}"
    require(fn["FunctionArn"] == expected_arn, "Sai Consumer ARN")
    tags = call_aws("lambda:ListTags", lam.list_tags, Resource=fn["FunctionArn"])["Tags"]
    require(owned(tags), "Sai tags Consumer")
    require(fn["State"] == "Active" and fn["LastUpdateStatus"] == "Successful", "Lambda chưa sẵn sàng")
    require(fn["Role"] == f"arn:aws:iam::{args.account}:role/LabRole", "Sai LabRole")
    require(fn["Runtime"] == "nodejs22.x" and fn["Timeout"] == 10, "Sai runtime/timeout")
    if require_code_hash:
        require(fn["CodeSha256"] == args.zip_sha256_base64,
                f"Sai CodeSha256 đã triển khai ({fn['CodeSha256']} != {args.zip_sha256_base64})")

    env = fn.get("Environment", {}).get("Variables", {})
    require(env.get("ORDERS_TABLE_NAME") == TABLE
            and env.get("IDEMPOTENCY_TABLE_NAME") == IDEMPOTENCY_TABLE, "Sai bảng dữ liệu")
    require(env.get("POWERTOOLS_LOG_LEVEL", "INFO") == "INFO", "Sai cấu hình logger")
    if require_fault_off:
        require(env.get("ORDER_TEST_FAULT_MODE", "off") == "off"
                and not env.get("ORDER_TEST_FAULT_ORDER_ID"),
                "Yêu cầu ORDER_TEST_FAULT_MODE=off và không còn ORDER_TEST_FAULT_ORDER_ID")

    for name in (TABLE, IDEMPOTENCY_TABLE):
        table = call_aws("dynamodb:DescribeTable", ddb.describe_table, TableName=name)["Table"]
        require(table["TableStatus"] == "ACTIVE", f"Bảng {name} chưa sẵn sàng")
        ddb_tags = call_aws(
            "dynamodb:ListTagsOfResource",
            ddb.list_tags_of_resource,
            ResourceArn=table["TableArn"],
        )["Tags"]
        require(owned({tag["Key"]: tag["Value"] for tag in ddb_tags}), "Sai tags bảng " + name)

    queue_url = call_aws("sqs:GetQueueUrl", sqs.get_queue_url, QueueName=PREFIX + "-queue")["QueueUrl"]
    dlq_url = call_aws("sqs:GetQueueUrl", sqs.get_queue_url, QueueName=PREFIX + "-dlq")["QueueUrl"]
    queue_arn = f"arn:aws:sqs:{args.region}:{args.account}:{PREFIX}-queue"
    dlq_arn = f"arn:aws:sqs:{args.region}:{args.account}:{PREFIX}-dlq"
    source = None
    for url, arn in ((queue_url, queue_arn), (dlq_url, dlq_arn)):
        qtags = call_aws("sqs:ListQueueTags", sqs.list_queue_tags, QueueUrl=url).get("Tags", {})
        require(owned(qtags), "Sai tags queue")
        attrs = call_aws(
            "sqs:GetQueueAttributes",
            sqs.get_queue_attributes,
            QueueUrl=url,
            AttributeNames=["All"],
        )["Attributes"]
        require(attrs["QueueArn"] == arn and attrs.get("FifoQueue", "false") == "false",
                "Sai queue ARN hoặc loại queue")
        require(attrs.get("SqsManagedSseEnabled") == "true" or attrs.get("KmsMasterKeyId"),
                "Queue chưa xác minh encryption")
        if arn == queue_arn:
            source = attrs

    policy = json.loads(source["RedrivePolicy"])
    max_receive_count = int(policy["maxReceiveCount"])
    require(policy["deadLetterTargetArn"] == dlq_arn and max_receive_count == 5, "Sai redrive policy")

    mappings = [
        mapping
        for page in call_aws(
            "lambda:ListEventSourceMappings",
            lambda: lam.get_paginator("list_event_source_mappings").paginate(FunctionName=CONSUMER),
        )
        for mapping in page["EventSourceMappings"]
    ]
    require(len(mappings) == 1, "Số mapping không đúng")
    mapping = mappings[0]
    response_types = mapping.get("FunctionResponseTypes") or []
    require(mapping["EventSourceArn"] == queue_arn
            and mapping["FunctionArn"] == fn["FunctionArn"]
            and "ReportBatchItemFailures" in response_types
            and mapping["BatchSize"] == 5
            and mapping["MaximumBatchingWindowInSeconds"] == 0,
            "Sai cấu hình mapping: cần ReportBatchItemFailures, BatchSize=5, BatchingWindow=0")
    require(int(source["VisibilityTimeout"]) >= 6 * fn["Timeout"] + mapping["MaximumBatchingWindowInSeconds"],
            "Visibility timeout không đủ")
    consumer_conc = call_aws(
        "lambda:GetFunctionConcurrency",
        lam.get_function_concurrency,
        FunctionName=CONSUMER,
    ).get("ReservedConcurrentExecutions")
    api_conc = call_aws(
        "lambda:GetFunctionConcurrency",
        lam.get_function_concurrency,
        FunctionName=API_FUNCTION,
    ).get("ReservedConcurrentExecutions")
    require(mapping.get("ScalingConfig", {}).get("MaximumConcurrency") == 5
            and consumer_conc == 5
            and api_conc == 2,
            "Sai concurrency so với giới hạn Lab")
    require(mapping["State"] in ("Enabled", "Disabled"), "Mapping đang chuyển trạng thái")

    print("CodeSHA256:", fn["CodeSha256"])
    print("FaultMode:", env.get("ORDER_TEST_FAULT_MODE", "off"))
    print("Mapping:", mapping["UUID"], mapping["State"], "BatchSize:", mapping["BatchSize"])

    return {
        "orders": target_order_ids(args.run_id),
        "fn": fn,
        "env": env,
        "mapping": mapping,
        "max_receive_count": max_receive_count,
        "queue_url": queue_url,
        "dlq_url": dlq_url,
        "lam": lam,
        "sqs": sqs,
        "logs": logs,
        "ddb": ddb,
        "cw": cw,
    }


def require_queues_empty(sqs, queue_url, dlq_url, label="initial"):
    for name, url in (("Orders", queue_url), ("DLQ", dlq_url)):
        counts = queue_counts(sqs, url)
        print(name, label, counts, flush=True)
        require(not any(counts.values()), f"Queue {name} chưa rỗng ({counts}); dừng để kiểm tra")


def require_orders_absent(ddb, order_ids):
    for oid in order_ids:
        require(read_order(ddb, oid) is None, f"Order ID đã tồn tại ({oid}); không dùng lại Run ID cũ")


def run_preflight(args, ctx):
    if args.zip:
        actual_hash = verify_zip_artifact(args.zip, args.zip_sha256_base64)
        print("Verified local ZIP SHA256:", actual_hash)
    require_queues_empty(ctx["sqs"], ctx["queue_url"], ctx["dlq_url"], "preflight")
    require_orders_absent(ctx["ddb"], ctx["orders"]["all"])
    print("TC14 PREFLIGHT PASS — chỉ đọc, đã xác minh toàn bộ điều kiện an toàn")


def run_deploy(args, ctx, sleep_fn=time.sleep, monotonic_fn=time.monotonic):
    require(args.apply, "Phase deploy yêu cầu cờ --apply")
    require(bool(args.zip), "Phase deploy yêu cầu đường dẫn artifact --zip")
    require(ctx["mapping"]["State"] == "Disabled", "Mapping phải ở trạng thái Disabled trước khi deploy")
    require_queues_empty(ctx["sqs"], ctx["queue_url"], ctx["dlq_url"], "pre-deploy")
    verify_zip_artifact(args.zip, args.zip_sha256_base64)

    zip_bytes = Path(args.zip).read_bytes()
    call_aws(
        "lambda:UpdateFunctionCode",
        ctx["lam"].update_function_code,
        FunctionName=CONSUMER,
        ZipFile=zip_bytes,
    )
    updated = wait_lambda_ready(ctx["lam"], sleep_fn=sleep_fn, monotonic_fn=monotonic_fn)
    require(updated["CodeSha256"] == args.zip_sha256_base64,
            f"CodeSha256 sau deploy không khớp ({updated['CodeSha256']} != {args.zip_sha256_base64})")
    print("TC14 DEPLOY PASS — CodeSha256:", updated["CodeSha256"])


def fetch_structured_logs(logs, start_ms, end_ms=None):
    kwargs = {"logGroupName": f"/aws/lambda/{CONSUMER}", "startTime": start_ms}
    if end_ms is not None:
        kwargs["endTime"] = end_ms
    pages = call_aws(
        "logs:FilterLogEvents",
        lambda: list(logs.get_paginator("filter_log_events").paginate(**kwargs)),
    )
    events = []
    for page in pages:
        events.extend(page.get("events", []))
    return events


def run_workload(args, ctx, sleep_fn=time.sleep, monotonic_fn=time.monotonic, time_fn=time.time,
                 wave1_timeout=720, wave2_timeout=180, check_interval=10):
    require(args.apply, "Phase run yêu cầu cờ --apply")
    orders = ctx["orders"]
    sqs = ctx["sqs"]
    ddb = ctx["ddb"]
    logs = ctx["logs"]
    lam = ctx["lam"]

    require_queues_empty(sqs, ctx["queue_url"], ctx["dlq_url"], "pre-run")
    require_orders_absent(ddb, orders["all"])

    update_consumer_fault_env(
        lam,
        mode="transient",
        fault_order_id=orders["fault"],
        sleep_fn=sleep_fn,
        monotonic_fn=monotonic_fn,
    )
    call_aws(
        "lambda:UpdateEventSourceMapping",
        lam.update_event_source_mapping,
        UUID=ctx["mapping"]["UUID"],
        Enabled=True,
    )
    wait_mapping_state(lam, ctx["mapping"]["UUID"], "Enabled", sleep_fn=sleep_fn, monotonic_fn=monotonic_fn)

    start_ms = int(time_fn() * 1000)
    wave1_ids = {}
    for oid in orders["all"]:
        body = make_order_payload(oid)
        resp = call_aws(
            "sqs:SendMessage",
            sqs.send_message,
            QueueUrl=ctx["queue_url"],
            MessageBody=json.dumps(body),
        )
        wave1_ids[oid] = resp["MessageId"]
    print("Sent Wave 1 (7 unique orders):", json.dumps(wave1_ids), flush=True)

    # Chờ toàn bộ 7 đơn wave 1 hoàn tất (6 đơn OK + 1 đơn FAULT retry qua lượt 1-2 rồi thành công >= 3).
    deadline1 = monotonic_fn() + wave1_timeout
    empty_checks = 0
    next_check = 0
    wave1_done = False
    while monotonic_fn() < deadline1:
        raw_events = fetch_structured_logs(logs, start_ms)
        fault_failed = set()
        fault_succeeded = False
        for entry in raw_events:
            row = parse_structured_log(entry["message"])
            if not row or row.get("orderId") != orders["fault"]:
                continue
            if row.get("messageId") != wave1_ids[orders["fault"]]:
                continue
            if row.get("outcome") == "FAILED" and row.get("errorType") == "SimulatedTransientError":
                if is_exact_int(row.get("attempt")):
                    fault_failed.add(row["attempt"])
            if row.get("outcome") == "SUCCESS" and is_exact_int(row.get("attempt")) and row["attempt"] >= 3:
                fault_succeeded = True

        all_items = [read_order(ddb, oid) for oid in orders["all"]]
        if all(all_items) and {1, 2}.issubset(fault_failed) and fault_succeeded:
            for item in all_items:
                require(item["processingCount"]["N"] == "1"
                        and item["totalAmount"]["N"] == "300000"
                        and item["status"]["S"] == "PROCESSED",
                        f"Sai trạng thái DynamoDB ở Wave 1 cho {item['orderId']['S']}")
            if monotonic_fn() >= next_check:
                src_c = queue_counts(sqs, ctx["queue_url"])
                dlq_c = queue_counts(sqs, ctx["dlq_url"])
                empty_checks = empty_checks + 1 if not any(src_c.values()) and not any(dlq_c.values()) else 0
                next_check = monotonic_fn() + check_interval
            if empty_checks >= 2:
                wave1_done = True
                break
        sleep_fn(5)

    require(wave1_done, f"Wave 1 chưa hoàn tất sau {wave1_timeout}s; dừng không gửi Wave 2")

    # Gửi 3 duplicate của đơn OK1 đã hoàn tất.
    dup_target = orders["duplicate_target"]
    wave2_ids = []
    for _ in range(3):
        body = make_order_payload(dup_target)
        resp = call_aws(
            "sqs:SendMessage",
            sqs.send_message,
            QueueUrl=ctx["queue_url"],
            MessageBody=json.dumps(body),
        )
        wave2_ids.append(resp["MessageId"])
    print("Sent Wave 2 (3 duplicates of", dup_target + "):", json.dumps(wave2_ids), flush=True)

    deadline2 = monotonic_fn() + wave2_timeout
    empty_checks = 0
    next_check = 0
    wave2_done = False
    end_ms = start_ms
    while monotonic_fn() < deadline2:
        raw_events = fetch_structured_logs(logs, start_ms)
        dup_success_ids = set()
        for entry in raw_events:
            row = parse_structured_log(entry["message"])
            if not row or row.get("orderId") != dup_target:
                continue
            if row.get("messageId") in wave2_ids and row.get("outcome") == "SUCCESS":
                dup_success_ids.add(row["messageId"])
        if dup_success_ids == set(wave2_ids):
            if monotonic_fn() >= next_check:
                src_c = queue_counts(sqs, ctx["queue_url"])
                dlq_c = queue_counts(sqs, ctx["dlq_url"])
                empty_checks = empty_checks + 1 if not any(src_c.values()) and not any(dlq_c.values()) else 0
                next_check = monotonic_fn() + check_interval
            if empty_checks >= 2:
                end_ms = int(time_fn() * 1000)
                wave2_done = True
                break
        sleep_fn(5)

    require(wave2_done, f"Wave 2 chưa hoàn tất sau {wave2_timeout}s")

    manifest = {
        "runId": args.run_id,
        "account": args.account,
        "region": args.region,
        "gitSha": args.git_sha,
        "zipSha256Base64": args.zip_sha256_base64,
        "startMs": start_ms,
        "endMs": end_ms,
        "orders": orders,
        "wave1MessageIds": wave1_ids,
        "wave2DuplicateMessageIds": wave2_ids,
    }
    saved_to = save_manifest(args.state_dir, args.run_id, manifest)
    print("Saved manifest:", saved_to)
    print("TC14 RUN PASS — đã gửi đủ 10 messages (7 unique orders) và lưu manifest")


def fetch_cw_metric_stats(cw, metric_name, start_dt, end_dt, statistics):
    resp = call_aws(
        "cloudwatch:GetMetricStatistics",
        cw.get_metric_statistics,
        Namespace=METRICS_NAMESPACE,
        MetricName=metric_name,
        Dimensions=[{"Name": "service", "Value": METRICS_SERVICE_NAME}],
        StartTime=start_dt,
        EndTime=end_dt,
        Period=60,
        Statistics=statistics,
    )
    return resp.get("Datapoints", [])


def run_verify(args, ctx, sleep_fn=time.sleep, monotonic_fn=time.monotonic,
               poll_timeout=180, poll_interval=10):
    manifest = load_manifest(args.state_dir, args.run_id)
    require(manifest.get("runId") == args.run_id
            and manifest.get("account") == args.account
            and manifest.get("region") == args.region
            and manifest.get("gitSha") == args.git_sha
            and manifest.get("zipSha256Base64") == args.zip_sha256_base64,
            "Manifest không khớp metadata phiên kiểm thử hiện tại")

    orders = manifest["orders"]
    start_ms = int(manifest["startMs"])
    end_ms = int(manifest["endMs"])
    allowed_order_ids = set(orders["all"])

    # 1. Xác minh DynamoDB: cả 7 đơn đều processingCount=1, totalAmount=300000, status=PROCESSED.
    for oid in orders["all"]:
        item = read_order(ctx["ddb"], oid)
        require(item is not None, f"Thiếu đơn hàng trong DynamoDB: {oid}")
        require(item["processingCount"]["N"] == "1"
                and item["totalAmount"]["N"] == "300000"
                and item["status"]["S"] == "PROCESSED",
                f"Sai dữ liệu nghiệp vụ DynamoDB cho {oid}")

    require_queues_empty(ctx["sqs"], ctx["queue_url"], ctx["dlq_url"], "verify")

    # 2. Đọc CloudWatch Logs trong time window, loại trừ hoạt động ngoài run.
    raw_events = fetch_structured_logs(ctx["logs"], start_ms, end_ms + 60_000)
    log_counts = {name: 0 for name in COUNT_METRICS}
    emf_totals = {name: 0 for name in COUNT_METRICS}
    emf_duration_samples = 0
    seen_structured = set()
    seen_emf = set()

    for entry in raw_events:
        raw_msg = entry["message"]
        event_id = entry["eventId"]

        structured = parse_structured_log(raw_msg)
        if structured is not None:
            oid = structured.get("orderId")
            require(oid in allowed_order_ids,
                    f"Phát hiện hoạt động ngoài run trong time window (orderId={oid}); dừng verify")
            require(structured.get("runId") == args.run_id,
                    f"Sai runId trong structured log: {structured.get('runId')}")
            if event_id not in seen_structured:
                seen_structured.add(event_id)
                outcome = structured.get("outcome")
                attempt = structured.get("attempt")
                created = structured.get("created")
                error_type = structured.get("errorType")
                if outcome in ("SUCCESS", "FAILED"):
                    log_counts["OrdersReceived"] += 1
                    if is_exact_int(attempt) and attempt > 1:
                        log_counts["OrderRetries"] += 1
                if outcome == "SUCCESS":
                    if created is True:
                        log_counts["OrdersProcessed"] += 1
                    elif created is False:
                        log_counts["DuplicateOrders"] += 1
                    else:
                        raise RuntimeError(f"Thiếu cờ created boolean trong log SUCCESS của {oid}")
                elif outcome == "FAILED":
                    log_counts["OrderErrors"] += 1
                    if error_type in ("IdempotencyValidationError", "OrderPayloadConflictError"):
                        log_counts["OrderConflicts"] += 1
            continue

        emf = parse_emf_log(raw_msg)
        if emf is not None and event_id not in seen_emf:
            seen_emf.add(event_id)
            validate_emf_envelope(emf)
            for name in COUNT_METRICS:
                emf_totals[name] += sum(metric_values_from_emf(emf, name))
            dur_values = metric_values_from_emf(emf, DURATION_METRIC)
            for value in dur_values:
                require(value >= 0, f"ProcessingDuration âm trong EMF: {value}")
            emf_duration_samples += len(dur_values)

    require(len(seen_emf) > 0, "Không tìm thấy dòng log EMF hợp lệ nào trong time window")
    require(emf_totals == log_counts,
            f"EMF không khớp structured logs (EMF={emf_totals}, Logs={log_counts})")
    require(emf_duration_samples == emf_totals["OrdersReceived"],
            f"SampleCount của ProcessingDuration ({emf_duration_samples}) != OrdersReceived ({emf_totals['OrdersReceived']})")

    # 3. Truy vấn CloudWatch GetMetricStatistics thật với bounded polling cho ingestion delay.
    # Căn biên phút UTC để không cắt mất datapoint Period=60.
    start_dt = datetime.fromtimestamp((start_ms // 60_000) * 60, tz=timezone.utc)
    end_dt = datetime.fromtimestamp(((end_ms + 120_000) // 60_000) * 60, tz=timezone.utc) + timedelta(seconds=60)

    deadline = monotonic_fn() + poll_timeout
    cw_observed = {}
    cw_duration_samples = None
    cw_duration_avg = None
    missing_metrics = list(REQUIRED_DATAPOINT_METRICS)

    while True:
        cw_observed = {}
        missing_metrics = []
        for name in COUNT_METRICS:
            points = fetch_cw_metric_stats(ctx["cw"], name, start_dt, end_dt, ["Sum"])
            if not points:
                cw_observed[name] = None
                if name in REQUIRED_DATAPOINT_METRICS:
                    missing_metrics.append(name)
            else:
                cw_observed[name] = sum(point["Sum"] for point in points)

        dur_points = fetch_cw_metric_stats(
            ctx["cw"], DURATION_METRIC, start_dt, end_dt, ["SampleCount", "Sum", "Average"]
        )
        if not dur_points:
            cw_duration_samples = None
            cw_duration_avg = None
            missing_metrics.append(DURATION_METRIC)
        else:
            cw_duration_samples = sum(point["SampleCount"] for point in dur_points)
            total_dur_sum = sum(point["Sum"] for point in dur_points)
            cw_duration_avg = total_dur_sum / cw_duration_samples if cw_duration_samples > 0 else None

        if not missing_metrics:
            break
        if monotonic_fn() >= deadline:
            break
        sleep_fn(poll_interval)

    print("Structured log counts:", json.dumps(log_counts))
    print("EMF totals:", json.dumps(emf_totals))
    print("CloudWatch observed (None = không có datapoint):", json.dumps(cw_observed))
    print("CloudWatch ProcessingDuration:", json.dumps({
        "SampleCount": cw_duration_samples,
        "AverageMs": cw_duration_avg,
    }))

    require(not missing_metrics,
            f"Thiếu CloudWatch datapoints thật sau {poll_timeout}s (không coi thiếu datapoint là 0): {missing_metrics}")

    for name in ("OrdersReceived", "OrdersProcessed", "DuplicateOrders", "OrderErrors", "OrderRetries"):
        require(cw_observed[name] == emf_totals[name],
                f"CloudWatch {name}={cw_observed[name]} không khớp EMF={emf_totals[name]}")

    # OrderConflicts chỉ xuất hiện khi có conflict; nếu không có datapoint thì báo rõ None, không gán giả 0.
    if cw_observed["OrderConflicts"] is not None:
        require(cw_observed["OrderConflicts"] == emf_totals["OrderConflicts"],
                f"CloudWatch OrderConflicts={cw_observed['OrderConflicts']} không khớp EMF={emf_totals['OrderConflicts']}")

    require(cw_duration_samples == emf_duration_samples,
            f"CloudWatch ProcessingDuration SampleCount={cw_duration_samples} != EMF={emf_duration_samples}")

    if emf_totals == EXPECTED_TC14:
        print("TC14 VERIFY PASS — khớp toàn bộ expected baseline (12/7/3/2/2/0) và dữ liệu thật")
    else:
        print("TC14 VERIFY OBSERVED — số liệu nhất quán giữa logs/EMF/CloudWatch "
              f"nhưng khác baseline không redelivery ngoài dự kiến (expected={EXPECTED_TC14})")


def run_cleanup(args, ctx, sleep_fn=time.sleep, monotonic_fn=time.monotonic):
    require(args.apply, "Phase cleanup yêu cầu cờ --apply")
    updated = update_consumer_fault_env(
        ctx["lam"], mode="off", sleep_fn=sleep_fn, monotonic_fn=monotonic_fn
    )
    env = updated.get("Environment", {}).get("Variables", {})
    require(env.get("ORDER_TEST_FAULT_MODE", "off") == "off"
            and not env.get("ORDER_TEST_FAULT_ORDER_ID"),
            "Không tắt được fault injection")

    call_aws(
        "lambda:UpdateEventSourceMapping",
        ctx["lam"].update_event_source_mapping,
        UUID=ctx["mapping"]["UUID"],
        Enabled=False,
    )
    mapping = wait_mapping_state(
        ctx["lam"], ctx["mapping"]["UUID"], "Disabled", sleep_fn=sleep_fn, monotonic_fn=monotonic_fn
    )
    require(mapping["State"] == "Disabled", "Mapping chưa ở trạng thái Disabled")
    require_queues_empty(ctx["sqs"], ctx["queue_url"], ctx["dlq_url"], "cleanup-final")
    print("TC14 CLEANUP PASS — fault off, mapping Disabled, queues rỗng (không purge/xóa tài nguyên)")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--zip", help="Đường dẫn file ZIP Consumer (bắt buộc cho deploy, tùy chọn kiểm tra ở preflight).")
    parser.add_argument("--zip-sha256-base64", required=True)
    parser.add_argument("--phase", choices=["preflight", "deploy", "run", "verify", "cleanup"], required=True)
    parser.add_argument("--state-dir", default=".tc14-state", help="Thư mục lưu manifest cục bộ theo run ID.")
    parser.add_argument("--apply", action="store_true",
                        help="Cho phép thực hiện deploy, run hoặc cleanup; preflight và verify luôn chỉ đọc.")
    args = parser.parse_args()

    try:
        if args.phase == "preflight":
            require(not args.apply, "Phase preflight chỉ đọc, không dùng cờ --apply")
            ctx = inspect_environment(args, require_code_hash=False, require_fault_off=True)
            run_preflight(args, ctx)
        elif args.phase == "deploy":
            ctx = inspect_environment(args, require_code_hash=False, require_fault_off=True)
            run_deploy(args, ctx)
        elif args.phase == "run":
            ctx = inspect_environment(args, require_code_hash=True, require_fault_off=True)
            run_workload(args, ctx)
        elif args.phase == "verify":
            require(not args.apply, "Phase verify chỉ đọc, không dùng cờ --apply")
            ctx = inspect_environment(args, require_code_hash=True, require_fault_off=False)
            run_verify(args, ctx)
        else:
            ctx = inspect_environment(args, require_code_hash=True, require_fault_off=False)
            run_cleanup(args, ctx)
    except MetricsAccessDeniedError:
        sys.exit(2)


if __name__ == "__main__":
    main()
