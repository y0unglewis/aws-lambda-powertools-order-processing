"""Benchmark tự động W4-01 (10 và 100 events) cho Baseline vs Improved trên AWS Learner Lab.

Tái sử dụng helper an toàn từ scripts/improved_aws.py và scripts/test_w3_09_integration.py:
- preflight: chỉ đọc (cấm --apply); kiểm tra account, region, ownership, SHA256 cả hai Lambda
  artifacts, concurrency <= 10, Event Source Mapping khớp source queue và Consumer Lambda,
  trạng thái ESM (cảnh báo nếu Disabled), cả source queue và DLQ rỗng ổn định, và orderId chưa tồn tại.
- run: yêu cầu --apply; KHÔNG ngầm định ESM đã Enabled — phải Enabled sẵn hoặc truyền tường minh
  --enable-mapping. Gửi workload xác định theo seed/duplicateRatio với kiểm soát tốc độ gửi
  (rate-rps & max-in-flight), không dùng GET polling trong lúc benchmark, ghi lại TOÀN BỘ request
  (kể cả 429/503/lỗi mạng) và lưu manifest cục bộ atomic kèm fixtureDigestSha256.
- verify: chỉ đọc (cấm --apply); xác minh manifest khớp artifact SHA256 và cấu hình live; chờ queue
  rỗng + bounded CloudWatch Logs settle polling; thu thập DynamoDB Orders (ConsistentRead=True, đối chiếu
  đầy đủ fixture và payloadFingerprint), SQS/DLQ counts, CloudWatch native metrics riêng từng Lambda
  (ConcurrentExecutions Maximum, Invocations/Errors/Throttles Sum — xuất cloudwatch_metrics.json,
  không cộng Maximum của hai function), và phân tích log từng phiên bản:
    * Baseline: plain-text `Order processed:` + khối START..REPORT; không đánh đồng
      successfulProcessedLogLines với tổng recordAttempts (recordAttempts = null).
    * Improved: structured JSON + EMF tương quan theo invocation/requestId và ranh giới START..REPORT
      (không cộng EMF chỉ theo logStreamName; nếu không đáng tin thì emfTotals = null).
  Phân biệt rõ completeness.businessCompleted với completeness.evidenceComplete và runCompleted.
- cleanup: yêu cầu --apply; disable ESM, kiểm tra cả source queue và DLQ rỗng ổn định
  (KHÔNG bao giờ gọi purge_queue, KHÔNG xóa bảng/queue/stack).
- compare: offline (không cần AWS); kiểm tra variant Baseline/Improved, workload (events, seed,
  duplicateRatio, fixtureDigestSha256, rateRps, maxInFlight, retryOnThrottle, maxRetries), tỷ lệ 100%
  HTTP 202, cấu hình AWS thực tế và provenance/SHA256. Tách intentionalArchitecturalDiffs khỏi
  unintendedConfigDiffs. Chỉ tính duplicateSideEffectReductionPct khi đủ điều kiện đối chứng.

Ghi chú quan trọng về processedAt (đối chiếu trực tiếp v0.1.0-baseline):
- Baseline (src/repositories/order.repository.ts:32) dùng `processedAt = if_not_exists(processedAt, :processedAt)`,
  do đó KHÔNG ghi đè processedAt khi xử lý trùng.
- Cả Baseline và Improved đều sinh `processedAt` ở phía ứng dụng (`prepareOrder` dùng `new Date().toISOString()`)
  TRƯỚC khi DynamoDB xác nhận ghi thành công; không phải timestamp DynamoDB write-ack.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import math
from pathlib import Path
import random
import re
import sys
import threading
import time

try:
    from scripts import improved_aws as infra
    from scripts import test_w3_09_integration as w309
except ImportError:  # Hỗ trợ chạy phẳng trên AWS CloudShell.
    import improved_aws as infra
    import test_w3_09_integration as w309

DEFAULT_SEED = 20261223
DEFAULT_DUPLICATE_RATIO = 0.3
DEFAULT_RATE_RPS = 2.0
DEFAULT_MAX_IN_FLIGHT = 2
DEFAULT_POLL_TIMEOUT_SECONDS = 300
DEFAULT_LOGS_SETTLE_SECONDS = 15
DEFAULT_METRIC_PERIOD_SECONDS = 60
RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})

INTENTIONAL_ARCHITECTURAL_CONFIG_KEYS = frozenset({
    "hasIdempotencyTable",
    "idempotencyTtlStatus",
    "esmFunctionResponseTypes",
    "stageThrottleBurst",
    "stageThrottleRate",
})
SHARED_CONFIG_KEYS = (
    "apiRuntime",
    "apiTimeout",
    "apiMemoryMb",
    "consumerRuntime",
    "consumerTimeout",
    "consumerMemoryMb",
    "apiReservedConcurrency",
    "consumerReservedConcurrency",
    "esmState",
    "esmBatchSize",
    "esmBatchingWindowSeconds",
    "esmMaxConcurrency",
    "sqsVisibilityTimeout",
    "sqsMaxReceiveCount",
)
IMMUTABLE_VERIFY_CONFIG_KEYS = tuple(
    k for k in (SHARED_CONFIG_KEYS + tuple(sorted(INTENTIONAL_ARCHITECTURAL_CONFIG_KEYS)))
    if k != "esmState"
)

LAMBDA_CW_METRICS = (
    ("ConcurrentExecutions", "Maximum"),
    ("Invocations", "Sum"),
    ("Errors", "Sum"),
    ("Throttles", "Sum"),
)
CONCURRENCY_NOTE = (
    "ConcurrentExecutions (Maximum) được thu thập riêng cho API Lambda và Consumer Lambda; "
    "KHÔNG cộng hai giá trị Maximum để kết luận concurrency đồng thời toàn hệ thống."
)

# Danh mục sản phẩm giả lập dùng chung cho Baseline & Improved (tương thích fixtures-week-01.json).
PRODUCT_CATALOG = (
    ("PROD-001", 150000),
    ("PROD-002", 200000),
    ("PROD-003", 120000),
    ("PROD-004", 350000),
    ("PROD-005", 90000),
)

START_LINE_RE = re.compile(r"START\s+RequestId:\s+(\S+)")
END_LINE_RE = re.compile(r"END\s+RequestId:\s+(\S+)")
REPORT_DURATION_RE = re.compile(r"REPORT\s+RequestId:\s+(\S+)\s+Duration:\s+([0-9.]+)\s+ms")
TAB_REQ_ID_RE = re.compile(r"\t([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})\t")
BASELINE_PROCESSED_RE = re.compile(r"Order processed:\s*(\S+),\s*processingCount:\s*(\d+),\s*messageId:\s*(\S+)")
BASELINE_FAILED_RE = re.compile(r"Failed to process message:\s*(\S+)")
EMF_METRIC_KEYS = (
    "OrdersReceived",
    "OrdersProcessed",
    "DuplicateOrders",
    "OrderErrors",
    "OrderRetries",
    "OrderConflicts",
)


def percentile(values, pct):
    """Tính phân vị nội suy tuyến tính trên mẫu hữu hạn đã sắp xếp (rank = pct/100 * (n - 1))."""
    clean = sorted(float(v) for v in values if v is not None and math.isfinite(float(v)))
    if not clean:
        return None
    if len(clean) == 1:
        return round(clean[0], 3)
    rank = (pct / 100.0) * (len(clean) - 1)
    low = int(math.floor(rank))
    high = int(math.ceil(rank))
    if low == high:
        return round(clean[low], 3)
    weight = rank - low
    return round(clean[low] + (clean[high] - clean[low]) * weight, 3)


def summarize_latency(values):
    clean = [float(v) for v in values if v is not None and math.isfinite(float(v))]
    if not clean:
        return {"count": 0, "mean": None, "p95": None, "min": None, "max": None}
    return {
        "count": len(clean),
        "mean": round(sum(clean) / len(clean), 3),
        "p95": percentile(clean, 95),
        "min": round(min(clean), 3),
        "max": round(max(clean), 3),
    }


def parse_iso_to_epoch_ms(iso_str):
    if not iso_str or not isinstance(iso_str, str):
        return None
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.timestamp() * 1000.0
    except ValueError:
        return None


def _order_suffix(order_id, run_id):
    prefix = f"{run_id}-"
    return order_id[len(prefix):] if run_id and order_id.startswith(prefix) else order_id


def compute_fixture_digest(requests, run_id):
    """Băm SHA256 fixture chuẩn hóa (bỏ tiền tố run_id) để đối chiếu chính xác Baseline vs Improved."""
    canonical = []
    for req in sorted(requests, key=lambda r: r["seq"]):
        payload = req["payload"]
        canonical.append({
            "seq": req["seq"],
            "orderSuffix": _order_suffix(req["orderId"], run_id),
            "productId": payload["productId"],
            "quantity": payload["quantity"],
            "unitPrice": payload["unitPrice"],
            "isDuplicateInput": bool(req["isDuplicateInput"]),
        })
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_accepted_pattern_digest(requests, run_id):
    """Băm tập các request HTTP 202 (theo seq và orderSuffix) để kiểm chứng workload thực sự được chấp nhận."""
    accepted = [
        {"seq": req["seq"], "orderSuffix": _order_suffix(req["orderId"], run_id)}
        for req in sorted(requests, key=lambda r: r["seq"])
        if req.get("httpStatus") == 202
    ]
    encoded = json.dumps(accepted, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def generate_workload(run_id, total_events, duplicate_ratio=DEFAULT_DUPLICATE_RATIO, seed=DEFAULT_SEED):
    """Sinh danh sách POST request xác định, giống hệt nhau giữa Baseline và Improved theo seed."""
    rng = random.Random(seed)
    unique_count = max(1, int(round(total_events * (1.0 - duplicate_ratio))))
    duplicate_count = total_events - unique_count

    unique_orders = []
    for idx in range(1, unique_count + 1):
        product_id, unit_price = PRODUCT_CATALOG[(idx - 1) % len(PRODUCT_CATALOG)]
        quantity = rng.randint(1, 3)
        order_id = f"{run_id}-ORD-{idx:03d}"
        unique_orders.append({
            "orderId": order_id,
            "productId": product_id,
            "quantity": quantity,
            "unitPrice": unit_price,
        })

    requests = [{"payload": dict(order), "isDuplicateInput": False} for order in unique_orders]
    for _ in range(duplicate_count):
        chosen = rng.choice(unique_orders)
        requests.append({"payload": dict(chosen), "isDuplicateInput": True})

    rng.shuffle(requests)
    for seq, item in enumerate(requests, start=1):
        item["seq"] = seq
        item["orderId"] = item["payload"]["orderId"]
    return {
        "uniqueOrders": unique_orders,
        "requests": requests,
        "uniqueCount": unique_count,
        "duplicateCount": duplicate_count,
        "fixtureDigestSha256": compute_fixture_digest(requests, run_id),
    }


def validate_args(args):
    if args.phase == "compare":
        infra.require(bool(args.baseline_summary and args.improved_summary),
                      "Phase compare cần --baseline-summary và --improved-summary")
        return

    infra.require(bool(args.account and re.fullmatch(r"\d{12}", args.account)), "Account ID không hợp lệ")
    infra.require(bool(args.prefix and re.fullmatch(r"[a-z0-9-]+", args.prefix) and len(args.prefix) <= 40),
                  "Prefix không hợp lệ")
    infra.require(bool(args.run_id and re.fullmatch(r"W401-\d{14}", args.run_id)),
                  "Run ID phải theo định dạng W401-yyyyMMddHHmmss")
    infra.require(bool(args.git_sha and re.fullmatch(r"[0-9a-f]{40}", args.git_sha)),
                  "Git SHA không hợp lệ (cần đúng 40 ký tự hex)")
    infra.require(bool(args.api_zip_sha256_base64 and infra.BASE64_SHA256_RE.fullmatch(args.api_zip_sha256_base64)),
                  "Bắt buộc cung cấp --api-zip-sha256-base64 hợp lệ cho benchmark AWS")
    infra.require(bool(args.consumer_zip_sha256_base64 and infra.BASE64_SHA256_RE.fullmatch(args.consumer_zip_sha256_base64)),
                  "Bắt buộc cung cấp --consumer-zip-sha256-base64 hợp lệ cho benchmark AWS")
    infra.require(args.variant in ("baseline", "improved"), "--variant phải là baseline hoặc improved")
    if args.events not in (10, 100):
        infra.require(bool(args.allow_custom_events and 1 <= args.events <= 100),
                      "--events chỉ nhận 10 hoặc 100 (dùng --allow-custom-events nếu test nhỏ 1..100)")
    infra.require(0.0 <= args.duplicate_ratio <= 0.8, "--duplicate-ratio phải trong [0.0, 0.8]")
    infra.require(0.2 <= args.rate_rps <= 5.0, "--rate-rps phải trong [0.2, 5.0] để tôn trọng giới hạn Learner Lab")
    infra.require(1 <= args.max_in_flight <= 5, "--max-in-flight phải trong [1, 5]")
    infra.require(30 <= args.poll_timeout_seconds <= 600, "--poll-timeout-seconds phải trong [30, 600]")
    infra.require(0 <= args.logs_settle_seconds <= 120, "--logs-settle-seconds phải trong [0, 120]")
    infra.require(0 <= args.max_retries <= 5, "--max-retries phải trong [0, 5]")
    if args.phase in ("preflight", "verify"):
        infra.require(not args.apply, f"Phase {args.phase} chỉ đọc, không dùng cờ --apply")


def default_manifest_path(variant, run_id):
    return f".w4-01-bench-{variant}-{run_id}.json"


def build_context(args, session=None, http_requester=None):
    validate_args(args)
    sess, config = infra.make_session(args.region, session)
    sts = infra.make_client(sess, config, "sts")
    actual = infra.call_aws("sts:GetCallerIdentity", sts.get_caller_identity)["Account"]
    infra.require(actual == args.account, f"Sai AWS Account: {actual} != {args.account}")

    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Variant:", args.variant)
    print("Run ID:", args.run_id)
    print("Git SHA:", args.git_sha)
    print("Phase:", args.phase.upper())
    print("Events:", args.events, "DuplicateRatio:", args.duplicate_ratio, "Seed:", args.seed)
    print("Apply:", bool(args.apply), flush=True)

    names = infra.resource_names(args.prefix)
    return {
        "session": sess,
        "ddb": infra.make_client(sess, config, "dynamodb"),
        "sqs": infra.make_client(sess, config, "sqs"),
        "lam": infra.make_client(sess, config, "lambda"),
        "api": infra.make_client(sess, config, "apigatewayv2"),
        "logs": infra.make_client(sess, config, "logs"),
        "cw": infra.make_client(sess, config, "cloudwatch"),
        "names": names,
        "http": http_requester or (w309.make_http_requester(sess, args.region) if args.phase == "run" else None),
        "manifest_path": args.manifest or default_manifest_path(args.variant, args.run_id),
    }


def _collect_config_snapshot(args, ctx, inv):
    names = ctx["names"]
    api_cfg = inv["api_fn"]["Configuration"]
    consumer_cfg = inv["consumer_fn"]["Configuration"]
    mapping = inv["mapping"]
    conc = inv["concurrency"]

    # Stage throttling (Baseline không cấu hình explicit DefaultRouteSettings -> None).
    stage_burst, stage_rate = None, None
    get_stage = getattr(ctx["api"], "get_stage", None)
    if callable(get_stage):
        stage = infra.call_optional("apigatewayv2:GetStage", get_stage,
                                    ApiId=inv["http_api"]["ApiId"], StageName="$default")
        if stage:
            ds = stage.get("DefaultRouteSettings") or {}
            stage_burst = ds.get("ThrottlingBurstLimit")
            stage_rate = ds.get("ThrottlingRateLimit")

    # SQS attributes (VisibilityTimeout & maxReceiveCount).
    vis_timeout, max_receive = None, None
    q_attrs = infra.call_aws("sqs:GetQueueAttributes", ctx["sqs"].get_queue_attributes,
                             QueueUrl=inv["queue_url"],
                             AttributeNames=["VisibilityTimeout", "RedrivePolicy"]).get("Attributes", {})
    if q_attrs.get("VisibilityTimeout") is not None:
        vis_timeout = int(q_attrs["VisibilityTimeout"])
    if q_attrs.get("RedrivePolicy"):
        try:
            max_receive = int(json.loads(q_attrs["RedrivePolicy"]).get("maxReceiveCount"))
        except (ValueError, TypeError):
            max_receive = None

    # Idempotency TTL status (chỉ áp dụng Improved).
    ttl_status = None
    describe_ttl = getattr(ctx["ddb"], "describe_time_to_live", None)
    if inv["idempotency_table"] is not None and callable(describe_ttl):
        ttl_resp = infra.call_optional("dynamodb:DescribeTimeToLive", describe_ttl,
                                       TableName=names["idempotency_table"])
        if ttl_resp:
            ttl_status = (ttl_resp.get("TimeToLiveDescription") or {}).get("TimeToLiveStatus")

    return {
        "apiRuntime": api_cfg.get("Runtime"),
        "apiTimeout": api_cfg.get("Timeout"),
        "apiMemoryMb": api_cfg.get("MemorySize"),
        "consumerRuntime": consumer_cfg.get("Runtime"),
        "consumerTimeout": consumer_cfg.get("Timeout"),
        "consumerMemoryMb": consumer_cfg.get("MemorySize"),
        "apiReservedConcurrency": conc.get("apiReserved"),
        "consumerReservedConcurrency": conc.get("consumerReserved"),
        "totalReservedConcurrency": conc.get("totalReserved"),
        "esmState": mapping.get("State"),
        "esmBatchSize": mapping.get("BatchSize"),
        "esmBatchingWindowSeconds": mapping.get("MaximumBatchingWindowInSeconds"),
        "esmMaxConcurrency": (mapping.get("ScalingConfig") or {}).get("MaximumConcurrency"),
        "esmFunctionResponseTypes": sorted(mapping.get("FunctionResponseTypes") or []),
        "sqsVisibilityTimeout": vis_timeout,
        "sqsMaxReceiveCount": max_receive,
        "stageThrottleBurst": stage_burst,
        "stageThrottleRate": stage_rate,
        "hasIdempotencyTable": inv["idempotency_table"] is not None,
        "idempotencyTtlStatus": ttl_status,
    }


def fetch_stack_snapshot(args, ctx):
    names = ctx["names"]
    inv = infra.fetch_inventory(ctx, args.account, args.region)
    infra.require(inv["api_fn"] is not None and inv["consumer_fn"] is not None, "Thiếu Lambda API/Consumer")
    infra.require(inv["queue_url"] is not None and inv["dlq_url"] is not None, "Thiếu SQS Source/DLQ")
    infra.require(inv["orders_table"] is not None, f"Thiếu bảng Orders {names['orders_table']}")
    infra.require(inv["http_api"] is not None, f"Thiếu HTTP API {names['http_api']}")
    if args.variant == "improved":
        infra.require(inv["idempotency_table"] is not None,
                      f"Thiếu bảng Idempotency {names['idempotency_table']} cho Improved")
    infra.validate_existing_ownership(ctx, inv, args.account, args.region, allow_untagged_logs=True)

    api_cfg = inv["api_fn"]["Configuration"]
    consumer_cfg = inv["consumer_fn"]["Configuration"]
    infra.require(api_cfg.get("CodeSha256") == args.api_zip_sha256_base64,
                  "CodeSha256 của API Lambda không khớp artifact đã cung cấp")
    infra.require(consumer_cfg.get("CodeSha256") == args.consumer_zip_sha256_base64,
                  "CodeSha256 của Consumer Lambda không khớp artifact đã cung cấp")

    lab_role_arn = f"arn:aws:iam::{args.account}:role/LabRole"
    infra.require(api_cfg.get("Role") == lab_role_arn and consumer_cfg.get("Role") == lab_role_arn,
                  "Lambda không sử dụng LabRole")

    c_env = consumer_cfg.get("Environment", {}).get("Variables", {})
    if args.variant == "improved":
        infra.require(c_env.get("ORDER_TEST_FAULT_MODE", "off") == "off",
                      "Benchmark yêu cầu ORDER_TEST_FAULT_MODE=off (tách riêng thử nghiệm lỗi)")
        infra.require(not c_env.get("ORDER_TEST_FAULT_ORDER_ID"),
                      "Benchmark yêu cầu đã xóa ORDER_TEST_FAULT_ORDER_ID")

    mappings = infra.list_pages("lambda:ListEventSourceMappings", ctx["lam"], "list_event_source_mappings",
                                "EventSourceMappings", FunctionName=names["consumer_fn"])
    infra.require(len(mappings) == 1, f"Consumer có {len(mappings)} Event Source Mapping (kỳ vọng 1)")
    mapping = mappings[0]
    expected_queue_arn = infra.arn(args.region, args.account, "sqs", names["queue"])
    infra.require(
        mapping.get("EventSourceArn") == expected_queue_arn
        and mapping.get("FunctionArn") == consumer_cfg.get("FunctionArn"),
        f"Event Source Mapping không khớp đúng source queue ({expected_queue_arn}) "
        f"hoặc Consumer Lambda ({consumer_cfg.get('FunctionArn')})",
    )
    conc = infra.compute_account_concurrency(ctx, inv, names)
    infra.require(conc["totalReserved"] <= infra.LAB_MAX_CONCURRENCY,
                  f"Tổng reserved concurrency {conc['totalReserved']} vượt giới hạn {infra.LAB_MAX_CONCURRENCY}")
    inv["mapping"] = mapping
    inv["concurrency"] = conc
    inv["configSnapshot"] = _collect_config_snapshot(args, ctx, inv)
    return inv


def fetch_order_item(ddb, table_name, order_id):
    resp = infra.call_aws("dynamodb:GetItem", ddb.get_item,
                          TableName=table_name, Key={"orderId": {"S": order_id}}, ConsistentRead=True)
    return resp.get("Item")


def _ddb_num(item, key):
    raw = (item or {}).get(key, {}).get("N")
    return int(raw) if raw is not None else None


def _ddb_str(item, key):
    return (item or {}).get(key, {}).get("S")


def run_preflight(args, ctx, sleep_fn=time.sleep):
    names = ctx["names"]
    inv = fetch_stack_snapshot(args, ctx)
    src_counts = infra.assert_queue_stably_empty(ctx["sqs"], inv["queue_url"], names["queue"], sleep_fn)
    dlq_counts = infra.assert_queue_stably_empty(ctx["sqs"], inv["dlq_url"], names["dlq"], sleep_fn)
    workload = generate_workload(args.run_id, args.events, args.duplicate_ratio, args.seed)
    existing = [o["orderId"] for o in workload["uniqueOrders"]
                if fetch_order_item(ctx["ddb"], names["orders_table"], o["orderId"]) is not None]
    infra.require(not existing, f"Phát hiện orderId trùng dữ liệu cũ: {existing[:5]}")

    warnings = []
    if inv["mapping"]["State"] != "Enabled":
        warnings.append(
            "Event Source Mapping đang Disabled (lưu ý: improved_aws.py giữ Disabled mặc định); "
            "hãy bật tường minh hoặc truyền --enable-mapping khi chạy --phase run."
        )
    if inv["configSnapshot"]["stageThrottleBurst"] is None:
        warnings.append(
            "Stage $default chưa cấu hình explicit throttling (mặc định của v0.1.0-baseline); "
            "ghi nhận khác biệt này trong so sánh công bằng với Improved."
        )

    summary = {
        "variant": args.variant,
        "apiEndpoint": inv["http_api"]["ApiEndpoint"],
        "apiCodeSha256": inv["api_fn"]["Configuration"]["CodeSha256"],
        "consumerCodeSha256": inv["consumer_fn"]["Configuration"]["CodeSha256"],
        "configSnapshot": inv["configSnapshot"],
        "sourceQueueCounts": src_counts,
        "dlqCounts": dlq_counts,
        "plannedEvents": args.events,
        "plannedUniqueOrders": workload["uniqueCount"],
        "plannedDuplicateInputs": workload["duplicateCount"],
        "fixtureDigestSha256": workload["fixtureDigestSha256"],
        "warnings": warnings,
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print("W4-01 BENCHMARK PREFLIGHT PASS — chỉ đọc, chưa gửi request")
    return summary


def run_benchmark(args, ctx, sleep_fn=time.sleep, clock_fn=time.time):
    infra.require(args.apply, "Phase run yêu cầu cờ --apply")
    names = ctx["names"]
    inv = fetch_stack_snapshot(args, ctx)
    infra.assert_queue_stably_empty(ctx["sqs"], inv["queue_url"], names["queue"], sleep_fn)
    infra.assert_queue_stably_empty(ctx["sqs"], inv["dlq_url"], names["dlq"], sleep_fn)
    workload = generate_workload(args.run_id, args.events, args.duplicate_ratio, args.seed)
    for order in workload["uniqueOrders"]:
        infra.require(fetch_order_item(ctx["ddb"], names["orders_table"], order["orderId"]) is None,
                      f"orderId đã tồn tại: {order['orderId']}")

    mapping_uuid = inv["mapping"]["UUID"]
    if inv["mapping"]["State"] != "Enabled":
        infra.require(
            bool(getattr(args, "enable_mapping", False)),
            "Event Source Mapping đang Disabled (improved_aws.py không tự bật ESM); "
            "hãy truyền --enable-mapping hoặc bật ESM tường minh trước khi chạy benchmark.",
        )
        infra.call_aws("lambda:UpdateEventSourceMapping", ctx["lam"].update_event_source_mapping,
                       UUID=mapping_uuid, Enabled=True)
        infra.wait_until(
            lambda: infra.call_aws("lambda:GetEventSourceMapping", ctx["lam"].get_event_source_mapping,
                                   UUID=mapping_uuid),
            lambda m: m["State"] == "Enabled",
            "enable mapping",
            sleep_fn=sleep_fn,
        )
        inv["configSnapshot"]["esmState"] = "Enabled"

    # Xác minh lại ESM thực sự Enabled trước khi gửi POST /orders đầu tiên.
    live_mapping = infra.call_aws("lambda:GetEventSourceMapping", ctx["lam"].get_event_source_mapping, UUID=mapping_uuid)
    infra.require(live_mapping.get("State") == "Enabled",
                  f"Event Source Mapping chưa Enabled ({live_mapping.get('State')}); dừng trước khi gửi workload.")

    endpoint = inv["http_api"]["ApiEndpoint"]
    interval = 1.0 / args.rate_rps
    pace_lock = threading.Lock()
    next_slot = [clock_fn()]
    started_at_ms = int(clock_fn() * 1000)

    def send_one(req_item):
        with pace_lock:
            now_t = clock_fn()
            wait_s = max(0.0, next_slot[0] - now_t)
            scheduled = max(now_t, next_slot[0])
            next_slot[0] = scheduled + interval
        if wait_s > 0:
            sleep_fn(wait_s)

        attempts = 0
        retry_history = []
        sent_ms = int(clock_fn() * 1000)
        final_entry = None
        while True:
            attempts += 1
            call_start = clock_fn()
            try:
                resp = ctx["http"]("POST", endpoint, "/orders", req_item["payload"], signed=True)
                status = resp.get("status")
                body = resp.get("body") if isinstance(resp.get("body"), dict) else {}
                err_hdr = resp.get("errorTypeHeader")
                req_id_hdr = resp.get("requestIdHeader")
                err_msg = None
            except Exception as exc:  # Bảo toàn request thất bại do lỗi mạng/timeout.
                status, body, err_hdr, req_id_hdr, err_msg = None, {}, None, None, type(exc).__name__
            call_end = clock_fn()
            final_entry = {
                "status": status,
                "messageId": body.get("messageId"),  # Thường None vì API v0.1/v0.2 chỉ trả {orderId, status}.
                "apiRequestId": req_id_hdr,
                "errorTypeHeader": err_hdr,
                "error": err_msg,
                "latencyMs": round((call_end - call_start) * 1000.0, 3),
                "responseAtEpochMs": int(call_end * 1000),
            }
            if (args.retry_on_throttle and attempts <= args.max_retries and status in RETRYABLE_STATUSES):
                retry_history.append({"attempt": attempts, "status": status, "latencyMs": final_entry["latencyMs"]})
                sleep_fn(min(4.0, 0.5 * (2 ** (attempts - 1))))
                continue
            break

        return {
            "seq": req_item["seq"],
            "orderId": req_item["orderId"],
            "payload": dict(req_item["payload"]),
            "isDuplicateInput": req_item["isDuplicateInput"],
            "sentAtEpochMs": sent_ms,
            "responseAtEpochMs": final_entry["responseAtEpochMs"],
            "apiLatencyMs": final_entry["latencyMs"],
            "httpStatus": final_entry["status"],
            "apiRequestId": final_entry["apiRequestId"],
            "messageId": final_entry["messageId"],
            "attempts": attempts,
            "errorTypeHeader": final_entry["errorTypeHeader"],
            "error": final_entry["error"],
            "retryHistory": retry_history,
        }

    with ThreadPoolExecutor(max_workers=args.max_in_flight) as pool:
        results = list(pool.map(send_one, workload["requests"]))
    results.sort(key=lambda r: r["seq"])
    finished_at_ms = int(clock_fn() * 1000)

    manifest = {
        "task": "W4-01",
        "kind": "benchmark-run",
        "account": args.account,
        "region": args.region,
        "prefix": names["prefix"],
        "variant": args.variant,
        "runId": args.run_id,
        "gitSha": args.git_sha,
        "apiCodeSha256": inv["api_fn"]["Configuration"]["CodeSha256"],
        "consumerCodeSha256": inv["consumer_fn"]["Configuration"]["CodeSha256"],
        "workload": {
            "events": args.events,
            "seed": args.seed,
            "duplicateRatio": args.duplicate_ratio,
            "uniqueCount": workload["uniqueCount"],
            "duplicateCount": workload["duplicateCount"],
            "fixtureDigestSha256": workload["fixtureDigestSha256"],
            "rateRps": args.rate_rps,
            "maxInFlight": args.max_in_flight,
            "retryOnThrottle": bool(args.retry_on_throttle),
            "maxRetries": args.max_retries if args.retry_on_throttle else 0,
            "apiGetPollingUsed": False,
            "uniqueOrders": workload["uniqueOrders"],
        },
        "configSnapshot": inv["configSnapshot"],
        "startedAtEpochMs": started_at_ms,
        "finishedAtEpochMs": finished_at_ms,
        "requests": results,
    }
    saved = infra.save_manifest(ctx["manifest_path"], manifest)
    status_counts = {}
    for item in results:
        key = str(item["httpStatus"]) if item["httpStatus"] is not None else "NETWORK_ERROR"
        status_counts[key] = status_counts.get(key, 0) + 1
    print("Status distribution:", json.dumps(status_counts, sort_keys=True))
    print("Saved benchmark manifest:", saved)
    print("W4-01 BENCHMARK RUN DONE — hãy chạy --phase verify để thu thập metrics và raw JSON/CSV")
    return manifest


def fetch_log_events(logs_client, log_group, start_ms, end_ms):
    events = []
    token = None
    while True:
        kwargs = {"logGroupName": log_group, "startTime": start_ms, "endTime": end_ms}
        if token:
            kwargs["nextToken"] = token
        resp = infra.call_aws("logs:FilterLogEvents", logs_client.filter_log_events, **kwargs)
        events.extend(resp.get("events", []))
        token = resp.get("nextToken")
        if not token:
            break
    return events


def _extract_explicit_request_id(raw_msg):
    if not isinstance(raw_msg, str):
        return None
    m_tab = TAB_REQ_ID_RE.search(raw_msg)
    if m_tab:
        return m_tab.group(1)
    stripped = raw_msg.strip()
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
            if isinstance(obj, dict):
                rid = obj.get("requestId") or obj.get("awsRequestId")
                if isinstance(rid, str) and rid.strip():
                    return rid.strip()
        except ValueError:
            pass
    return None


def _num_list(val):
    if isinstance(val, list):
        return [v for v in val if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if isinstance(val, (int, float)) and not isinstance(val, bool):
        return [val]
    return []


def parse_consumer_logs(events, target_order_set, variant="improved"):
    """Phân tích log thực tế của Baseline và Improved với tương quan invocation chặt chẽ.

    - Baseline: plain-text `Order processed: <orderId>, processingCount: <N>, messageId: <messageId>`
      và `Failed to process message: <messageId>`. Tương quan invocation theo ranh giới START..REPORT.
    - Improved: structured JSON (`orderId`, `requestId`, `outcome`, `attempt`) + EMF (`_aws`).
      EMF BẮT BUỘC tương quan theo `requestId` (tường minh trên dòng/envelope hoặc trong ranh giới
      `START`..`REPORT` của cùng stream). Tuyệt đối KHÔNG cộng EMF chỉ dựa vào `logStreamName`.
    - Nếu phát hiện invocation trộn đơn ngoài run, thiếu REPORT, thiếu EMF hoặc có EMF không gắn được
      invocation trên stream của run -> đánh dấu `emfAttribution.reliable = False` và `emfTotals = None`.
    """
    streams = {}
    for orig_idx, ev in enumerate(events):
        stream = ev.get("logStreamName") or "__default__"
        ts = ev.get("timestamp")
        sort_ts = float(ts) if isinstance(ts, (int, float)) else 0.0
        streams.setdefault(stream, []).append((sort_ts, orig_idx, ev))

    all_reports = {}
    correlated_req_ids = set()
    correlated_streams = set()
    orders_by_req = {}

    # Baseline plain-text stats.
    baseline_processed_lines = 0
    baseline_msg_ids = set()
    baseline_failed_lines_in_window = 0
    baseline_failed_by_req = {}

    # Improved structured stats + per-invocation EMF buckets.
    executed_count = 0
    success_count = 0
    failed_count = 0
    retry_count = 0
    improved_msg_ids = set()
    emf_by_req = {}
    unattributed_emf_events = []

    for stream, items in streams.items():
        items.sort(key=lambda t: (t[0], t[1]))
        current_req = None
        for _, _, ev in items:
            msg = ev.get("message", "")
            if not isinstance(msg, str):
                continue
            m_start = START_LINE_RE.search(msg)
            if m_start:
                current_req = m_start.group(1)
                continue
            m_rep = REPORT_DURATION_RE.search(msg)
            if m_rep:
                req_id, dur_s = m_rep.group(1), m_rep.group(2)
                all_reports[req_id] = {
                    "requestId": req_id,
                    "logStreamName": stream,
                    "timestampMs": ev.get("timestamp"),
                    "durationMs": float(dur_s),
                    "coldStart": "Init Duration:" in msg,
                }
                if current_req == req_id:
                    current_req = None
                continue
            if END_LINE_RE.search(msg):
                # Giữ current_req đến khi thấy REPORT (AWS có thể xuất EMF giữa END và REPORT).
                continue

            if variant == "baseline":
                m_ok = BASELINE_PROCESSED_RE.search(msg)
                if m_ok:
                    oid = m_ok.group(1)
                    if current_req:
                        orders_by_req.setdefault(current_req, set()).add(oid)
                    if oid in target_order_set:
                        baseline_processed_lines += 1
                        baseline_msg_ids.add(m_ok.group(3))
                        correlated_streams.add(stream)
                        if current_req:
                            correlated_req_ids.add(current_req)
                elif BASELINE_FAILED_RE.search(msg):
                    baseline_failed_lines_in_window += 1
                    if current_req:
                        baseline_failed_by_req[current_req] = baseline_failed_by_req.get(current_req, 0) + 1
            else:
                parsed = w309.parse_log_entry(msg)
                if not parsed:
                    continue
                if "_aws" in parsed:
                    emf_req_id = _extract_explicit_request_id(msg) or current_req
                    if emf_req_id:
                        emf_by_req.setdefault(emf_req_id, []).append(parsed)
                    else:
                        unattributed_emf_events.append({
                            "stream": stream,
                            "timestampMs": ev.get("timestamp"),
                        })
                    continue
                oid = parsed.get("orderId")
                req_id = parsed.get("requestId") or _extract_explicit_request_id(msg) or current_req
                if req_id and oid:
                    orders_by_req.setdefault(req_id, set()).add(oid)
                if oid not in target_order_set:
                    continue
                correlated_streams.add(stream)
                if req_id:
                    correlated_req_ids.add(req_id)
                if parsed.get("messageId"):
                    improved_msg_ids.add(parsed["messageId"])
                outcome = parsed.get("outcome")
                if outcome == "EXECUTED":
                    executed_count += 1
                elif outcome == "SUCCESS":
                    success_count += 1
                elif outcome == "FAILED":
                    failed_count += 1
                attempt = parsed.get("attempt")
                if type(attempt) is int and attempt > 1:
                    retry_count += 1

    emf_totals = None
    emf_durations = []
    emf_attribution = None
    if variant == "improved":
        mixed_invocations = sorted(
            rid for rid in correlated_req_ids
            if any(o not in target_order_set for o in orders_by_req.get(rid, ()))
        )
        missing_report_reqs = sorted(rid for rid in correlated_req_ids if rid not in all_reports)
        missing_emf_reqs = sorted(rid for rid in correlated_req_ids if not emf_by_req.get(rid))
        unattributed_on_correlated_streams = [
            e for e in unattributed_emf_events if e["stream"] in correlated_streams
        ]
        reasons = []
        if not correlated_req_ids:
            reasons.append("no_correlated_request_ids")
        if mixed_invocations:
            reasons.append(f"mixed_invocation_orders:{','.join(mixed_invocations)}")
        if missing_report_reqs:
            reasons.append(f"missing_report_boundary:{','.join(missing_report_reqs)}")
        if missing_emf_reqs:
            reasons.append(f"missing_emf_for_invocations:{','.join(missing_emf_reqs)}")
        if unattributed_on_correlated_streams:
            reasons.append(
                f"unattributed_emf_on_correlated_stream:{len(unattributed_on_correlated_streams)}"
            )
        reliable = len(reasons) == 0
        excluded_foreign_emf_count = sum(
            len(bucket) for rid, bucket in emf_by_req.items() if rid not in correlated_req_ids
        )
        attributed_emf_count = sum(len(emf_by_req.get(rid, [])) for rid in correlated_req_ids)
        if reliable:
            emf_sums = {key: 0 for key in EMF_METRIC_KEYS}
            emf_seen = {key: False for key in EMF_METRIC_KEYS}
            for rid in sorted(correlated_req_ids):
                for parsed in emf_by_req.get(rid, []):
                    for key in EMF_METRIC_KEYS:
                        if key in parsed:
                            vals = _num_list(parsed.get(key))
                            if vals:
                                emf_seen[key] = True
                                emf_sums[key] += sum(vals)
                    emf_durations.extend(_num_list(parsed.get("ProcessingDuration")))
            emf_totals = {key: (emf_sums[key] if emf_seen[key] else None) for key in EMF_METRIC_KEYS}
        emf_attribution = {
            "method": "requestId_and_START_REPORT_boundary",
            "reliable": reliable,
            "incompleteReasons": reasons,
            "correlatedRequestIds": sorted(correlated_req_ids),
            "attributedEmfEventCount": attributed_emf_count,
            "excludedForeignEmfEventCount": excluded_foreign_emf_count,
            "unattributedEmfOnCorrelatedStreams": len(unattributed_on_correlated_streams),
            "unattributedEmfTotal": len(unattributed_emf_events),
            "mixedInvocations": mixed_invocations,
        }

    invocations = [rep for rid, rep in all_reports.items() if rid in correlated_req_ids]
    invocations.sort(key=lambda r: r.get("timestampMs") or 0)
    uncorrelated_count = len(all_reports) - len(invocations)
    baseline_failed_in_correlated = sum(baseline_failed_by_req.get(rid, 0) for rid in correlated_req_ids)

    return {
        "invocations": invocations,
        "uncorrelatedInvocationsExcluded": uncorrelated_count,
        "distinctMessageIds": len(baseline_msg_ids if variant == "baseline" else improved_msg_ids),
        "baselineLogStats": (
            {
                "successfulProcessedLogLines": baseline_processed_lines,
                "processedLogLines": baseline_processed_lines,
                "distinctMessageIds": len(baseline_msg_ids),
                "failedLogLinesInCorrelatedInvocations": baseline_failed_in_correlated,
                "failedLogLinesInWindow": baseline_failed_lines_in_window,
                "note": (
                    "successfulProcessedLogLines chỉ đếm dòng log xử lý thành công của Baseline; "
                    "không dùng làm tổng recordAttempts vì log lỗi Baseline không chứa orderId."
                ),
            }
            if variant == "baseline" else None
        ),
        "structured": (
            {
                "executed": executed_count,
                "success": success_count,
                "failed": failed_count,
                "retries": retry_count,
                "distinctMessageIds": len(improved_msg_ids),
            }
            if variant == "improved" else None
        ),
        "emfTotals": emf_totals,
        "emfAttribution": emf_attribution,
        "emfProcessingDurationsMs": emf_durations if variant == "improved" else [],
    }


def _query_lambda_metric(cw_client, fn_name, metric_name, statistic, start_dt, end_dt, period_seconds):
    if cw_client is None or not hasattr(cw_client, "get_metric_statistics"):
        return {
            "metricName": metric_name,
            "statistic": statistic,
            "periodSeconds": period_seconds,
            "datapointCount": 0,
            "value": None,
            "rawDatapoints": [],
        }
    dedup_by_ts = {}
    unkeyed_points = []
    dims = [{"Name": "FunctionName", "Value": fn_name}]
    for chunk_start, chunk_end in infra.monitoring.iter_metric_windows(
        start_dt, end_dt, period=period_seconds, max_datapoints=infra.monitoring.MAX_DATAPOINTS_PER_QUERY
    ):
        resp = infra.call_aws(
            "cloudwatch:GetMetricStatistics",
            cw_client.get_metric_statistics,
            Namespace="AWS/Lambda",
            MetricName=metric_name,
            Dimensions=dims,
            StartTime=chunk_start,
            EndTime=chunk_end,
            Period=period_seconds,
            Statistics=[statistic],
        )
        for pt in resp.get("Datapoints") or []:
            ts_raw = pt.get("Timestamp")
            if ts_raw is not None:
                key = infra.monitoring._normalize_timestamp_key(ts_raw)
                if key not in dedup_by_ts:
                    dedup_by_ts[key] = pt
            else:
                unkeyed_points.append(pt)
    points = list(dedup_by_ts.values()) + unkeyed_points
    raw_dps = []
    numeric_vals = []
    for pt in points:
        val = pt.get(statistic)
        if not isinstance(val, (int, float)) or isinstance(val, bool):
            continue
        ts_raw = pt.get("Timestamp")
        ts_str = (
            infra.monitoring._normalize_timestamp_key(ts_raw)
            if ts_raw is not None else None
        )
        raw_dps.append({"timestampUtc": ts_str, "value": float(val), "unit": pt.get("Unit")})
        numeric_vals.append(float(val))
    raw_dps.sort(key=lambda d: d["timestampUtc"] or "")
    if not numeric_vals:
        agg_val = None
    elif statistic == "Maximum":
        agg_val = max(numeric_vals)
    else:
        agg_val = sum(numeric_vals)
    return {
        "metricName": metric_name,
        "statistic": statistic,
        "periodSeconds": period_seconds,
        "datapointCount": len(numeric_vals),
        "value": agg_val,
        "rawDatapoints": raw_dps,
    }


def collect_lambda_cloudwatch_metrics(cw_client, api_fn_name, consumer_fn_name, start_ms, end_ms,
                                      period_seconds=DEFAULT_METRIC_PERIOD_SECONDS):
    """Thu thập CloudWatch native metrics riêng cho API Lambda và Consumer Lambda (missing -> None)."""
    raw_start = datetime.fromtimestamp(max(0, start_ms) / 1000.0, tz=timezone.utc)
    raw_end = datetime.fromtimestamp(max(start_ms + 60000, end_ms) / 1000.0, tz=timezone.utc) + timedelta(minutes=2)
    aligned_start, aligned_end = infra.monitoring.align_utc_minute_window(raw_start, raw_end)

    raw_data = {"api": {}, "consumer": {}}
    summary_data = {"api": {}, "consumer": {}}
    for role_key, fn_name in (("api", api_fn_name), ("consumer", consumer_fn_name)):
        for metric_name, stat in LAMBDA_CW_METRICS:
            entry = _query_lambda_metric(
                cw_client, fn_name, metric_name, stat, aligned_start, aligned_end, period_seconds
            )
            raw_data[role_key][metric_name] = entry
            summary_data[role_key][metric_name] = {
                "statistic": entry["statistic"],
                "periodSeconds": entry["periodSeconds"],
                "datapointCount": entry["datapointCount"],
                "value": entry["value"],
            }

    meta = {
        "namespace": "AWS/Lambda",
        "windowStartUtc": aligned_start.isoformat(),
        "windowEndUtc": aligned_end.isoformat(),
        "periodSeconds": period_seconds,
        "apiFunctionName": api_fn_name,
        "consumerFunctionName": consumer_fn_name,
        "doNotSumFunctionMaxima": True,
        "concurrencyNote": CONCURRENCY_NOTE,
    }
    return {
        "summary": {**meta, **summary_data},
        "raw": {**meta, **raw_data},
    }


def write_csv(path, fieldnames, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def _verify_manifest_and_config(args, manifest, inv, names):
    infra.require(
        manifest.get("task") == "W4-01"
        and manifest.get("account") == args.account
        and manifest.get("region") == args.region
        and manifest.get("prefix") == names["prefix"]
        and manifest.get("variant") == args.variant
        and manifest.get("runId") == args.run_id
        and manifest.get("gitSha") == args.git_sha,
        "Manifest W4-01 không khớp account/region/prefix/variant/runId/gitSha",
    )
    infra.require(
        manifest.get("apiCodeSha256") == args.api_zip_sha256_base64
        and manifest.get("apiCodeSha256") == inv["api_fn"]["Configuration"].get("CodeSha256"),
        "Manifest apiCodeSha256 không khớp artifact hoặc Lambda live",
    )
    infra.require(
        manifest.get("consumerCodeSha256") == args.consumer_zip_sha256_base64
        and manifest.get("consumerCodeSha256") == inv["consumer_fn"]["Configuration"].get("CodeSha256"),
        "Manifest consumerCodeSha256 không khớp artifact hoặc Lambda live",
    )
    m_cfg = manifest.get("configSnapshot") or {}
    l_cfg = inv.get("configSnapshot") or {}
    drift = [
        {"variable": k, "manifest": m_cfg.get(k), "live": l_cfg.get(k)}
        for k in IMMUTABLE_VERIFY_CONFIG_KEYS
        if m_cfg.get(k) != l_cfg.get(k)
    ]
    infra.require(not drift, f"Cấu hình live đã lệch so với lúc run: {drift}")


def run_verify(args, ctx, sleep_fn=time.sleep, clock_fn=time.time):
    names = ctx["names"]
    manifest = infra.load_manifest(ctx["manifest_path"])
    inv = fetch_stack_snapshot(args, ctx)
    _verify_manifest_and_config(args, manifest, inv, names)

    # Chờ source queue rỗng có giới hạn thời gian.
    deadline = clock_fn() + args.poll_timeout_seconds
    src_counts = infra.get_queue_counts(ctx["sqs"], inv["queue_url"])
    while any(src_counts.values()) and clock_fn() < deadline:
        sleep_fn(3)
        src_counts = infra.get_queue_counts(ctx["sqs"], inv["queue_url"])
    dlq_counts = infra.get_queue_counts(ctx["sqs"], inv["dlq_url"])

    requests = manifest["requests"]
    unique_orders = manifest["workload"]["uniqueOrders"]
    target_order_set = {o["orderId"] for o in unique_orders}

    first_sent_ms = {}
    accepted_requests = 0
    failed_requests = 0
    http_status_counts = {}
    api_lat_all = []
    api_lat_accepted = []
    for req in requests:
        st = req.get("httpStatus")
        key = str(st) if st is not None else "NETWORK_ERROR"
        http_status_counts[key] = http_status_counts.get(key, 0) + 1
        if req.get("apiLatencyMs") is not None:
            api_lat_all.append(req["apiLatencyMs"])
        if st == 202:
            accepted_requests += 1
            if req.get("apiLatencyMs") is not None:
                api_lat_accepted.append(req["apiLatencyMs"])
            oid = req["orderId"]
            sent_ms = req.get("sentAtEpochMs")
            if sent_ms is not None and (oid not in first_sent_ms or sent_ms < first_sent_ms[oid]):
                first_sent_ms[oid] = sent_ms
        else:
            failed_requests += 1

    unique_accepted_ids = set(first_sent_ms.keys())

    # Thu thập DynamoDB Orders (ConsistentRead=True, đối chiếu đầy đủ fixture & payloadFingerprint).
    order_rows = []
    e2e_latencies = []
    excluded_reasons = {
        "orderNotPersisted": 0,
        "missingOrInvalidProcessedAt": 0,
        "negativeClockSkew": 0,
        "noAccepted202Timestamp": 0,
    }
    business_side_effects = 0
    orders_persisted = 0
    orders_gt1 = 0
    missing_accepted_orders = []
    unprocessed_orders = []
    business_field_mismatches = []
    invalid_processing_count_orders = []

    for order in unique_orders:
        oid = order["orderId"]
        expected_total = order["quantity"] * order["unitPrice"]
        expected_fp = w309.compute_payload_fingerprint(
            oid, order["productId"], order["quantity"], order["unitPrice"]
        )
        item = fetch_order_item(ctx["ddb"], names["orders_table"], oid)
        pcount_opt = _ddb_num(item, "processingCount") if item is not None else None
        pcount = pcount_opt if pcount_opt is not None else 0
        status_val = _ddb_str(item, "status") or ""
        processed_at = _ddb_str(item, "processedAt")
        e2e_ms = None
        e2e_excluded_reason = ""
        row_mismatches = []
        if item is None:
            if oid in unique_accepted_ids:
                missing_accepted_orders.append(oid)
                excluded_reasons["orderNotPersisted"] += 1
                e2e_excluded_reason = "orderNotPersisted"
        else:
            orders_persisted += 1
            business_side_effects += pcount
            if pcount > 1:
                orders_gt1 += 1
            if status_val != "PROCESSED":
                unprocessed_orders.append(oid)
            if args.variant == "improved" and pcount_opt != 1:
                invalid_processing_count_orders.append({"orderId": oid, "processingCount": pcount_opt})
            elif args.variant == "baseline" and (pcount_opt is None or pcount_opt < 1):
                invalid_processing_count_orders.append({"orderId": oid, "processingCount": pcount_opt})
            if _ddb_str(item, "productId") != order["productId"]:
                row_mismatches.append("productId")
            if _ddb_num(item, "quantity") != order["quantity"]:
                row_mismatches.append("quantity")
            if _ddb_num(item, "unitPrice") != order["unitPrice"]:
                row_mismatches.append("unitPrice")
            if _ddb_num(item, "totalAmount") != expected_total:
                row_mismatches.append("totalAmount")
            if _ddb_str(item, "payloadFingerprint") != expected_fp:
                row_mismatches.append("payloadFingerprint")
            if row_mismatches:
                business_field_mismatches.append({"orderId": oid, "fields": row_mismatches})

            proc_ms = parse_iso_to_epoch_ms(processed_at)
            if oid not in first_sent_ms:
                excluded_reasons["noAccepted202Timestamp"] += 1
                e2e_excluded_reason = "noAccepted202Timestamp"
            elif proc_ms is None:
                excluded_reasons["missingOrInvalidProcessedAt"] += 1
                e2e_excluded_reason = "missingOrInvalidProcessedAt"
            else:
                delta = proc_ms - first_sent_ms[oid]
                if delta < 0:
                    excluded_reasons["negativeClockSkew"] += 1
                    e2e_excluded_reason = "negativeClockSkew"
                else:
                    e2e_ms = round(delta, 3)
                    e2e_latencies.append(e2e_ms)
        order_rows.append({
            "orderId": oid,
            "productId": order["productId"],
            "quantity": order["quantity"],
            "unitPrice": order["unitPrice"],
            "persisted": item is not None,
            "status": status_val,
            "processingCount": pcount if item is not None else "",
            "totalAmount": _ddb_num(item, "totalAmount") if item is not None and _ddb_num(item, "totalAmount") is not None else "",
            "payloadFingerprintMatches": (item is not None and _ddb_str(item, "payloadFingerprint") == expected_fp),
            "fieldMismatches": ",".join(row_mismatches),
            "processedAt": processed_at or "",
            "endToEndLatencyMs": e2e_ms if e2e_ms is not None else "",
            "endToEndExcludedReason": e2e_excluded_reason,
        })

    # Bounded CloudWatch Logs settle polling: KHÔNG dừng sớm khi mới thấy 1 datapoint OrdersReceived.
    start_ms = max(0, int(manifest["startedAtEpochMs"]) - 10000)
    settle_deadline = clock_fn() + args.logs_settle_seconds
    parsed_logs = None
    while True:
        end_ms = int(clock_fn() * 1000) + 60000
        consumer_events = fetch_log_events(ctx["logs"], names["consumer_log_group"], start_ms, end_ms)
        parsed_logs = parse_consumer_logs(consumer_events, target_order_set, variant=args.variant)
        if args.variant == "improved":
            emf_ok = (
                parsed_logs["emfAttribution"] is not None
                and parsed_logs["emfAttribution"]["reliable"]
                and parsed_logs["emfTotals"] is not None
                and parsed_logs["emfTotals"].get("OrdersReceived") is not None
                and parsed_logs["emfTotals"]["OrdersReceived"] >= accepted_requests
            )
            logs_ready = (
                accepted_requests > 0
                and len(parsed_logs["invocations"]) >= 1
                and parsed_logs["distinctMessageIds"] >= accepted_requests
                and emf_ok
                and parsed_logs["structured"]["success"] >= accepted_requests
            )
        else:
            b_stats = parsed_logs["baselineLogStats"]
            logs_ready = (
                accepted_requests > 0
                and len(parsed_logs["invocations"]) >= 1
                and parsed_logs["distinctMessageIds"] >= accepted_requests
                and b_stats["successfulProcessedLogLines"] >= accepted_requests
                and b_stats["successfulProcessedLogLines"] >= business_side_effects
            )
        if logs_ready or clock_fn() >= settle_deadline:
            break
        sleep_fn(3)

    cw_end_ms = max(int(manifest.get("finishedAtEpochMs") or 0), int(clock_fn() * 1000))
    cw_metrics = collect_lambda_cloudwatch_metrics(
        ctx.get("cw"),
        names["api_fn"],
        names["consumer_fn"],
        int(manifest["startedAtEpochMs"]),
        cw_end_ms,
        period_seconds=DEFAULT_METRIC_PERIOD_SECONDS,
    )

    lambda_durations = [i["durationMs"] for i in parsed_logs["invocations"]]
    cold_starts = sum(1 for i in parsed_logs["invocations"] if i["coldStart"])
    # Không gọi successfulProcessedLogLines của Baseline là tổng recordAttempts!
    if args.variant == "improved":
        emf_tot = parsed_logs["emfTotals"]
        record_attempts = (
            emf_tot["OrdersReceived"]
            if emf_tot is not None and emf_tot.get("OrdersReceived") is not None
            else None
        )
        record_attempts_note = (
            "Lấy từ EMF OrdersReceived đã tương quan theo requestId và ranh giới START..REPORT."
            if record_attempts is not None
            else "Thiếu hoặc không thể tương quan EMF đáng tin cậy -> giữ null."
        )
        successful_processed_lines = None
    else:
        record_attempts = None
        successful_processed_lines = parsed_logs["baselineLogStats"]["successfulProcessedLogLines"]
        record_attempts_note = (
            "Baseline không phát EMF và log lỗi `Failed to process message` không chứa orderId; "
            "không gọi successfulProcessedLogLines là tổng recordAttempts."
        )

    all_queues_drained = not any(src_counts.values())
    dlq_empty = not any(dlq_counts.values())
    all_accepted_persisted = len(unique_accepted_ids) > 0 and len(missing_accepted_orders) == 0
    business_completed = (
        all_queues_drained
        and dlq_empty
        and all_accepted_persisted
        and len(unprocessed_orders) == 0
        and len(business_field_mismatches) == 0
        and len(invalid_processing_count_orders) == 0
    )

    missing_evidence_reasons = []
    if accepted_requests == 0:
        missing_evidence_reasons.append("no_accepted_202_requests")
    if len(parsed_logs["invocations"]) == 0:
        missing_evidence_reasons.append("no_correlated_invocation_reports")
    if parsed_logs["distinctMessageIds"] < accepted_requests:
        missing_evidence_reasons.append("distinct_message_ids_lt_accepted_requests")
    if args.variant == "improved":
        attr = parsed_logs["emfAttribution"]
        if not attr or not attr["reliable"]:
            sub = ",".join((attr or {}).get("incompleteReasons") or ["unknown"])
            missing_evidence_reasons.append(f"emf_attribution_incomplete:{sub}")
        emf_tot = parsed_logs["emfTotals"]
        if emf_tot is None or emf_tot.get("OrdersReceived") is None or emf_tot["OrdersReceived"] < accepted_requests:
            missing_evidence_reasons.append("emf_orders_received_lt_accepted_requests")
        if parsed_logs["structured"]["success"] < accepted_requests:
            missing_evidence_reasons.append("structured_success_lt_accepted_requests")
    else:
        b_stats = parsed_logs["baselineLogStats"]
        if b_stats["successfulProcessedLogLines"] < accepted_requests:
            missing_evidence_reasons.append("baseline_processed_logs_lt_accepted_requests")
        if b_stats["successfulProcessedLogLines"] < business_side_effects:
            missing_evidence_reasons.append("baseline_processed_logs_lt_business_side_effects")
        if b_stats["failedLogLinesInWindow"] > 0:
            missing_evidence_reasons.append("baseline_unattributed_failed_log_lines_present")

    evidence_complete = len(missing_evidence_reasons) == 0
    run_completed = business_completed and evidence_complete

    fixture_digest = manifest["workload"].get("fixtureDigestSha256")
    if not fixture_digest and requests and all("payload" in r for r in requests):
        fixture_digest = compute_fixture_digest(requests, args.run_id)
    accepted_pattern_digest = compute_accepted_pattern_digest(requests, args.run_id)

    summary = {
        "task": "W4-01",
        "kind": "benchmark-summary",
        "verifiedAtUtc": datetime.now(timezone.utc).isoformat(),
        "account": args.account,
        "region": args.region,
        "variant": args.variant,
        "runId": args.run_id,
        "gitSha": args.git_sha,
        "apiCodeSha256": manifest["apiCodeSha256"],
        "consumerCodeSha256": manifest["consumerCodeSha256"],
        "workload": {
            "events": manifest["workload"]["events"],
            "seed": manifest["workload"]["seed"],
            "duplicateRatio": manifest["workload"]["duplicateRatio"],
            "uniqueOrdersPlanned": manifest["workload"]["uniqueCount"],
            "duplicateInputsPlanned": manifest["workload"]["duplicateCount"],
            "fixtureDigestSha256": fixture_digest,
            "acceptedPatternDigestSha256": accepted_pattern_digest,
            "rateRps": manifest["workload"]["rateRps"],
            "maxInFlight": manifest["workload"]["maxInFlight"],
            "retryOnThrottle": manifest["workload"]["retryOnThrottle"],
            "maxRetries": manifest["workload"].get("maxRetries", 0),
            "apiGetPollingUsedDuringBenchmark": False,
        },
        "configSnapshot": manifest["configSnapshot"],
        "completeness": {
            "allQueuesDrained": all_queues_drained,
            "dlqEmpty": dlq_empty,
            "allAcceptedUniqueOrdersPersisted": all_accepted_persisted,
            "missingAcceptedOrders": sorted(missing_accepted_orders),
            "unprocessedOrders": sorted(unprocessed_orders),
            "businessFieldMismatches": business_field_mismatches,
            "invalidProcessingCountOrders": invalid_processing_count_orders,
            "businessCompleted": business_completed,
            "evidenceComplete": evidence_complete,
            "missingEvidenceReasons": missing_evidence_reasons,
            "runCompleted": run_completed,
        },
        "counts": {
            "totalInputRequests": len(requests),
            "uniqueInputOrders": len(unique_orders),
            "acceptedRequests202": accepted_requests,
            "uniqueAcceptedOrders": len(unique_accepted_ids),
            "failedRequests": failed_requests,
            "httpStatusCounts": http_status_counts,
            "persistedOrders": orders_persisted,
            "businessSideEffects": business_side_effects,
            "duplicateSideEffects": max(0, business_side_effects - orders_persisted),
            "ordersWithProcessingCountGt1": orders_gt1,
            "lambdaInvocations": len(parsed_logs["invocations"]),
            "uncorrelatedInvocationsExcluded": parsed_logs["uncorrelatedInvocationsExcluded"],
            "lambdaColdStarts": cold_starts,
            "distinctMessageIds": parsed_logs["distinctMessageIds"] if parsed_logs["distinctMessageIds"] > 0 else None,
            "successfulProcessedLogLines": successful_processed_lines,
            "recordAttempts": record_attempts,
            "recordAttemptsNote": record_attempts_note,
            "baselineLogStats": parsed_logs["baselineLogStats"],
            "structured": parsed_logs["structured"],
            "emfTotals": parsed_logs["emfTotals"],
            "emfAttribution": parsed_logs["emfAttribution"],
            "sourceQueueRemaining": src_counts,
            "dlqMessages": dlq_counts,
        },
        "cloudWatchMetrics": {
            **cw_metrics["summary"],
            "rawFile": "cloudwatch_metrics.json",
        },
        "latenciesMs": {
            "definition": (
                "mean = arithmetic mean; p95 = linear interpolation on sorted finite samples "
                "(rank = 0.95 * (n - 1)); missing/unmeasurable = null (never substituted with 0)."
            ),
            "apiResponseAll": summarize_latency(api_lat_all),
            "apiResponseAccepted202": summarize_latency(api_lat_accepted),
            "lambdaReportDuration": summarize_latency(lambda_durations),
            "processingDurationEmf": (
                summarize_latency(parsed_logs["emfProcessingDurationsMs"])
                if args.variant == "improved" else None
            ),
            "endToEnd": summarize_latency(e2e_latencies),
            "endToEndSampleStats": {
                "totalUniqueAccepted": len(unique_accepted_ids),
                "validSamples": len(e2e_latencies),
                "missingSamples": excluded_reasons["orderNotPersisted"] + excluded_reasons["missingOrInvalidProcessedAt"],
                "excludedNegativeSkewSamples": excluded_reasons["negativeClockSkew"],
                "excludedReasons": excluded_reasons,
            },
        },
        "caveats": {
            "exactlyOnceClaimed": False,
            "costSavingsInferredFromDuplicateRatio": False,
            "failedRequestsRetained": True,
            "cloudWatchConcurrencyNote": CONCURRENCY_NOTE,
            "processedAtSemantics": (
                "Cả Baseline (v0.1.0-baseline:src/repositories/order.repository.ts:32 dùng "
                "if_not_exists(processedAt, :processedAt)) và Improved (PutCommand conditional write) đều "
                "giữ nguyên processedAt của lần ghi đầu tiên. Timestamp processedAt do ứng dụng sinh "
                "(prepareOrder dùng new Date().toISOString()) TRƯỚC khi DynamoDB xác nhận ghi thành công."
            ),
            "endToEndNote": (
                "Đo từ sentAtEpochMs của request 202 đầu tiên phía client đến processedAt của ứng dụng trên Lambda; "
                "chịu ảnh hưởng lệch đồng hồ client-AWS. Xem endToEndSampleStats cho số mẫu hợp lệ/thiếu/bị loại."
            ),
            "baselineVsImprovedDifferences": (
                "Xem intentionalArchitecturalDiffs và unintendedConfigDiffs trong phase compare."
            ),
        },
    }

    out_dir = Path(args.output_dir or f"artifacts/w4-01/{args.variant}-{args.run_id}")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out_dir / "cloudwatch_metrics.json").write_text(
        json.dumps(cw_metrics["raw"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    write_csv(
        out_dir / "requests.csv",
        ["seq", "orderId", "isDuplicateInput", "sentAtEpochMs", "responseAtEpochMs",
         "apiLatencyMs", "httpStatus", "apiRequestId", "messageId", "attempts", "errorTypeHeader", "error"],
        requests,
    )
    write_csv(
        out_dir / "orders.csv",
        ["orderId", "productId", "quantity", "unitPrice", "persisted", "status",
         "processingCount", "totalAmount", "payloadFingerprintMatches", "fieldMismatches",
         "processedAt", "endToEndLatencyMs", "endToEndExcludedReason"],
        order_rows,
    )
    write_csv(
        out_dir / "invocations.csv",
        ["requestId", "logStreamName", "timestampMs", "durationMs", "coldStart"],
        parsed_logs["invocations"],
    )
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"Exported raw results to: {out_dir}")
    infra.require(
        run_completed,
        f"W4-01 BENCHMARK VERIFY INCOMPLETE — không báo PASS: "
        f"businessCompleted={business_completed}, evidenceComplete={evidence_complete}, "
        f"missingAcceptedOrders={sorted(missing_accepted_orders)}, "
        f"unprocessedOrders={sorted(unprocessed_orders)}, "
        f"businessFieldMismatches={business_field_mismatches}, "
        f"invalidProcessingCountOrders={invalid_processing_count_orders}, "
        f"missingEvidenceReasons={missing_evidence_reasons}, "
        f"sourceQueue={src_counts}, dlq={dlq_counts}",
    )
    print("W4-01 BENCHMARK VERIFY PASS — hoàn thành cả nghiệp vụ và bằng chứng, raw JSON/CSV giữ nguyên request lỗi")
    return summary


def run_cleanup(args, ctx, sleep_fn=time.sleep):
    infra.require(args.apply, "Phase cleanup yêu cầu cờ --apply")
    names = ctx["names"]
    inv = fetch_stack_snapshot(args, ctx)
    mapping_uuid = inv["mapping"]["UUID"]
    if inv["mapping"]["State"] != "Disabled":
        infra.call_aws("lambda:UpdateEventSourceMapping", ctx["lam"].update_event_source_mapping,
                       UUID=mapping_uuid, Enabled=False)
        infra.wait_until(
            lambda: infra.call_aws("lambda:GetEventSourceMapping", ctx["lam"].get_event_source_mapping,
                                   UUID=mapping_uuid),
            lambda m: m["State"] == "Disabled",
            "disable mapping",
            sleep_fn=sleep_fn,
        )
    src_counts = infra.assert_queue_stably_empty(ctx["sqs"], inv["queue_url"], names["queue"], sleep_fn)
    dlq_counts = infra.assert_queue_stably_empty(ctx["sqs"], inv["dlq_url"], names["dlq"], sleep_fn)
    print("Cleanup state:", json.dumps({"mapping": "Disabled", "sourceQueue": src_counts, "dlq": dlq_counts}))
    print("W4-01 BENCHMARK CLEANUP PASS — không purge queue, không xóa tài nguyên")
    return {"mapping": "Disabled", "sourceQueue": src_counts, "dlq": dlq_counts}


def _cw_metric_val(summary, role_key, metric_name):
    return (
        ((summary.get("cloudWatchMetrics") or {}).get(role_key) or {}).get(metric_name) or {}
    ).get("value")


def run_compare(args):
    base = infra.load_manifest(args.baseline_summary)
    imp = infra.load_manifest(args.improved_summary)
    infra.require(
        base.get("kind") == "benchmark-summary" and imp.get("kind") == "benchmark-summary",
        "Phase compare yêu cầu cả hai file là benchmark-summary hợp lệ",
    )
    infra.require(
        base.get("variant") == "baseline" and imp.get("variant") == "improved",
        f"Sai variant cho compare: baseline={base.get('variant')!r}, improved={imp.get('variant')!r}",
    )
    bw = base.get("workload") or {}
    iw = imp.get("workload") or {}
    for key in ("events", "seed", "duplicateRatio"):
        infra.require(
            bw.get(key) == iw.get(key),
            f"Hai benchmark không tương đương trường workload.{key}: {bw.get(key)} != {iw.get(key)}",
        )
    if bw.get("fixtureDigestSha256") is not None and iw.get("fixtureDigestSha256") is not None:
        infra.require(
            bw.get("fixtureDigestSha256") == iw.get("fixtureDigestSha256"),
            "Hai benchmark không dùng cùng fixture (fixtureDigestSha256 khác nhau)",
        )

    b_cfg = base.get("configSnapshot") or {}
    i_cfg = imp.get("configSnapshot") or {}
    all_cfg_keys = sorted(set(b_cfg.keys()) | set(i_cfg.keys()))
    control_diffs = [
        {"variable": k, "baseline": b_cfg.get(k), "improved": i_cfg.get(k)}
        for k in all_cfg_keys
        if b_cfg.get(k) != i_cfg.get(k)
    ]
    intentional_diffs = [d for d in control_diffs if d["variable"] in INTENTIONAL_ARCHITECTURAL_CONFIG_KEYS]
    unintended_diffs = [d for d in control_diffs if d["variable"] not in INTENTIONAL_ARCHITECTURAL_CONFIG_KEYS]

    ineligible = []
    b_comp = base.get("completeness") or {}
    i_comp = imp.get("completeness") or {}
    if not b_comp.get("runCompleted"):
        ineligible.append("baseline_run_incomplete")
    if b_comp.get("evidenceComplete") is False:
        ineligible.append("baseline_evidence_incomplete")
    if not i_comp.get("runCompleted"):
        ineligible.append("improved_run_incomplete")
    if i_comp.get("evidenceComplete") is False:
        ineligible.append("improved_evidence_incomplete")

    # Kiểm tra tương thích cấu hình gửi workload (rateRps, maxInFlight, retryOnThrottle, maxRetries).
    if bw.get("rateRps") != iw.get("rateRps"):
        ineligible.append("workload_rate_rps_mismatch")
    if bw.get("maxInFlight") != iw.get("maxInFlight"):
        ineligible.append("workload_max_in_flight_mismatch")
    if bw.get("retryOnThrottle") != iw.get("retryOnThrottle"):
        ineligible.append("workload_retry_on_throttle_mismatch")
    if bw.get("maxRetries", 0) != iw.get("maxRetries", 0):
        ineligible.append("workload_max_retries_mismatch")
    if bw.get("retryOnThrottle") or iw.get("retryOnThrottle"):
        ineligible.append("client_retry_enabled_not_primary_control_benchmark")

    # Kiểm tra 100% HTTP 202 và cùng accepted workload.
    bc = base["counts"]
    ic = imp["counts"]
    if bc["acceptedRequests202"] != bc["totalInputRequests"]:
        ineligible.append("baseline_not_100pct_http_202")
    if ic["acceptedRequests202"] != ic["totalInputRequests"]:
        ineligible.append("improved_not_100pct_http_202")
    if bc["acceptedRequests202"] != ic["acceptedRequests202"]:
        ineligible.append("accepted_202_count_mismatch")
    if bc["uniqueAcceptedOrders"] != ic["uniqueAcceptedOrders"]:
        ineligible.append("unique_accepted_orders_mismatch")
    if (
        bw.get("acceptedPatternDigestSha256") is not None
        and iw.get("acceptedPatternDigestSha256") is not None
        and bw.get("acceptedPatternDigestSha256") != iw.get("acceptedPatternDigestSha256")
    ):
        ineligible.append("accepted_workload_pattern_mismatch")

    # Kiểm tra cấu hình AWS dùng chung.
    for diff in unintended_diffs:
        ineligible.append(f"unintended_aws_config_mismatch:{diff['variable']}")

    # Kiểm tra provenance và artifact SHA256.
    b_git, i_git = base.get("gitSha"), imp.get("gitSha")
    b_api_sha, i_api_sha = base.get("apiCodeSha256"), imp.get("apiCodeSha256")
    b_con_sha, i_con_sha = base.get("consumerCodeSha256"), imp.get("consumerCodeSha256")
    if not all((b_git, i_git, b_api_sha, i_api_sha, b_con_sha, i_con_sha)):
        ineligible.append("missing_provenance_or_artifact_sha256")
    else:
        if b_git == i_git:
            ineligible.append("identical_git_sha_between_baseline_and_improved")
        if b_con_sha == i_con_sha:
            ineligible.append("identical_consumer_artifact_sha256")

    if bc["duplicateSideEffects"] <= 0:
        ineligible.append("baseline_has_no_duplicate_side_effects")

    eligible = len(ineligible) == 0
    dup_reduction_pct = None
    if eligible:
        b_dup = bc["duplicateSideEffects"]
        i_dup = ic["duplicateSideEffects"]
        dup_reduction_pct = round(((b_dup - i_dup) / b_dup) * 100.0, 2)

    metrics_rows = [
        ("totalInputRequests", bc["totalInputRequests"], ic["totalInputRequests"]),
        ("uniqueInputOrders", bc["uniqueInputOrders"], ic["uniqueInputOrders"]),
        ("acceptedRequests202", bc["acceptedRequests202"], ic["acceptedRequests202"]),
        ("uniqueAcceptedOrders", bc["uniqueAcceptedOrders"], ic["uniqueAcceptedOrders"]),
        ("failedRequests", bc["failedRequests"], ic["failedRequests"]),
        ("persistedOrders", bc["persistedOrders"], ic["persistedOrders"]),
        ("businessSideEffects", bc["businessSideEffects"], ic["businessSideEffects"]),
        ("duplicateSideEffects", bc["duplicateSideEffects"], ic["duplicateSideEffects"]),
        ("duplicateSideEffectReductionPct", None, dup_reduction_pct),
        ("ordersWithProcessingCountGt1", bc["ordersWithProcessingCountGt1"], ic["ordersWithProcessingCountGt1"]),
        ("lambdaInvocations", bc["lambdaInvocations"], ic["lambdaInvocations"]),
        ("successfulProcessedLogLines", bc.get("successfulProcessedLogLines"), None),
        ("recordAttempts", bc["recordAttempts"], ic["recordAttempts"]),
        ("dlqVisible", bc["dlqMessages"]["ApproximateNumberOfMessages"],
         ic["dlqMessages"]["ApproximateNumberOfMessages"]),
        ("cwApiConcurrentExecutionsMax", _cw_metric_val(base, "api", "ConcurrentExecutions"),
         _cw_metric_val(imp, "api", "ConcurrentExecutions")),
        ("cwApiInvocationsSum", _cw_metric_val(base, "api", "Invocations"),
         _cw_metric_val(imp, "api", "Invocations")),
        ("cwApiErrorsSum", _cw_metric_val(base, "api", "Errors"),
         _cw_metric_val(imp, "api", "Errors")),
        ("cwApiThrottlesSum", _cw_metric_val(base, "api", "Throttles"),
         _cw_metric_val(imp, "api", "Throttles")),
        ("cwConsumerConcurrentExecutionsMax", _cw_metric_val(base, "consumer", "ConcurrentExecutions"),
         _cw_metric_val(imp, "consumer", "ConcurrentExecutions")),
        ("cwConsumerInvocationsSum", _cw_metric_val(base, "consumer", "Invocations"),
         _cw_metric_val(imp, "consumer", "Invocations")),
        ("cwConsumerErrorsSum", _cw_metric_val(base, "consumer", "Errors"),
         _cw_metric_val(imp, "consumer", "Errors")),
        ("cwConsumerThrottlesSum", _cw_metric_val(base, "consumer", "Throttles"),
         _cw_metric_val(imp, "consumer", "Throttles")),
        ("apiResponseAllMeanMs", base["latenciesMs"]["apiResponseAll"]["mean"],
         imp["latenciesMs"]["apiResponseAll"]["mean"]),
        ("apiResponseAllP95Ms", base["latenciesMs"]["apiResponseAll"]["p95"],
         imp["latenciesMs"]["apiResponseAll"]["p95"]),
        ("lambdaReportDurationMeanMs", base["latenciesMs"]["lambdaReportDuration"]["mean"],
         imp["latenciesMs"]["lambdaReportDuration"]["mean"]),
        ("lambdaReportDurationP95Ms", base["latenciesMs"]["lambdaReportDuration"]["p95"],
         imp["latenciesMs"]["lambdaReportDuration"]["p95"]),
        ("processingDurationEmfMeanMs", None,
         (imp["latenciesMs"]["processingDurationEmf"] or {}).get("mean")),
        ("processingDurationEmfP95Ms", None,
         (imp["latenciesMs"]["processingDurationEmf"] or {}).get("p95")),
        ("endToEndMeanMs", base["latenciesMs"]["endToEnd"]["mean"],
         imp["latenciesMs"]["endToEnd"]["mean"]),
        ("endToEndP95Ms", base["latenciesMs"]["endToEnd"]["p95"],
         imp["latenciesMs"]["endToEnd"]["p95"]),
    ]
    comparison = {
        "task": "W4-01",
        "kind": "benchmark-comparison",
        "generatedAtUtc": datetime.now(timezone.utc).isoformat(),
        "workload": bw,
        "provenance": {
            "baselineRunId": base.get("runId"),
            "improvedRunId": imp.get("runId"),
            "baselineGitSha": b_git,
            "improvedGitSha": i_git,
            "baselineApiCodeSha256": b_api_sha,
            "improvedApiCodeSha256": i_api_sha,
            "baselineConsumerCodeSha256": b_con_sha,
            "improvedConsumerCodeSha256": i_con_sha,
        },
        "baselineRunId": base["runId"],
        "improvedRunId": imp["runId"],
        "baselineGitSha": b_git,
        "improvedGitSha": i_git,
        "improvementRatioEligible": eligible,
        "ineligibleReasons": ineligible,
        "duplicateSideEffectReductionPct": dup_reduction_pct,
        "intentionalArchitecturalDiffs": intentional_diffs,
        "unintendedConfigDiffs": unintended_diffs,
        "controlVariableDiffs": control_diffs,
        "cloudWatchConcurrencyNote": CONCURRENCY_NOTE,
        "metrics": [{"metric": m, "baseline": b, "improved": i} for m, b, i in metrics_rows],
        "caveats": {
            "exactlyOnceClaimed": False,
            "costSavingsInferredFromDuplicateRatio": False,
            "note": (
                "Benchmark đối chứng chính dùng cùng workload, không bật client retry (retryOnThrottle=false), "
                "đạt 100% HTTP 202 và hoàn tất cả nghiệp vụ lẫn bằng chứng trước khi tính tỷ lệ giảm duplicate side effects."
            ),
        },
    }
    out_dir = Path(args.output_dir or f"artifacts/w4-01/compare-{bw['events']}events")
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "comparison.json").write_text(
        json.dumps(comparison, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    write_csv(out_dir / "comparison.csv", ["metric", "baseline", "improved"], comparison["metrics"])
    print(json.dumps(comparison, indent=2, ensure_ascii=False))
    print(f"Exported comparison to: {out_dir}")
    return comparison


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--phase", choices=["preflight", "run", "verify", "cleanup", "compare"], required=True)
    parser.add_argument("--account", default=None)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--prefix", default=infra.DEFAULT_PREFIX)
    parser.add_argument("--variant", choices=["baseline", "improved"], default="improved")
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--git-sha", default=None)
    parser.add_argument("--api-zip-sha256-base64", default=None)
    parser.add_argument("--consumer-zip-sha256-base64", default=None)
    parser.add_argument("--events", type=int, default=10)
    parser.add_argument("--allow-custom-events", action="store_true")
    parser.add_argument("--duplicate-ratio", type=float, default=DEFAULT_DUPLICATE_RATIO)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--rate-rps", type=float, default=DEFAULT_RATE_RPS)
    parser.add_argument("--max-in-flight", type=int, default=DEFAULT_MAX_IN_FLIGHT)
    parser.add_argument("--enable-mapping", action="store_true",
                        help="Cho phép bật Event Source Mapping tường minh trong --phase run nếu đang Disabled.")
    parser.add_argument("--retry-on-throttle", action="store_true")
    parser.add_argument("--max-retries", type=int, default=3)
    parser.add_argument("--poll-timeout-seconds", type=int, default=DEFAULT_POLL_TIMEOUT_SECONDS)
    parser.add_argument("--logs-settle-seconds", type=int, default=DEFAULT_LOGS_SETTLE_SECONDS)
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--baseline-summary", default=None)
    parser.add_argument("--improved-summary", default=None)
    parser.add_argument("--apply", action="store_true")
    return parser


def main():
    args = build_parser().parse_args()
    try:
        validate_args(args)
        if args.phase == "compare":
            run_compare(args)
            return
        ctx = build_context(args)
        if args.phase == "preflight":
            run_preflight(args, ctx)
        elif args.phase == "run":
            run_benchmark(args, ctx)
        elif args.phase == "verify":
            run_verify(args, ctx)
        else:
            run_cleanup(args, ctx)
    except infra.ImprovedAwsAccessDeniedError:
        sys.exit(2)


if __name__ == "__main__":
    main()
