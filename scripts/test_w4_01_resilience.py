"""Kiểm thử bổ sung W4-01 trên AWS Learner Lab: live HTTP 429, timeout 10s và hard crash SIGKILL.

Hỗ trợ 3 case qua --case throttle429|timeout10s|hardcrash và 4 phase --phase preflight|run|verify|cleanup:
- throttle429: gửi burst có giới hạn (15..30 request) tới GET /health (stage rate=5, burst=10);
  phân biệt rõ HTTP 429 (API Gateway), HTTP 503 (Service Unavailable — chỉ quy kết Lambda concurrency throttling
  khi có bằng chứng metric AWS/Lambda Throttles hoặc header/log xác nhận) và các 5xx khác;
  thu thập requestIdHeader và đối chiếu best-effort với CloudWatch metrics/logs API Lambda (None nếu thiếu datapoint).
- timeout10s: bật ORDER_TEST_FAULT_MODE=post_write_timeout (mặc định delay 15000ms > Timeout 10s)
  để AWS runtime thực sự ngắt invocation; verify yêu cầu tương quan đúng requestId của lần ghi đầu tiên
  (`EXECUTED(created=true, attempt=1)`) với runtime log ("Task timed out after 10." / "Status: timeout"),
  retry cùng messageId ở requestId khác (`EXECUTED(created=false)` -> `SUCCESS`), processingCount=1,
  Idempotency record COMPLETED và queue/DLQ rỗng.
- hardcrash: bật ORDER_TEST_FAULT_MODE=post_write_hard_crash (gửi SIGKILL tới tiến trình Node.js
  sau khi ghi Orders — ĐÂY LÀ SIGKILL, KHÔNG PHẢI OOM); verify yêu cầu runtime exit log ("signal: killed" /
  "Runtime.ExitError") tương quan đúng requestId của attempt 1, KHÔNG chấp nhận SimulatedPostWriteCrashError,
  retry cùng messageId ở requestId khác, processingCount=1, Idempotency record COMPLETED và queue/DLQ rỗng.

Lưu ý: Khi runtime bị ngắt bởi timeout 10s hoặc SIGKILL trước khi trả SQSBatchResponse, cơ chế
ReportBatchItemFailures (partial batch response) KHÔNG có tác dụng cho invocation đó — toàn bộ batch
quay lại SQS sau VisibilityTimeout.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import sys
import time

try:
    from scripts import improved_aws as infra
    from scripts import test_w3_09_integration as w309
except ImportError:  # Hỗ trợ chạy phẳng trên AWS CloudShell.
    import improved_aws as infra
    import test_w3_09_integration as w309

DEFAULT_BURST_REQUESTS = 24
MIN_BURST_REQUESTS = 15
MAX_BURST_REQUESTS = 30
DEFAULT_CONCURRENCY = 12
DEFAULT_TIMEOUT_DELAY_MS = 15000
FAULT_ENV_KEYS = ("ORDER_TEST_FAULT_MODE", "ORDER_TEST_FAULT_ORDER_ID", "ORDER_TEST_TIMEOUT_DELAY_MS")
REPORT_REQ_RE = re.compile(r"REPORT\s+RequestId:\s+(\S+)")
PARTIAL_BATCH_TERMINATION_NOTE = (
    "NONE — khi Lambda bị timeout hoặc SIGKILL trước khi trả SQSBatchResponse, "
    "partial batch response không có tác dụng; toàn bộ batch quay lại SQS sau VisibilityTimeout."
)


def compute_powertools_idempotency_key(order_id, key_prefix="order-processing"):
    """Tính khóa DynamoDB của @aws-lambda-powertools/idempotency cho eventKeyJmesPath='orderId'.

    Đã xác minh thực nghiệm với evidence W2-10 (W2-10-idempotency-records_logs.txt):
    key = f"{key_prefix}#{base64(md5(json.dumps(order_id)))}"
    """
    digest = hashlib.md5(json.dumps(order_id).encode("utf-8")).digest()
    return f"{key_prefix}#{base64.b64encode(digest).decode('ascii')}"


def validate_args(args):
    infra.require(re.fullmatch(r"\d{12}", args.account), "Account ID không hợp lệ")
    infra.require(re.fullmatch(r"[a-z0-9-]+", args.prefix) and len(args.prefix) <= 40, "Prefix không hợp lệ")
    infra.require(re.fullmatch(r"W401-\d{14}", args.run_id), "Run ID phải theo định dạng W401-yyyyMMddHHmmss")
    infra.require(re.fullmatch(r"[0-9a-f]{40}", args.git_sha), "Git SHA không hợp lệ (cần đúng 40 ký tự hex)")
    infra.require(bool(args.api_zip_sha256_base64 and infra.BASE64_SHA256_RE.fullmatch(args.api_zip_sha256_base64)),
                  "API ZIP SHA256 Base64 không hợp lệ")
    infra.require(bool(args.zip_sha256_base64 and infra.BASE64_SHA256_RE.fullmatch(args.zip_sha256_base64)),
                  "Consumer ZIP SHA256 Base64 không hợp lệ")
    infra.require(MIN_BURST_REQUESTS <= args.burst_requests <= MAX_BURST_REQUESTS,
                  f"--burst-requests phải trong khoảng {MIN_BURST_REQUESTS}..{MAX_BURST_REQUESTS}")
    infra.require(1 <= args.concurrency <= 20, "--concurrency phải trong khoảng 1..20")
    infra.require(11000 <= args.timeout_delay_ms <= 30000,
                  "--timeout-delay-ms phải trong [11000, 30000] để vượt Lambda timeout 10s")
    infra.require(30 <= args.timeout_seconds <= 600, "--timeout-seconds phải trong [30, 600]")
    if args.phase in ("preflight", "verify"):
        infra.require(not args.apply, f"Phase {args.phase} chỉ đọc, không dùng cờ --apply")


def default_manifest_path(case, run_id):
    return f".w4-01-{case}-{run_id}.json"


def target_order_id(run_id):
    return f"{run_id}-FAULT"


def build_context(args, session=None, http_requester=None):
    validate_args(args)
    sess, config = infra.make_session(args.region, session)
    sts = infra.make_client(sess, config, "sts")
    actual = infra.call_aws("sts:GetCallerIdentity", sts.get_caller_identity)["Account"]
    infra.require(actual == args.account, f"Sai AWS Account: {actual} != {args.account}")

    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Case:", args.case.upper())
    print("Phase:", args.phase.upper())
    print("Run ID:", args.run_id)
    print("Git SHA:", args.git_sha)
    print("Apply:", bool(args.apply), flush=True)

    names = infra.resource_names(args.prefix)
    ctx = {
        "session": sess,
        "ddb": infra.make_client(sess, config, "dynamodb"),
        "sqs": infra.make_client(sess, config, "sqs"),
        "lam": infra.make_client(sess, config, "lambda"),
        "api": infra.make_client(sess, config, "apigatewayv2"),
        "logs": infra.make_client(sess, config, "logs"),
        "cw": infra.make_client(sess, config, "cloudwatch"),
        "names": names,
        "http": http_requester or (w309.make_http_requester(sess, args.region) if args.phase == "run" else None),
        "manifest_path": args.manifest or default_manifest_path(args.case, args.run_id),
    }
    inv = infra.fetch_inventory(ctx, args.account, args.region)
    infra.require(inv["api_fn"] is not None and inv["consumer_fn"] is not None, "Thiếu Lambda API/Consumer")
    infra.require(inv["queue_url"] is not None and inv["dlq_url"] is not None, "Thiếu SQS Source/DLQ")
    infra.require(inv["orders_table"] is not None and inv["idempotency_table"] is not None,
                  "Thiếu bảng DynamoDB Orders/Idempotency")
    infra.require(inv["http_api"] is not None, f"Thiếu HTTP API {names['http_api']}")
    infra.validate_existing_ownership(ctx, inv, args.account, args.region, allow_untagged_logs=True)

    api_cfg = inv["api_fn"]["Configuration"]
    consumer_cfg = inv["consumer_fn"]["Configuration"]
    lab_role_arn = f"arn:aws:iam::{args.account}:role/LabRole"
    infra.require(api_cfg["Role"] == lab_role_arn and consumer_cfg["Role"] == lab_role_arn,
                  "Lambda không dùng LabRole")
    infra.require(api_cfg.get("CodeSha256") == args.api_zip_sha256_base64,
                  "CodeSha256 API Lambda không khớp artifact")
    infra.require(consumer_cfg.get("CodeSha256") == args.zip_sha256_base64,
                  "CodeSha256 Consumer Lambda không khớp artifact")
    mappings = infra.list_pages("lambda:ListEventSourceMappings", ctx["lam"], "list_event_source_mappings",
                                "EventSourceMappings", FunctionName=names["consumer_fn"])
    infra.require(len(mappings) == 1, f"Consumer có {len(mappings)} Event Source Mapping (kỳ vọng 1)")
    expected_queue_arn = infra.arn(args.region, args.account, "sqs", names["queue"])
    infra.require(
        mappings[0].get("EventSourceArn") == expected_queue_arn
        and mappings[0].get("FunctionArn") == consumer_cfg.get("FunctionArn"),
        f"Event Source Mapping không khớp đúng source queue ({expected_queue_arn}) "
        f"hoặc Consumer Lambda ({consumer_cfg.get('FunctionArn')})",
    )
    conc = infra.compute_account_concurrency(ctx, inv, names)
    infra.require(conc["totalReserved"] <= infra.LAB_MAX_CONCURRENCY,
                  f"Tổng reserved concurrency {conc['totalReserved']} vượt giới hạn {infra.LAB_MAX_CONCURRENCY}")
    inv["mapping"] = mappings[0]
    inv["concurrency"] = conc
    ctx["inv"] = inv
    return ctx


def _update_consumer_env(ctx, updates, remove_keys=()):
    fn_name = ctx["names"]["consumer_fn"]
    cfg = infra.call_aws("lambda:GetFunctionConfiguration", ctx["lam"].get_function_configuration,
                         FunctionName=fn_name)
    env = dict(cfg.get("Environment", {}).get("Variables", {}))
    for key in remove_keys:
        env.pop(key, None)
    env.update(updates)
    infra.call_aws("lambda:UpdateFunctionConfiguration", ctx["lam"].update_function_configuration,
                   FunctionName=fn_name, Environment={"Variables": env})
    infra.call_aws("lambda:WaitFunctionUpdated",
                   lambda: ctx["lam"].get_waiter("function_updated_v2").wait(FunctionName=fn_name))
    return env


def _set_mapping_enabled(ctx, enabled, sleep_fn=time.sleep):
    uid = ctx["inv"]["mapping"]["UUID"]
    current = infra.call_aws("lambda:GetEventSourceMapping", ctx["lam"].get_event_source_mapping, UUID=uid)
    target_state = "Enabled" if enabled else "Disabled"
    if current["State"] == target_state:
        return
    infra.call_aws("lambda:UpdateEventSourceMapping", ctx["lam"].update_event_source_mapping,
                   UUID=uid, Enabled=enabled)
    infra.wait_until(
        lambda: infra.call_aws("lambda:GetEventSourceMapping", ctx["lam"].get_event_source_mapping, UUID=uid),
        lambda m: m["State"] == target_state,
        f"mapping {target_state}",
        sleep_fn=sleep_fn,
    )


def _fetch_order(ctx, order_id):
    return infra.call_aws("dynamodb:GetItem", ctx["ddb"].get_item,
                          TableName=ctx["names"]["orders_table"],
                          Key={"orderId": {"S": order_id}},
                          ConsistentRead=True).get("Item")


def _fetch_idempotency_record(ctx, order_id):
    key = compute_powertools_idempotency_key(order_id)
    item = infra.call_aws("dynamodb:GetItem", ctx["ddb"].get_item,
                          TableName=ctx["names"]["idempotency_table"],
                          Key={"id": {"S": key}},
                          ConsistentRead=True).get("Item")
    return key, item


def _fetch_logs(ctx, log_group, start_ms, end_ms):
    events = []
    token = None
    while True:
        kwargs = {"logGroupName": log_group, "startTime": start_ms, "endTime": end_ms}
        if token:
            kwargs["nextToken"] = token
        resp = infra.call_aws("logs:FilterLogEvents", ctx["logs"].filter_log_events, **kwargs)
        events.extend(resp.get("events", []))
        token = resp.get("nextToken")
        if not token:
            break
    return events


def _cw_sum_or_none(cw_client, namespace, metric_name, dims, start_ms, end_ms):
    """Truy vấn CloudWatch Sum trong cửa sổ hẹp; thiếu datapoint trả None (KHÔNG trả 0)."""
    if cw_client is None or not hasattr(cw_client, "get_metric_statistics"):
        return None
    start_dt = datetime.fromtimestamp(start_ms / 1000.0, tz=timezone.utc).replace(second=0, microsecond=0)
    end_dt = datetime.fromtimestamp(end_ms / 1000.0, tz=timezone.utc).replace(second=0, microsecond=0) + timedelta(minutes=2)
    try:
        resp = cw_client.get_metric_statistics(
            Namespace=namespace,
            MetricName=metric_name,
            Dimensions=dims,
            StartTime=start_dt,
            EndTime=end_dt,
            Period=60,
            Statistics=["Sum"],
        )
    except Exception:
        return None
    pts = resp.get("Datapoints") or []
    return sum(float(p["Sum"]) for p in pts if "Sum" in p) if pts else None


def run_preflight(args, ctx, sleep_fn=time.sleep):
    inv = ctx["inv"]
    names = ctx["names"]
    c_cfg = inv["consumer_fn"]["Configuration"]
    env = c_cfg.get("Environment", {}).get("Variables", {})
    infra.require(env.get("ORDER_TEST_FAULT_MODE", "off") == "off" and not env.get("ORDER_TEST_FAULT_ORDER_ID"),
                  "Fault injection chưa tắt trước preflight")
    infra.assert_queue_stably_empty(ctx["sqs"], inv["queue_url"], names["queue"], sleep_fn)
    dlq = infra.assert_queue_stably_empty(ctx["sqs"], inv["dlq_url"], names["dlq"], sleep_fn)
    if args.case == "throttle429":
        stage = infra.call_aws("apigatewayv2:GetStage", ctx["api"].get_stage,
                               ApiId=inv["http_api"]["ApiId"], StageName="$default")
        ds = stage.get("DefaultRouteSettings", {})
        infra.require(ds.get("ThrottlingBurstLimit") == infra.STAGE_THROTTLE_BURST
                      and float(ds.get("ThrottlingRateLimit", 0)) == infra.STAGE_THROTTLE_RATE,
                      f"Stage throttling không khớp thiết kế {infra.STAGE_THROTTLE_BURST}/{infra.STAGE_THROTTLE_RATE}")
    else:
        infra.require(c_cfg.get("Timeout") == 10, f"Consumer timeout {c_cfg.get('Timeout')} != 10s")
        infra.require(_fetch_order(ctx, target_order_id(args.run_id)) is None,
                      f"orderId {target_order_id(args.run_id)} đã tồn tại")
    print(json.dumps({
        "case": args.case,
        "consumerTimeout": c_cfg.get("Timeout"),
        "mappingState": inv["mapping"]["State"],
        "dlqCounts": dlq,
        "totalReservedConcurrency": inv["concurrency"]["totalReserved"],
    }))
    print(f"W4-01 {args.case.upper()} PREFLIGHT PASS — chỉ đọc")
    return True


def run_case(args, ctx, sleep_fn=time.sleep, clock_fn=time.time):
    infra.require(args.apply, "Phase run yêu cầu cờ --apply")
    inv = ctx["inv"]
    names = ctx["names"]
    started_ms = int(clock_fn() * 1000)

    if args.case == "throttle429":
        endpoint = inv["http_api"]["ApiEndpoint"]

        def call_health(seq):
            t0 = clock_fn()
            try:
                resp = ctx["http"]("GET", endpoint, "/health", None, signed=True)
                status = resp.get("status")
                err_hdr = resp.get("errorTypeHeader")
                req_id_hdr = resp.get("requestIdHeader")
                body = resp.get("body")
            except Exception as exc:
                status, err_hdr, req_id_hdr, body = None, None, None, {"error": type(exc).__name__}
            t1 = clock_fn()
            return {
                "seq": seq,
                "status": status,
                "requestIdHeader": req_id_hdr,
                "errorTypeHeader": err_hdr,
                "latencyMs": round((t1 - t0) * 1000.0, 3),
                "message": body.get("message") if isinstance(body, dict) else None,
            }

        with ThreadPoolExecutor(max_workers=args.concurrency) as pool:
            responses = list(pool.map(call_health, range(1, args.burst_requests + 1)))
        responses.sort(key=lambda r: r["seq"])
        manifest = {
            "task": "W4-01", "case": "throttle429", "account": args.account, "region": args.region,
            "prefix": names["prefix"], "runId": args.run_id, "gitSha": args.git_sha,
            "apiId": inv["http_api"]["ApiId"],
            "apiZipSha256Base64": args.api_zip_sha256_base64,
            "consumerZipSha256Base64": args.zip_sha256_base64,
            "burstRequests": args.burst_requests, "concurrency": args.concurrency,
            "startedAtEpochMs": started_ms, "finishedAtEpochMs": int(clock_fn() * 1000),
            "responses": responses,
        }
        infra.save_manifest(ctx["manifest_path"], manifest)
        print("W4-01 THROTTLE429 RUN DONE —", ctx["manifest_path"])
        return manifest

    oid = target_order_id(args.run_id)
    infra.assert_queue_stably_empty(ctx["sqs"], inv["queue_url"], names["queue"], sleep_fn)
    infra.assert_queue_stably_empty(ctx["sqs"], inv["dlq_url"], names["dlq"], sleep_fn)
    infra.require(_fetch_order(ctx, oid) is None, f"orderId đã tồn tại: {oid}")
    mode = "post_write_timeout" if args.case == "timeout10s" else "post_write_hard_crash"
    updates = {"ORDER_TEST_FAULT_MODE": mode, "ORDER_TEST_FAULT_ORDER_ID": oid}
    remove_keys = ()
    if mode == "post_write_timeout":
        updates["ORDER_TEST_TIMEOUT_DELAY_MS"] = str(args.timeout_delay_ms)
    else:
        remove_keys = ("ORDER_TEST_TIMEOUT_DELAY_MS",)

    _update_consumer_env(ctx, updates, remove_keys=remove_keys)
    _set_mapping_enabled(ctx, True, sleep_fn=sleep_fn)
    payload = w309.make_order_payload(oid)
    resp = ctx["http"]("POST", inv["http_api"]["ApiEndpoint"], "/orders", payload, signed=True)
    infra.require(resp.get("status") == 202, f"Gửi đơn {oid} thất bại: HTTP {resp.get('status')}")
    body = resp.get("body") if isinstance(resp.get("body"), dict) else {}
    manifest = {
        "task": "W4-01", "case": args.case, "faultMode": mode, "orderId": oid,
        "apiRequestId": resp.get("requestIdHeader"),
        "messageId": body.get("messageId"),  # None nếu API không trả messageId; verify sẽ lấy từ Consumer log.
        "payloadFingerprint": w309.compute_payload_fingerprint(
            oid, w309.DEFAULT_PRODUCT_ID, w309.DEFAULT_QUANTITY, w309.DEFAULT_UNIT_PRICE
        ),
        "account": args.account, "region": args.region, "prefix": names["prefix"],
        "runId": args.run_id, "gitSha": args.git_sha,
        "apiZipSha256Base64": args.api_zip_sha256_base64,
        "consumerZipSha256Base64": args.zip_sha256_base64,
        "startedAtEpochMs": started_ms, "submittedResponse": resp,
    }
    infra.save_manifest(ctx["manifest_path"], manifest)
    print(f"W4-01 {args.case.upper()} RUN DONE — orderId={oid}, apiRequestId={manifest['apiRequestId']}")
    return manifest


def _validate_manifest(manifest, args, names):
    infra.require(
        manifest.get("task") == "W4-01"
        and manifest.get("case") == args.case
        and manifest.get("account") == args.account
        and manifest.get("region") == args.region
        and manifest.get("prefix") == names["prefix"]
        and manifest.get("runId") == args.run_id
        and manifest.get("gitSha") == args.git_sha,
        "Manifest W4-01 không khớp case/account/region/prefix/runId/gitSha",
    )
    infra.require(
        manifest.get("apiZipSha256Base64") == args.api_zip_sha256_base64
        and manifest.get("consumerZipSha256Base64") == args.zip_sha256_base64,
        "Manifest W4-01 không khớp artifact SHA256 (API/Consumer)",
    )


def _is_sigkill_runtime_line(msg):
    return bool(re.search(r"signal:\s*killed", msg, re.IGNORECASE) or re.search(r"\bSIGKILL\b", msg))


def _extract_runtime_evidence(events, order_id, expected_message_id=None):
    executed_created = []
    executed_retry = []
    success_retry = []
    simulated_post_write_by_req = set()
    js_timeout_by_req = set()
    runtime_timeout_lines = []
    runtime_hard_crash_lines = []
    runtime_generic_exit_only_lines = []

    for ev in events:
        msg = ev.get("message", "")
        if "Task timed out after 10." in msg or "Status: timeout" in msg:
            runtime_timeout_lines.append(msg)
        if _is_sigkill_runtime_line(msg):
            runtime_hard_crash_lines.append(msg)
        elif "Runtime.ExitError" in msg:
            runtime_generic_exit_only_lines.append(msg)
        parsed = w309.parse_log_entry(msg)
        if not parsed or parsed.get("orderId") != order_id:
            continue
        if expected_message_id and parsed.get("messageId") and parsed.get("messageId") != expected_message_id:
            continue
        outcome = parsed.get("outcome")
        req_id = parsed.get("requestId")
        if outcome == "EXECUTED" and parsed.get("created") is True and parsed.get("attempt") == 1:
            executed_created.append(parsed)
        elif outcome == "EXECUTED" and parsed.get("created") is False and (parsed.get("attempt") or 0) >= 2:
            executed_retry.append(parsed)
        elif outcome == "SUCCESS" and (parsed.get("attempt") or 0) >= 2:
            success_retry.append(parsed)
        elif outcome == "FAILED":
            et = parsed.get("errorType")
            if et == "SimulatedPostWriteCrashError" and req_id:
                simulated_post_write_by_req.add(req_id)
            if et in ("TimeoutError", "SimulatedTimeoutFaultNotTerminatedError") and req_id:
                js_timeout_by_req.add(req_id)

    attempt1_req_id = executed_created[0].get("requestId") if len(executed_created) == 1 else None
    attempt1_msg_id = executed_created[0].get("messageId") if len(executed_created) == 1 else None

    timeout_matched_req1 = [
        ln for ln in runtime_timeout_lines
        if attempt1_req_id and attempt1_req_id in ln
    ]
    hard_crash_matched_req1 = [
        ln for ln in runtime_hard_crash_lines
        if attempt1_req_id and attempt1_req_id in ln
    ]
    generic_exit_only_matched_req1 = [
        ln for ln in runtime_generic_exit_only_lines
        if attempt1_req_id and attempt1_req_id in ln
    ]
    retry_exec_correlated = [
        r for r in executed_retry
        if attempt1_msg_id and r.get("messageId") == attempt1_msg_id
        and attempt1_req_id and r.get("requestId") and r.get("requestId") != attempt1_req_id
    ]
    retry_success_correlated = [
        r for r in success_retry
        if attempt1_msg_id and r.get("messageId") == attempt1_msg_id
        and attempt1_req_id and r.get("requestId") and r.get("requestId") != attempt1_req_id
    ]

    return {
        "executedCreated": executed_created,
        "attempt1RequestId": attempt1_req_id,
        "attempt1MessageId": attempt1_msg_id,
        "retryExecCorrelated": retry_exec_correlated,
        "retrySuccessCorrelated": retry_success_correlated,
        "runtimeTimeoutMatchedCount": len(timeout_matched_req1),
        "runtimeTimeoutUnmatchedCount": len(runtime_timeout_lines) - len(timeout_matched_req1),
        "runtimeHardCrashMatchedCount": len(hard_crash_matched_req1),
        "runtimeHardCrashUnmatchedCount": len(runtime_hard_crash_lines) - len(hard_crash_matched_req1),
        "runtimeGenericExitErrorOnlyMatchedCount": len(generic_exit_only_matched_req1),
        "simulatedPostWriteCrashOnAttempt1": bool(attempt1_req_id and attempt1_req_id in simulated_post_write_by_req),
        "jsTimeoutErrorOnAttempt1": bool(attempt1_req_id and attempt1_req_id in js_timeout_by_req),
    }


def _check_idempotency_completed(item, order_id):
    if not item:
        return {"present": False, "status": None, "orderId": None, "processingCount": None, "hasExpiration": False, "valid": False}
    status = (item.get("status") or {}).get("S")
    data_map = (item.get("data") or {}).get("M") or {}
    d_oid = (data_map.get("orderId") or {}).get("S")
    d_pcount_raw = (data_map.get("processingCount") or {}).get("N")
    d_pcount = int(d_pcount_raw) if d_pcount_raw is not None else None
    has_exp = "expiration" in item and ("N" in item["expiration"])
    valid = (status == "COMPLETED" and d_oid == order_id and d_pcount == 1 and has_exp)
    return {
        "present": True, "status": status, "orderId": d_oid,
        "processingCount": d_pcount, "hasExpiration": has_exp, "valid": valid,
    }


def _assess_http_503_cause(responses, lambda_throttles):
    c_503 = sum(1 for r in responses if r.get("status") == 503)
    c_503_throttle_hdr = sum(
        1
        for r in responses
        if r.get("status") == 503
        and any(tok in str(r.get("errorTypeHeader") or "").lower() for tok in ("toomanyrequests", "throttl"))
    )
    if c_503 == 0:
        status = "NONE"
        reason = "Không có HTTP 503 trong đợt burst."
    elif lambda_throttles is not None and lambda_throttles > 0:
        if lambda_throttles >= c_503:
            status = "CORROBORATED_LAMBDA_THROTTLING"
            reason = (
                f"Metric AWS/Lambda Throttles ({lambda_throttles}) >= số HTTP 503 ({c_503}); "
                "có bằng chứng đối chiếu Lambda concurrency throttling."
            )
        else:
            status = "PARTIALLY_CORROBORATED_LAMBDA_THROTTLING"
            reason = (
                f"Chỉ một phần HTTP 503 có bằng chứng AWS/Lambda Throttles "
                f"({lambda_throttles}/{c_503}); phần còn lại chưa đủ bằng chứng."
            )
    elif c_503_throttle_hdr == c_503:
        status = "CORROBORATED_BY_ERROR_HEADER"
        reason = "Tất cả HTTP 503 đều có errorTypeHeader chỉ báo throttling/TooManyRequests."
    elif lambda_throttles is not None and lambda_throttles == 0:
        status = "NOT_CORROBORATED_LAMBDA_THROTTLING"
        reason = (
            "Metric AWS/Lambda Throttles = 0 và không có header throttling cho toàn bộ HTTP 503; "
            "không quy kết HTTP 503 do Lambda concurrency throttling."
        )
    else:
        status = "UNCONFIRMED_MISSING_EVIDENCE"
        reason = (
            "Thiếu datapoint AWS/Lambda Throttles (None) và không đủ header xác nhận; "
            "không mặc định HTTP 503 là Lambda concurrency throttling."
        )
    return {
        "status": status,
        "http503Count": c_503,
        "lambdaThrottlesMetric": lambda_throttles,
        "http503WithThrottleErrorHeader": c_503_throttle_hdr,
        "reason": reason,
    }


def run_verify(args, ctx, sleep_fn=time.sleep, clock_fn=time.time):
    names = ctx["names"]
    manifest = infra.load_manifest(ctx["manifest_path"])
    _validate_manifest(manifest, args, names)

    if args.case == "throttle429":
        live_api_id = ctx["inv"]["http_api"]["ApiId"]
        infra.require(manifest.get("apiId") == live_api_id,
                      f"Manifest apiId ({manifest.get('apiId')}) không khớp HTTP API live ({live_api_id})")
        stage = infra.call_aws("apigatewayv2:GetStage", ctx["api"].get_stage,
                               ApiId=live_api_id, StageName="$default")
        ds = stage.get("DefaultRouteSettings", {})
        infra.require(ds.get("ThrottlingBurstLimit") == infra.STAGE_THROTTLE_BURST
                      and float(ds.get("ThrottlingRateLimit", 0)) == infra.STAGE_THROTTLE_RATE,
                      f"Stage throttling live không khớp thiết kế {infra.STAGE_THROTTLE_BURST}/{infra.STAGE_THROTTLE_RATE}")
        responses = manifest.get("responses", [])
        c_200 = sum(1 for r in responses if r.get("status") == 200)
        c_429 = sum(1 for r in responses if r.get("status") == 429)
        c_429_msg = sum(
            1 for r in responses
            if r.get("status") == 429 and (
                "too many requests" in str(r.get("message") or "").lower()
                or "toomanyrequests" in str(r.get("errorTypeHeader") or "").lower()
            )
        )
        c_429_with_req_id = sum(1 for r in responses if r.get("status") == 429 and r.get("requestIdHeader"))
        c_503 = sum(1 for r in responses if r.get("status") == 503)
        c_5xx_other = sum(1 for r in responses if r.get("status") is not None and r["status"] >= 500 and r["status"] != 503)
        c_other = len(responses) - c_200 - c_429 - c_503 - c_5xx_other

        start_ms = int(manifest.get("startedAtEpochMs") or 0)
        end_ms = int(manifest.get("finishedAtEpochMs") or int(clock_fn() * 1000))
        cw_client = ctx.get("cw")
        api_logs = _fetch_logs(ctx, names["api_log_group"], max(0, start_ms - 5000), end_ms + 30000)
        api_report_reqs = {REPORT_REQ_RE.search(e.get("message", "")).group(1)
                           for e in api_logs if REPORT_REQ_RE.search(e.get("message", ""))}
        cw_corroboration = {
            "apiGatewayCount": _cw_sum_or_none(cw_client, "AWS/ApiGateway", "Count",
                                               [{"Name": "ApiId", "Value": live_api_id}], start_ms, end_ms),
            "apiGateway4xx": _cw_sum_or_none(cw_client, "AWS/ApiGateway", "4xx",
                                             [{"Name": "ApiId", "Value": live_api_id}], start_ms, end_ms),
            "apiGateway5xx": _cw_sum_or_none(cw_client, "AWS/ApiGateway", "5xx",
                                             [{"Name": "ApiId", "Value": live_api_id}], start_ms, end_ms),
            "apiLambdaInvocations": _cw_sum_or_none(cw_client, "AWS/Lambda", "Invocations",
                                                    [{"Name": "FunctionName", "Value": names["api_fn"]}], start_ms, end_ms),
            "apiLambdaThrottles": _cw_sum_or_none(cw_client, "AWS/Lambda", "Throttles",
                                                  [{"Name": "FunctionName", "Value": names["api_fn"]}], start_ms, end_ms),
            "apiLambdaReportInvocationsInLogs": len(api_report_reqs),
        }
        cw_4xx = cw_corroboration["apiGateway4xx"]
        http_503_attribution = _assess_http_503_cause(responses, cw_corroboration["apiLambdaThrottles"])
        throttle_429_evidence = {
            "http429WithGatewayMessage": c_429_msg,
            "http429WithRequestIdHeader": c_429_with_req_id,
            "apiGateway4xxMetric": cw_4xx,
            "corroboratedByGatewayMessage": c_429_msg >= 1,
            "corroboratedByGatewayRequestId": c_429_with_req_id >= 1,
            "corroboratedByCloudWatch4xx": (cw_4xx is not None and cw_4xx >= 1),
        }
        report = {
            "case": "throttle429",
            "totalRequests": len(responses),
            "http200Ok": c_200,
            "http429ApiGateway": c_429,
            "http429WithGatewayMessage": c_429_msg,
            "http429WithRequestIdHeader": c_429_with_req_id,
            "throttle429Evidence": throttle_429_evidence,
            "http503ServiceUnavailable": c_503,
            "http503Attribution": http_503_attribution,
            "http5xxOther": c_5xx_other,
            "networkOrOther": c_other,
            "requestIdsCaptured": sum(1 for r in responses if r.get("requestIdHeader")),
            "cloudWatchAndLogCorroboration": cw_corroboration,
            "note": (
                "HTTP 429 có thông điệp/header Too Many Requests là API Gateway rate/burst throttling; "
                "HTTP 503 là Service Unavailable và KHÔNG mặc định là Lambda concurrency throttling nếu thiếu "
                "bằng chứng AWS/Lambda Throttles hoặc header/log xác nhận; None = chưa có datapoint CloudWatch."
            ),
        }
        print(json.dumps(report, ensure_ascii=False, indent=2))
        infra.require(c_429 >= 1,
                      f"Chưa quan sát HTTP 429 từ API Gateway (429={c_429}, 503={c_503}, 5xxOther={c_5xx_other}); không được coi HTTP 503 là 429 PASS")
        infra.require(c_200 >= 1, "Cần ít nhất 1 HTTP 200 hợp lệ cùng với HTTP 429 trong burst")
        infra.require(c_5xx_other == 0, f"Phát hiện lỗi 5xx khác ngoài 503: {c_5xx_other}")
        infra.require(c_429_msg >= 1,
                      "HTTP 429 không có thông điệp/header 'Too Many Requests' từ API Gateway — chưa đủ bằng chứng xác nhận throttling")
        infra.require(c_429_with_req_id >= 1 or (cw_4xx is not None and cw_4xx >= 1),
                      "HTTP 429 thiếu cả requestIdHeader từ API Gateway lẫn metric AWS/ApiGateway 4xx >= 1 — chưa đủ bằng chứng xác nhận")
        if cw_4xx is not None:
            infra.require(cw_4xx >= 1, f"Metric AWS/ApiGateway 4xx={cw_4xx} mâu thuẫn với HTTP 429 quan sát ({c_429})")
        print("W4-01 THROTTLE429 VERIFY PASS — xác minh HTTP 429 thật từ API Gateway kèm bằng chứng đối chiếu")
        return report

    c_timeout = ctx["inv"]["consumer_fn"]["Configuration"].get("Timeout")
    infra.require(c_timeout == 10, f"Consumer timeout live ({c_timeout}) != 10s")

    oid = manifest["orderId"]
    manifest_msg_id = manifest.get("messageId")
    start_ms = max(0, int(manifest["startedAtEpochMs"]) - 5000)
    deadline = clock_fn() + args.timeout_seconds
    evidence, item, idem_key, idem_item, src_counts, dlq_counts = None, None, None, None, None, None

    while True:
        end_ms = int(clock_fn() * 1000) + 15000
        events = _fetch_logs(ctx, names["consumer_log_group"], start_ms, end_ms)
        evidence = _extract_runtime_evidence(events, oid, manifest_msg_id)
        item = _fetch_order(ctx, oid)
        idem_key, idem_item = _fetch_idempotency_record(ctx, oid)
        src_counts = infra.get_queue_counts(ctx["sqs"], ctx["inv"]["queue_url"])
        dlq_counts = infra.get_queue_counts(ctx["sqs"], ctx["inv"]["dlq_url"])
        idem_check = _check_idempotency_completed(idem_item, oid)
        ready_runtime = (
            evidence["runtimeTimeoutMatchedCount"] >= 1
            if args.case == "timeout10s"
            else evidence["runtimeHardCrashMatchedCount"] >= 1
        )
        if (ready_runtime and evidence["retryExecCorrelated"] and evidence["retrySuccessCorrelated"]
                and idem_check["valid"] and not any(src_counts.values()) and not any(dlq_counts.values())):
            break
        if clock_fn() >= deadline:
            break
        sleep_fn(5)

    pcount = int((item or {}).get("processingCount", {}).get("N", "0"))
    fingerprint = (item or {}).get("payloadFingerprint", {}).get("S")
    idem_check = _check_idempotency_completed(idem_item, oid)
    real_term = (
        evidence["runtimeTimeoutMatchedCount"] >= 1
        if args.case == "timeout10s"
        else evidence["runtimeHardCrashMatchedCount"] >= 1
    )
    sim_js_err = (
        evidence["jsTimeoutErrorOnAttempt1"]
        if args.case == "timeout10s"
        else evidence["simulatedPostWriteCrashOnAttempt1"]
    )
    report = {
        "case": args.case,
        "crashMechanism": "AWS_LAMBDA_TIMEOUT_10S" if args.case == "timeout10s" else "SIGKILL",
        "oomTested": False,
        "oomNote": "Chỉ thực hiện kiểm thử SIGKILL có kiểm soát; KHÔNG tuyên bố đã kiểm thử OOM.",
        "runtimeTerminationVsJsError": {
            "realRuntimeTerminationObserved": real_term,
            "simulatedJsErrorObserved": sim_js_err,
        },
        "partialBatchResponseEffectOnRuntimeTermination": PARTIAL_BATCH_TERMINATION_NOTE,
        "orderId": oid,
        "attempt1RequestId": evidence["attempt1RequestId"],
        "attempt1MessageId": evidence["attempt1MessageId"],
        "processingCount": pcount,
        "orderStatus": (item or {}).get("status", {}).get("S"),
        "payloadFingerprintMatches": fingerprint == manifest["payloadFingerprint"],
        "idempotencyKey": idem_key,
        "idempotencyRecord": idem_check,
        "sourceQueue": src_counts,
        "dlq": dlq_counts,
        "executedCreatedAttempt1Count": len(evidence["executedCreated"]),
        "retryExecCorrelatedCount": len(evidence["retryExecCorrelated"]),
        "retrySuccessCorrelatedCount": len(evidence["retrySuccessCorrelated"]),
        "runtimeTimeoutMatchedCount": evidence["runtimeTimeoutMatchedCount"],
        "runtimeTimeoutUnmatchedCount": evidence["runtimeTimeoutUnmatchedCount"],
        "runtimeHardCrashMatchedCount": evidence["runtimeHardCrashMatchedCount"],
        "runtimeHardCrashUnmatchedCount": evidence["runtimeHardCrashUnmatchedCount"],
        "runtimeGenericExitErrorOnlyMatchedCount": evidence["runtimeGenericExitErrorOnlyMatchedCount"],
        "simulatedPostWriteCrashOnAttempt1": evidence["simulatedPostWriteCrashOnAttempt1"],
        "jsTimeoutErrorOnAttempt1": evidence["jsTimeoutErrorOnAttempt1"],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    infra.require(item is not None and pcount == 1 and report["orderStatus"] == "PROCESSED",
                  f"Trạng thái Orders không hợp lệ: status={report['orderStatus']}, processingCount={pcount}")
    infra.require(fingerprint == manifest["payloadFingerprint"], "payloadFingerprint bị thay đổi")
    infra.require(len(evidence["executedCreated"]) == 1 and evidence["attempt1RequestId"] and evidence["attempt1MessageId"],
                  "Phải có đúng 1 log EXECUTED(created=true, attempt=1) kèm đầy đủ requestId và messageId")
    infra.require(len(evidence["retryExecCorrelated"]) >= 1 and len(evidence["retrySuccessCorrelated"]) >= 1,
                  "Thiếu log retry tương quan cùng messageId ở requestId khác (EXECUTED(created=false) và SUCCESS)")
    infra.require(idem_check["valid"], f"Bản ghi Idempotency chưa đạt COMPLETED hợp lệ: {idem_check}")
    infra.require(not any(src_counts.values()) and not any(dlq_counts.values()), "Queue hoặc DLQ chưa rỗng")
    if args.case == "timeout10s":
        infra.require(
            not evidence["jsTimeoutErrorOnAttempt1"],
            "Phát hiện lỗi JS TimeoutError/SimulatedTimeoutFaultNotTerminatedError trên attempt 1 — "
            "không được coi lỗi JS mô phỏng là runtime timeout 10s thật",
        )
        infra.require(
            evidence["runtimeTimeoutMatchedCount"] >= 1,
            f"Thiếu bằng chứng AWS Lambda runtime timeout 10s tương quan đúng requestId {evidence['attempt1RequestId']}; "
            "không chấp nhận JS TimeoutError mô phỏng hoặc timeout của invocation khác",
        )
        print("W4-01 TIMEOUT10S VERIFY PASS — runtime timeout 10s thật, retry không lặp side effect")
    else:
        infra.require(not evidence["simulatedPostWriteCrashOnAttempt1"],
                      "Phát hiện SimulatedPostWriteCrashError trên attempt 1 — không được coi ngoại lệ JS là hard crash")
        infra.require(
            evidence["runtimeHardCrashMatchedCount"] >= 1,
            f"Thiếu bằng chứng AWS Lambda SIGKILL thật (signal: killed / SIGKILL) tương quan đúng "
            f"requestId {evidence['attempt1RequestId']}; không chấp nhận Runtime.ExitError chung chung "
            f"(genericOnly={evidence['runtimeGenericExitErrorOnlyMatchedCount']})",
        )
        print("W4-01 HARDCRASH VERIFY PASS — SIGKILL thật sau ghi Orders (không phải OOM), retry không lặp side effect")
    return report


def run_cleanup(args, ctx, sleep_fn=time.sleep):
    infra.require(args.apply, "Phase cleanup yêu cầu cờ --apply")
    _update_consumer_env(
        ctx,
        {"ORDER_TEST_FAULT_MODE": "off"},
        remove_keys=("ORDER_TEST_FAULT_ORDER_ID", "ORDER_TEST_TIMEOUT_DELAY_MS"),
    )
    _set_mapping_enabled(ctx, False, sleep_fn=sleep_fn)
    src = infra.assert_queue_stably_empty(ctx["sqs"], ctx["inv"]["queue_url"], ctx["names"]["queue"], sleep_fn)
    dlq = infra.assert_queue_stably_empty(ctx["sqs"], ctx["inv"]["dlq_url"], ctx["names"]["dlq"], sleep_fn)
    print(json.dumps({"faultMode": "off", "mapping": "Disabled", "sourceQueue": src, "dlq": dlq}))
    print(f"W4-01 {args.case.upper()} CLEANUP PASS — không purge queue, không xóa tài nguyên")
    return True


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--case", choices=["throttle429", "timeout10s", "hardcrash"], required=True)
    parser.add_argument("--phase", choices=["preflight", "run", "verify", "cleanup"], required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--prefix", default=infra.DEFAULT_PREFIX)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--api-zip-sha256-base64", required=True)
    parser.add_argument("--zip-sha256-base64", required=True)
    parser.add_argument("--burst-requests", type=int, default=DEFAULT_BURST_REQUESTS)
    parser.add_argument("--concurrency", type=int, default=DEFAULT_CONCURRENCY)
    parser.add_argument("--timeout-delay-ms", type=int, default=DEFAULT_TIMEOUT_DELAY_MS)
    parser.add_argument("--timeout-seconds", type=int, default=240)
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--apply", action="store_true")
    return parser


def main():
    args = build_parser().parse_args()
    try:
        ctx = build_context(args)
        if args.phase == "preflight":
            run_preflight(args, ctx)
        elif args.phase == "run":
            run_case(args, ctx)
        elif args.phase == "verify":
            run_verify(args, ctx)
        else:
            run_cleanup(args, ctx)
    except infra.ImprovedAwsAccessDeniedError:
        sys.exit(2)


if __name__ == "__main__":
    main()
