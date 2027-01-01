"""Kiểm thử tích hợp nâng cao W3-09 trên AWS Learner Lab: TC05, TC08 và TC15.

Hỗ trợ 4 phase qua --phase preflight|run|verify|cleanup cho từng --case tc05|tc08|tc15:
- preflight: chỉ đọc; kiểm tra account, region, LabRole, ownership, hash của cả API và Consumer,
  ReportBatchItemFailures, queues rỗng, HTTP API AWS_IAM và orderId mục tiêu chưa tồn tại.
- run: yêu cầu --apply; gửi đúng workload của case (TC05: 10 duplicate đồng thời qua SigV4, không
  tự retry che giấu lỗi HTTP/429; TC08: 1 đơn với ORDER_TEST_FAULT_MODE=post_write_crash kèm kiểm
  tra conflict bắt buộc sau retry; TC15: auth 403, health 200, invalid 400, E2E 202->200, 404,
  duplicate và conflict), lưu manifest cục bộ atomic (không lưu credentials/token).
- verify: chỉ đọc; không gửi lại workload; đối chiếu manifest (account, region, prefix, runId,
  gitSha, cả hai artifact hash và targets), DynamoDB, CloudWatch Logs/EMF (polling hữu hạn)
  và security checks.
- cleanup: yêu cầu --apply; tắt fault injection, xóa ORDER_TEST_FAULT_ORDER_ID, disable mapping
  và kiểm tra queues (không purge queue, không xóa tài nguyên).

Lưu ý TC08: sử dụng controlled post-write exception (SimulatedPostWriteCrashError) ngay sau khi
ghi Orders thành công nhưng trước khi hoàn tất Idempotency record; đây KHÔNG phải hard runtime crash.
"""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
import random
import re
import sys
import threading
import time
from urllib.error import HTTPError
from urllib.request import Request, urlopen

try:
    import boto3
    from botocore.auth import SigV4Auth
    from botocore.awsrequest import AWSRequest
    from botocore.config import Config
except ImportError:  # Cho phép chạy unit/regression test mock cục bộ khi không cài boto3.
    boto3 = None
    SigV4Auth = None
    AWSRequest = None
    Config = None

try:
    from scripts import improved_aws as infra
except ImportError:  # Hỗ trợ chạy trực tiếp khi upload phẳng lên CloudShell.
    import improved_aws as infra

QUEUE_COUNT_ATTRS = (
    "ApproximateNumberOfMessages",
    "ApproximateNumberOfMessagesNotVisible",
    "ApproximateNumberOfMessagesDelayed",
)
DEFAULT_PRODUCT_ID = "PROD-001"
DEFAULT_QUANTITY = 2
DEFAULT_UNIT_PRICE = 150000
CONFLICT_QUANTITY = 3
TC05_CONCURRENT_COUNT = 10
TC05_RETRYABLE_STATUSES = frozenset({429, 500, 502, 503, 504})
TC05_DEFAULT_MAX_RETRIES = 6
TC05_DEFAULT_BASE_BACKOFF_SECONDS = 0.5
TC05_DEFAULT_MAX_BACKOFF_SECONDS = 8.0
TC05_DEFAULT_MAX_ELAPSED_SECONDS = 60.0
GENERIC_FULL_BATCH_FAILURE_MESSAGE = "All records failed processing. See individual errors below."
SANITIZED_CONSUMER_ERROR = "Order processing failed."
CONFLICT_ERROR_TYPES = ("IdempotencyValidationError", "OrderPayloadConflictError")
UNSANITIZED_ERROR_MARKERS = (
    "Idempotency already",
    "Payload does not match",
    "ConditionalCheckFailed",
    "IdempotencyValidationError",
    "OrderPayloadConflictError",
)
SENSITIVE_LEAK_MARKERS = (
    "existingRecord",
    "responseData",
    "payloadFingerprint",
    "productId",
    "unitPrice",
    '"quantity"',
)


def compute_payload_fingerprint(order_id, product_id, quantity, unit_price):
    raw = json.dumps([order_id, product_id, quantity, unit_price], separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def parse_log_entry(raw):
    for candidate in (raw.strip(), raw.split("\t", 3)[-1].strip()):
        if not candidate:
            continue
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if "outcome" in obj or "_aws" in obj:
            return obj
        inner = obj.get("message")
        if isinstance(inner, dict) and ("outcome" in inner or "_aws" in inner):
            return inner
        if isinstance(inner, str):
            try:
                parsed = json.loads(inner)
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict) and ("outcome" in parsed or "_aws" in parsed):
                return parsed
    return None


def default_manifest_path(case, run_id):
    return f".w3-09-{case}-{run_id}.json"


def target_order_ids(case, run_id):
    if case == "tc05":
        return {"dup": f"{run_id}-DUP10"}
    if case == "tc08":
        return {"fault": f"{run_id}-FAULT"}
    return {
        "valid": f"{run_id}-E2E",
        "invalid": f"{run_id}-INVALID",
        "missing": f"{run_id}-MISSING",
    }


def make_order_payload(order_id, quantity=DEFAULT_QUANTITY):
    return {
        "orderId": order_id,
        "productId": DEFAULT_PRODUCT_ID,
        "quantity": quantity,
        "unitPrice": DEFAULT_UNIT_PRICE,
    }


def validate_args(args):
    infra.require(re.fullmatch(r"\d{12}", args.account), "Account ID không hợp lệ")
    infra.require(re.fullmatch(r"[a-z0-9-]+", args.prefix) and len(args.prefix) <= 40, "Prefix không hợp lệ")
    infra.require(re.fullmatch(r"W309-\d{14}", args.run_id), "Run ID phải theo định dạng W309-yyyyMMddHHmmss")
    infra.require(re.fullmatch(r"[0-9a-f]{40}", args.git_sha), "Git SHA không hợp lệ (cần đúng 40 ký tự hex)")
    infra.require(
        bool(args.zip_sha256_base64 and infra.BASE64_SHA256_RE.fullmatch(args.zip_sha256_base64)),
        "Consumer ZIP SHA256 Base64 không hợp lệ (--zip-sha256-base64)",
    )
    infra.require(
        bool(args.api_zip_sha256_base64 and infra.BASE64_SHA256_RE.fullmatch(args.api_zip_sha256_base64)),
        "API ZIP SHA256 Base64 bắt buộc và phải hợp lệ (--api-zip-sha256-base64)",
    )
    infra.require(30 <= args.timeout_seconds <= 600, "--timeout-seconds phải trong khoảng 30..600")
    tc05_mode = getattr(args, "tc05_mode", "strict")
    infra.require(tc05_mode in ("strict", "client-retry"), f"--tc05-mode không hợp lệ: {tc05_mode}")
    max_retries = getattr(args, "tc05_max_retries", TC05_DEFAULT_MAX_RETRIES)
    base_backoff = getattr(args, "tc05_base_backoff_seconds", TC05_DEFAULT_BASE_BACKOFF_SECONDS)
    max_backoff = getattr(args, "tc05_max_backoff_seconds", TC05_DEFAULT_MAX_BACKOFF_SECONDS)
    max_elapsed = getattr(args, "tc05_max_elapsed_seconds", TC05_DEFAULT_MAX_ELAPSED_SECONDS)
    infra.require(1 <= max_retries <= 10, "--tc05-max-retries phải trong khoảng 1..10")
    infra.require(0.05 <= base_backoff <= 5.0, "--tc05-base-backoff-seconds phải trong khoảng 0.05..5.0")
    infra.require(base_backoff <= max_backoff <= 30.0, "--tc05-max-backoff-seconds phải >= base và <= 30.0")
    infra.require(5.0 <= max_elapsed <= 180.0, "--tc05-max-elapsed-seconds phải trong khoảng 5.0..180.0")
    if args.phase in ("preflight", "verify"):
        infra.require(not args.apply, f"Phase {args.phase} chỉ đọc, không dùng cờ --apply")


def make_http_requester(session, region):
    creds = session.get_credentials().get_frozen_credentials()

    def request(method, base_url, path, payload=None, signed=True):
        url = base_url.rstrip("/") + path
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if signed:
            aws_req = AWSRequest(method=method, url=url, data=body, headers=headers)
            SigV4Auth(creds, "execute-api", region).add_auth(aws_req)
            headers = dict(aws_req.headers)
        req = Request(url, data=body, headers=headers, method=method)
        try:
            with urlopen(req, timeout=20) as resp:
                status, raw = resp.status, resp.read().decode("utf-8", errors="replace")
                err_type = resp.headers.get("x-amzn-errortype") if resp.headers else None
                req_id_hdr = (
                    (resp.headers.get("apigw-requestid") or resp.headers.get("x-amzn-requestid"))
                    if resp.headers else None
                )
        except HTTPError as err:
            status, raw = err.code, err.read().decode("utf-8", errors="replace")
            err_type = err.headers.get("x-amzn-errortype") if err.headers else None
            req_id_hdr = (
                (err.headers.get("apigw-requestid") or err.headers.get("x-amzn-requestid"))
                if err.headers else None
            )
        try:
            parsed = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            parsed = {"rawLength": len(raw)}
        entry = {"status": status, "body": parsed, "signed": bool(signed)}
        if err_type:
            entry["errorTypeHeader"] = err_type
        if req_id_hdr:
            entry["requestIdHeader"] = req_id_hdr
        return entry

    return request


def build_context(args, session=None, http_requester=None):
    validate_args(args)
    sess, config = infra.make_session(args.region, session)
    sts = infra.make_client(sess, config, "sts")
    actual = infra.call_aws("sts:GetCallerIdentity", sts.get_caller_identity)["Account"]
    infra.require(actual == args.account, f"Sai AWS Account: {actual} != {args.account}")

    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Run ID:", args.run_id)
    print("Git SHA:", args.git_sha)
    print("Case:", args.case.upper())
    print("Phase:", args.phase.upper())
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
        "http": http_requester or (make_http_requester(sess, args.region) if args.phase == "run" else None),
        "manifest_path": args.manifest or default_manifest_path(args.case, args.run_id),
    }

    inv = infra.fetch_inventory(ctx, args.account, args.region)
    infra.require(inv["consumer_fn"] is not None and inv["api_fn"] is not None, "Thiếu Lambda API/Consumer")
    infra.require(inv["queue_url"] is not None and inv["dlq_url"] is not None, "Thiếu SQS queue/DLQ")
    infra.require(inv["orders_table"] is not None and inv["idempotency_table"] is not None, "Thiếu bảng Orders/Idempotency")
    infra.require(inv["http_api"] is not None, f"Thiếu HTTP API {names['http_api']}")
    infra.validate_existing_ownership(ctx, inv, args.account, args.region, allow_untagged_logs=True)

    lab_role_arn = f"arn:aws:iam::{args.account}:role/LabRole"
    api_cfg = inv["api_fn"]["Configuration"]
    infra.require(api_cfg["Role"] == lab_role_arn, "API Lambda không dùng LabRole")
    infra.require(api_cfg["State"] == "Active" and api_cfg.get("LastUpdateStatus") == "Successful",
                  "API Lambda chưa sẵn sàng")
    infra.require(api_cfg.get("CodeSha256") == args.api_zip_sha256_base64,
                  "CodeSha256 của API Lambda không khớp artifact")

    consumer_cfg = inv["consumer_fn"]["Configuration"]
    infra.require(consumer_cfg["Role"] == lab_role_arn, "Consumer không dùng LabRole")
    infra.require(consumer_cfg["State"] == "Active" and consumer_cfg.get("LastUpdateStatus") == "Successful",
                  "Consumer chưa sẵn sàng")
    infra.require(consumer_cfg["CodeSha256"] == args.zip_sha256_base64,
                  "CodeSha256 của Consumer không khớp artifact")

    env = consumer_cfg.get("Environment", {}).get("Variables", {})
    infra.require(env.get("ORDERS_TABLE_NAME") == names["orders_table"]
                  and env.get("IDEMPOTENCY_TABLE_NAME") == names["idempotency_table"],
                  "Consumer cấu hình sai bảng DynamoDB")

    mappings = infra.list_pages(
        "lambda:ListEventSourceMappings",
        ctx["lam"],
        "list_event_source_mappings",
        "EventSourceMappings",
        FunctionName=names["consumer_fn"],
    )
    infra.require(len(mappings) == 1, "Consumer phải có đúng 1 Event Source Mapping")
    mapping = mappings[0]
    infra.require("ReportBatchItemFailures" in (mapping.get("FunctionResponseTypes") or []),
                  "ESM chưa bật ReportBatchItemFailures")
    infra.require(mapping.get("BatchSize") == infra.BATCH_SIZE
                  and mapping.get("MaximumBatchingWindowInSeconds") == infra.BATCH_WINDOW_SECONDS
                  and mapping.get("ScalingConfig", {}).get("MaximumConcurrency") == infra.ESM_MAX_CONCURRENCY,
                  "ESM sai thông số batch/concurrency")

    ctx["inv"] = inv
    ctx["consumer_cfg"] = consumer_cfg
    ctx["consumer_env"] = dict(env)
    ctx["mapping"] = mapping
    ctx["api_endpoint"] = inv["http_api"]["ApiEndpoint"]
    return ctx


def get_queue_counts(sqs, queue_url):
    attrs = infra.call_aws(
        "sqs:GetQueueAttributes",
        sqs.get_queue_attributes,
        QueueUrl=queue_url,
        AttributeNames=list(QUEUE_COUNT_ATTRS),
    )["Attributes"]
    return {key: int(attrs.get(key, "0")) for key in QUEUE_COUNT_ATTRS}


def queues_are_empty(ctx):
    src = get_queue_counts(ctx["sqs"], ctx["inv"]["queue_url"])
    dlq = get_queue_counts(ctx["sqs"], ctx["inv"]["dlq_url"])
    return (not any(src.values()) and not any(dlq.values())), src, dlq


def read_order_item(ddb, table_name, order_id):
    resp = infra.call_aws(
        "dynamodb:GetItem",
        ddb.get_item,
        TableName=table_name,
        Key={"orderId": {"S": order_id}},
        ConsistentRead=True,
    )
    return resp.get("Item")


def _ddb_int(item, field):
    return int(item[field]["N"]) if item and field in item else None


def _ddb_str(item, field):
    return item[field]["S"] if item and field in item else None


def set_consumer_fault(ctx, mode, order_id=None, sleep_fn=time.sleep):
    lam = ctx["lam"]
    fn_name = ctx["names"]["consumer_fn"]
    env = dict(ctx["consumer_env"])
    env["ORDER_TEST_FAULT_MODE"] = mode
    if mode == "off":
        env.pop("ORDER_TEST_FAULT_ORDER_ID", None)
    else:
        infra.require(order_id is not None and re.fullmatch(r"W3\d{2}-\d{14}-FAULT", order_id),
                      f"Fault orderId không hợp lệ: {order_id}")
        env["ORDER_TEST_FAULT_ORDER_ID"] = order_id
    infra.call_aws(
        "lambda:UpdateFunctionConfiguration",
        lam.update_function_configuration,
        FunctionName=fn_name,
        Environment={"Variables": env},
    )
    infra.call_aws(
        "lambda:WaitFunctionUpdated",
        lambda: lam.get_waiter("function_updated_v2").wait(FunctionName=fn_name),
    )
    ctx["consumer_env"] = env


def set_mapping_enabled(ctx, enabled, sleep_fn=time.sleep):
    lam = ctx["lam"]
    uid = ctx["mapping"]["UUID"]
    target_state = "Enabled" if enabled else "Disabled"
    current = infra.call_aws("lambda:GetEventSourceMapping", lam.get_event_source_mapping, UUID=uid)["State"]
    if current != target_state:
        infra.call_aws("lambda:UpdateEventSourceMapping", lam.update_event_source_mapping, UUID=uid, Enabled=enabled)
        infra.wait_until(
            lambda: infra.call_aws("lambda:GetEventSourceMapping", lam.get_event_source_mapping, UUID=uid),
            lambda m: m["State"] == target_state,
            f"mapping {target_state}",
            sleep_fn=sleep_fn,
        )


def _find_markers(texts, markers):
    joined = "\n".join(t for t in texts if t)
    return [marker for marker in markers if marker in joined]


def _inspect_record_errors(record_errors):
    """Kiểm tra danh sách recordErrors nếu runtime/payload có serialize.

    Trả về tuple (present, verified, messages, serialized_as_empty_objects):
    - None -> (False, False, [], False)
    - [] -> (True, False, [], False)
    - [{}] (JS Error.message không enumerable) -> (False, False, [], True); KHÔNG đánh dấu verified.
    - Có phần tử -> verified=True chỉ khi TẤT CẢ message/errorMessage == SANITIZED_CONSUMER_ERROR.
    """
    if record_errors is None:
        return False, False, [], False
    if not isinstance(record_errors, list) or not record_errors:
        return True, False, [], False
    if all(isinstance(item, dict) and not item for item in record_errors):
        return False, False, [], True
    messages = []
    for item in record_errors:
        if isinstance(item, dict):
            msg = item.get("errorMessage") if "errorMessage" in item else item.get("message")
        elif isinstance(item, str):
            msg = item
        else:
            msg = None
        messages.append(msg)
    verified = bool(messages) and all(msg == SANITIZED_CONSUMER_ERROR for msg in messages)
    return True, verified, messages, False


def inspect_conflict_lambda_payload(payload):
    """Phân tích phản hồi lỗi Lambda của direct conflict invoke.

    Phân biệt hai trường hợp thực tế của @aws-lambda-powertools/batch 2.37.0 + Lambda Node.js 22.x:
    1) Payload có nested recordErrors: bắt buộc tất cả thông báo lỗi con == "Order processing failed.".
    2) Lambda Node.js runtime chỉ serialize envelope generic FullBatchFailureError
       ("All records failed processing. See individual errors below." + trace, không kèm recordErrors):
       chỉ xác nhận envelope hợp lệ, KHÔNG đánh dấu nestedRecordErrorsVerified=True.
    """
    result = {
        "validEnvelope": False,
        "errorType": None,
        "errorMessage": None,
        "envelopeMode": "invalid",
        "nestedRecordErrorsPresent": False,
        "nestedRecordErrorsVerified": False,
        "recordErrorMessages": [],
        "serializedAsEmptyObjects": False,
        "tracePresent": False,
        "traceLineCount": 0,
        "unsanitizedPayloadMarkers": [],
    }
    if not isinstance(payload, dict):
        return result

    err_type = payload.get("errorType")
    err_msg = payload.get("errorMessage")
    trace = payload.get("trace")
    trace_lines = trace if isinstance(trace, list) and trace and all(isinstance(x, str) for x in trace) else []
    result["errorType"] = err_type
    result["errorMessage"] = err_msg
    result["tracePresent"] = bool(trace_lines)
    result["traceLineCount"] = len(trace_lines)
    result["unsanitizedPayloadMarkers"] = _find_markers(
        [json.dumps(payload, ensure_ascii=False)],
        UNSANITIZED_ERROR_MARKERS,
    )

    if err_type != "FullBatchFailureError":
        result["envelopeMode"] = "unexpected_error_type"
        return result

    record_errors = payload.get("recordErrors")
    if "recordErrors" in payload and record_errors is not None:
        present, verified, messages, empty_objs = _inspect_record_errors(record_errors)
        result["nestedRecordErrorsPresent"] = present
        result["nestedRecordErrorsVerified"] = verified
        result["recordErrorMessages"] = messages
        result["serializedAsEmptyObjects"] = empty_objs
        generic_msg_ok = isinstance(err_msg, str) and (
            err_msg == GENERIC_FULL_BATCH_FAILURE_MESSAGE
            or err_msg.startswith(GENERIC_FULL_BATCH_FAILURE_MESSAGE)
        )
        if present and verified and generic_msg_ok and not result["unsanitizedPayloadMarkers"]:
            result["envelopeMode"] = "nested_record_errors"
            result["validEnvelope"] = True
        elif empty_objs and err_msg == GENERIC_FULL_BATCH_FAILURE_MESSAGE and not result["unsanitizedPayloadMarkers"]:
            result["envelopeMode"] = "generic_full_batch_failure"
            result["validEnvelope"] = True
        else:
            result["envelopeMode"] = "nested_record_errors_invalid"
        return result

    if err_msg == GENERIC_FULL_BATCH_FAILURE_MESSAGE:
        result["envelopeMode"] = "generic_full_batch_failure"
        result["validEnvelope"] = not result["unsanitizedPayloadMarkers"]
        return result

    if isinstance(err_msg, str) and err_msg.startswith(GENERIC_FULL_BATCH_FAILURE_MESSAGE):
        tail_msg = err_msg[len(GENERIC_FULL_BATCH_FAILURE_MESSAGE):].strip()
        if tail_msg == SANITIZED_CONSUMER_ERROR and not result["unsanitizedPayloadMarkers"]:
            result["envelopeMode"] = "generic_with_sanitized_message"
            result["nestedRecordErrorsPresent"] = True
            result["nestedRecordErrorsVerified"] = True
            result["recordErrorMessages"] = [SANITIZED_CONSUMER_ERROR]
            result["validEnvelope"] = True
            return result

    result["envelopeMode"] = "unexpected_error_message"
    return result


def _parse_runtime_invoke_error_line(line, expected_request_id=None, from_tail=False):
    """Trích xuất JSON đối tượng Invoke Error từ dòng log runtime Lambda cho đúng requestId."""
    stripped = line.strip()
    if not stripped:
        return None
    parts = stripped.split("\t")
    if len(parts) >= 4 and any(seg.strip() == "Invoke Error" for seg in parts[1:4]):
        line_req_id = parts[1].strip() if len(parts) >= 2 else ""
        if expected_request_id and line_req_id and line_req_id != expected_request_id:
            return None
        if expected_request_id and not from_tail and line_req_id != expected_request_id:
            return None
        brace = stripped.find("{")
        if brace == -1:
            return None
        try:
            obj = json.loads(stripped[brace:])
        except json.JSONDecodeError:
            return None
        if isinstance(obj, dict) and "errorType" in obj:
            return obj, stripped[brace:]
        return None

    # Trường hợp log JSON format của runtime (không phải structured Consumer log hoặc EMF).
    if stripped.startswith("{"):
        try:
            obj = json.loads(stripped)
        except json.JSONDecodeError:
            return None
        if not isinstance(obj, dict) or "outcome" in obj or "_aws" in obj:
            return None
        if "errorType" in obj and "errorMessage" in obj:
            line_req_id = obj.get("requestId")
            if expected_request_id and line_req_id and line_req_id != expected_request_id:
                return None
            if expected_request_id and not from_tail and expected_request_id not in stripped:
                return None
            return obj, stripped
    return None


def _inspect_invocation_raw_logs(raw_lines, expected_request_id=None, from_tail=False):
    """Kiểm tra runtime Invoke Error, stack/trace và recordErrors (nếu có) từ raw logs của invocation."""
    evidence = {
        "runtimeErrorObserved": False,
        "runtimeErrorType": None,
        "runtimeErrorMessage": None,
        "runtimeTracePresent": False,
        "runtimeNestedRecordErrorsPresent": False,
        "runtimeNestedRecordErrorsVerified": False,
        "runtimeRecordErrorMessages": [],
        "runtimeRecordErrorsEmptyObjects": False,
        "unsanitizedRuntimeMarkers": [],
    }
    for line in raw_lines:
        parsed = _parse_runtime_invoke_error_line(line, expected_request_id=expected_request_id, from_tail=from_tail)
        if not parsed:
            continue
        obj, raw_json = parsed
        err_type = obj.get("errorType")
        err_msg = obj.get("errorMessage")
        evidence["runtimeErrorType"] = err_type
        evidence["runtimeErrorMessage"] = err_msg
        stack = obj.get("stack") or obj.get("trace")
        if isinstance(stack, list) and stack and all(isinstance(x, str) for x in stack):
            evidence["runtimeTracePresent"] = True
        markers = _find_markers([raw_json], UNSANITIZED_ERROR_MARKERS)
        if markers:
            evidence["unsanitizedRuntimeMarkers"] = sorted(set(evidence["unsanitizedRuntimeMarkers"]) | set(markers))
        present, verified, messages, empty_objs = _inspect_record_errors(obj.get("recordErrors"))
        if present:
            evidence["runtimeNestedRecordErrorsPresent"] = True
            evidence["runtimeNestedRecordErrorsVerified"] = verified
            evidence["runtimeRecordErrorMessages"] = messages
        elif empty_objs:
            evidence["runtimeRecordErrorsEmptyObjects"] = True
        if err_type == "FullBatchFailureError" and err_msg == GENERIC_FULL_BATCH_FAILURE_MESSAGE:
            evidence["runtimeErrorObserved"] = True
    return evidence


def _extract_conflict_log_rows(rows, order_id, run_id, message_id, expected_request_id=None):
    matched = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        if row.get("outcome") != "FAILED":
            continue
        if row.get("orderId") != order_id or row.get("runId") != run_id or row.get("messageId") != message_id:
            continue
        if row.get("errorType") not in CONFLICT_ERROR_TYPES:
            continue
        req_id = row.get("requestId")
        if not isinstance(req_id, str) or not req_id.strip():
            continue
        if expected_request_id and req_id != expected_request_id:
            continue
        matched.append(row)
    return matched


def _find_sensitive_leaks(texts):
    return _find_markers(texts, SENSITIVE_LEAK_MARKERS)


def fetch_run_logs(ctx, start_ms, order_id=None):
    rows = []
    emf_rows = []
    raw_messages = []
    for entry in infra.list_pages(
        "logs:FilterLogEvents",
        ctx["logs"],
        "filter_log_events",
        "events",
        logGroupName=ctx["names"]["consumer_log_group"],
        startTime=start_ms,
    ):
        raw_msg = entry.get("message", "")
        parsed = parse_log_entry(raw_msg)
        if not parsed:
            continue
        meta = {}
        if entry.get("timestamp") is not None:
            meta["_eventTimestamp"] = entry["timestamp"]
        if entry.get("logStreamName"):
            meta["_logStreamName"] = entry["logStreamName"]
        if "_aws" in parsed:
            emf_rows.append({**parsed, **meta})
            continue
        if order_id is None or parsed.get("orderId") == order_id:
            raw_messages.append(raw_msg)
            rows.append({**parsed, **meta})
    return rows, emf_rows, raw_messages


def fetch_invocation_logs_by_request_id(ctx, start_ms, order_id, request_id):
    """Truy vấn CloudWatch Logs theo requestId để thu thập cả structured logs lẫn raw runtime Invoke Error."""
    kwargs = {
        "logGroupName": ctx["names"]["consumer_log_group"],
        "startTime": start_ms,
    }
    if request_id:
        kwargs["filterPattern"] = f'"{request_id}"'
    rows = []
    raw_lines = []
    for entry in infra.list_pages(
        "logs:FilterLogEvents",
        ctx["logs"],
        "filter_log_events",
        "events",
        **kwargs,
    ):
        raw_msg = entry.get("message", "")
        if request_id and request_id not in raw_msg:
            continue
        raw_lines.append(raw_msg)
        parsed = parse_log_entry(raw_msg)
        if parsed and "_aws" not in parsed:
            if order_id is None or parsed.get("orderId") == order_id:
                meta = {}
                if entry.get("timestamp") is not None:
                    meta["_eventTimestamp"] = entry["timestamp"]
                if entry.get("logStreamName"):
                    meta["_logStreamName"] = entry["logStreamName"]
                rows.append({**parsed, **meta})
    return rows, raw_lines


def _merge_runtime_evidence(primary, secondary):
    merged = dict(primary)
    merged["runtimeErrorObserved"] = bool(primary["runtimeErrorObserved"] or secondary["runtimeErrorObserved"])
    merged["runtimeErrorType"] = primary["runtimeErrorType"] or secondary["runtimeErrorType"]
    merged["runtimeErrorMessage"] = primary["runtimeErrorMessage"] or secondary["runtimeErrorMessage"]
    merged["runtimeTracePresent"] = bool(primary["runtimeTracePresent"] or secondary["runtimeTracePresent"])
    merged["unsanitizedRuntimeMarkers"] = sorted(
        set(primary["unsanitizedRuntimeMarkers"]) | set(secondary["unsanitizedRuntimeMarkers"])
    )
    if primary["runtimeNestedRecordErrorsPresent"]:
        pass
    elif secondary["runtimeNestedRecordErrorsPresent"]:
        merged["runtimeNestedRecordErrorsPresent"] = True
        merged["runtimeNestedRecordErrorsVerified"] = secondary["runtimeNestedRecordErrorsVerified"]
        merged["runtimeRecordErrorMessages"] = secondary["runtimeRecordErrorMessages"]
    merged["runtimeRecordErrorsEmptyObjects"] = bool(
        primary["runtimeRecordErrorsEmptyObjects"] or secondary["runtimeRecordErrorsEmptyObjects"]
    )
    return merged


def invoke_direct_conflict(ctx, order_id, run_id, timeout_seconds=30,
                           sleep_fn=time.sleep, monotonic_fn=time.monotonic, time_fn=time.time):
    conflict = {
        **make_order_payload(order_id, quantity=CONFLICT_QUANTITY),
        "schemaVersion": 1,
        "submittedAt": datetime.now(timezone.utc).isoformat(),
    }
    message_id = f"{run_id}-DIRECT-CONFLICT"
    event = {
        "Records": [{
            "messageId": message_id,
            "body": json.dumps(conflict),
            "attributes": {"ApproximateReceiveCount": "2"},
        }]
    }
    invoke_start_ms = int(time_fn() * 1000) - 2000
    res = infra.call_aws(
        "lambda:Invoke",
        ctx["lam"].invoke,
        FunctionName=ctx["names"]["consumer_fn"],
        InvocationType="RequestResponse",
        LogType="Tail",
        Payload=json.dumps(event).encode("utf-8"),
    )
    payload_raw = res["Payload"].read().decode("utf-8", errors="replace")
    try:
        payload = json.loads(payload_raw) if payload_raw else {}
    except json.JSONDecodeError:
        payload = {"raw": payload_raw}
    payload_info = inspect_conflict_lambda_payload(payload)

    invoke_request_id = (res.get("ResponseMetadata") or {}).get("RequestId")
    tail = base64.b64decode(res.get("LogResult", "")).decode("utf-8", errors="replace")
    tail_lines = tail.splitlines()
    tail_rows = [row for row in (parse_log_entry(line) for line in tail_lines) if row]
    matched_rows = _extract_conflict_log_rows(tail_rows, order_id, run_id, message_id, invoke_request_id)
    effective_request_id = invoke_request_id or (matched_rows[0].get("requestId") if matched_rows else None)
    runtime_info = _inspect_invocation_raw_logs(tail_lines, expected_request_id=effective_request_id, from_tail=True)

    tail_had_structured = bool(matched_rows)
    cw_used = False
    extra_raw_logs = []

    def _has_complete_evidence(rows_found, rt_info):
        if not rows_found:
            return False
        if payload_info["nestedRecordErrorsPresent"]:
            return True
        if rt_info["runtimeNestedRecordErrorsPresent"]:
            return True
        if rt_info["runtimeErrorObserved"] and (payload_info["tracePresent"] or rt_info["runtimeTracePresent"]):
            return True
        return False

    # Polling CloudWatch Logs hữu hạn theo requestId kể cả khi Tail đã có structured log
    # nhưng chưa đủ bằng chứng runtime Invoke Error / nested recordErrors / trace.
    if not _has_complete_evidence(matched_rows, runtime_info):
        deadline = monotonic_fn() + min(timeout_seconds, 60)
        while monotonic_fn() < deadline:
            cw_rows, cw_raw = fetch_invocation_logs_by_request_id(
                ctx, invoke_start_ms, order_id, effective_request_id
            )
            cw_matched = _extract_conflict_log_rows(cw_rows, order_id, run_id, message_id, effective_request_id)
            cw_runtime = _inspect_invocation_raw_logs(
                cw_raw, expected_request_id=effective_request_id, from_tail=False
            )
            if cw_matched or cw_runtime["runtimeErrorObserved"] or cw_runtime["runtimeNestedRecordErrorsPresent"]:
                cw_used = True
                extra_raw_logs = cw_raw
                if not matched_rows and cw_matched:
                    matched_rows = cw_matched
                    if not effective_request_id:
                        effective_request_id = matched_rows[0].get("requestId")
                runtime_info = _merge_runtime_evidence(runtime_info, cw_runtime)
                if _has_complete_evidence(matched_rows, runtime_info):
                    break
            sleep_fn(3)

    if tail_had_structured and cw_used:
        log_source = "tail+cloudwatch"
    elif tail_had_structured:
        log_source = "tail"
    elif matched_rows:
        log_source = "cloudwatch"
    else:
        log_source = "none"

    # Tổng hợp trạng thái nested recordErrors một cách trung thực (không báo verified khi không xuất hiện).
    if payload_info["nestedRecordErrorsPresent"]:
        nested_present = True
        nested_verified = payload_info["nestedRecordErrorsVerified"]
        nested_source = "payload"
        record_error_messages = payload_info["recordErrorMessages"]
    elif runtime_info["runtimeNestedRecordErrorsPresent"]:
        nested_present = True
        nested_verified = runtime_info["runtimeNestedRecordErrorsVerified"]
        nested_source = "runtime_log"
        record_error_messages = runtime_info["runtimeRecordErrorMessages"]
    else:
        nested_present = False
        nested_verified = False
        nested_source = "none"
        record_error_messages = []

    trace_present = bool(payload_info["tracePresent"] or runtime_info["runtimeTracePresent"])
    unsanitized_markers = sorted(
        set(payload_info["unsanitizedPayloadMarkers"]) | set(runtime_info["unsanitizedRuntimeMarkers"])
    )
    matched_req_id = matched_rows[0].get("requestId") if matched_rows else invoke_request_id
    leaked = _find_sensitive_leaks([payload_raw, tail, *extra_raw_logs])

    if nested_present:
        verification_mode = "nested_record_errors_verified" if nested_verified else "nested_record_errors_failed"
    elif payload_info["validEnvelope"] and runtime_info["runtimeErrorObserved"] and trace_present:
        verification_mode = "generic_envelope_with_correlated_invocation_logs"
    else:
        verification_mode = "inconclusive_insufficient_evidence"

    return {
        "statusCode": res.get("StatusCode"),
        "functionError": res.get("FunctionError") or False,
        "errorType": payload_info["errorType"],
        "errorMessage": payload_info["errorMessage"],
        "envelopeMode": payload_info["envelopeMode"],
        "validEnvelope": payload_info["validEnvelope"],
        "nestedRecordErrorsPresent": nested_present,
        "nestedRecordErrorsVerified": nested_verified,
        "nestedRecordErrorsSource": nested_source,
        "recordErrorMessages": record_error_messages,
        "runtimeErrorObserved": runtime_info["runtimeErrorObserved"],
        "runtimeErrorType": runtime_info["runtimeErrorType"],
        "runtimeRecordErrorsEmptyObjects": bool(
            payload_info["serializedAsEmptyObjects"] or runtime_info["runtimeRecordErrorsEmptyObjects"]
        ),
        "tracePresent": trace_present,
        "unsanitizedErrorMarkers": unsanitized_markers,
        "verificationMode": verification_mode,
        "sanitizedBatchFailure": nested_verified,
        "orderId": order_id,
        "runId": run_id,
        "messageId": message_id,
        "requestId": matched_req_id,
        "logSource": log_source,
        "errorTypes": [r.get("errorType") for r in matched_rows],
        "leakedSensitiveFields": leaked,
    }


def verify_conflict_check(conflict, order_id, run_id, label):
    """Verifier dùng chung cho cả TC08 và TC15, phân biệt nested recordErrors và generic FullBatchFailureError."""
    infra.require(isinstance(conflict, dict), f"{label} thiếu conflictCheck bắt buộc")
    infra.require(
        conflict.get("statusCode") == 200,
        f"{label} conflictCheck sai HTTP statusCode Lambda Invoke: {conflict.get('statusCode')}",
    )
    func_err = conflict.get("functionError")
    infra.require(
        isinstance(func_err, str) and bool(func_err.strip()),
        f"{label} conflictCheck thiếu Lambda FunctionError thật: {conflict}",
    )
    infra.require(
        conflict.get("errorType") == "FullBatchFailureError"
        and conflict.get("validEnvelope") is True,
        f"{label} conflictCheck không có envelope FullBatchFailureError hợp lệ: {conflict}",
    )
    infra.require(
        conflict.get("orderId") == order_id
        and conflict.get("runId") == run_id
        and conflict.get("messageId") == f"{run_id}-DIRECT-CONFLICT"
        and isinstance(conflict.get("requestId"), str)
        and bool(conflict["requestId"].strip())
        and conflict.get("logSource") in ("tail", "cloudwatch", "tail+cloudwatch"),
        f"{label} conflictCheck thiếu tương quan runId/orderId/messageId/requestId/logSource: {conflict}",
    )
    infra.require(
        any(t in CONFLICT_ERROR_TYPES for t in conflict.get("errorTypes", [])),
        f"{label} conflictCheck thiếu lỗi nghiệp vụ IdempotencyValidationError/OrderPayloadConflictError: {conflict}",
    )
    infra.require(
        not conflict.get("leakedSensitiveFields"),
        f"{label} conflictCheck phát hiện rò rỉ dữ liệu nhạy cảm: {conflict.get('leakedSensitiveFields')}",
    )
    infra.require(
        not conflict.get("unsanitizedErrorMarkers"),
        f"{label} conflictCheck phát hiện thông báo lỗi gốc chưa sanitize trong phản hồi/trace/runtime log: "
        f"{conflict.get('unsanitizedErrorMarkers')}",
    )

    nested_present = conflict.get("nestedRecordErrorsPresent")
    nested_verified = conflict.get("nestedRecordErrorsVerified")
    if nested_present is True:
        msgs = conflict.get("recordErrorMessages") or []
        infra.require(
            nested_verified is True
            and bool(msgs)
            and all(m == SANITIZED_CONSUMER_ERROR for m in msgs),
            f"{label} conflictCheck có nested recordErrors nhưng chứa lỗi chưa sanitize hoặc không hợp lệ: {conflict}",
        )
        return

    infra.require(
        nested_present is False and nested_verified is False,
        f"{label} conflictCheck INCONCLUSIVE/FAIL — thiếu trạng thái xác minh nestedRecordErrors nhất quán: {conflict}",
    )
    infra.require(
        conflict.get("envelopeMode") == "generic_full_batch_failure"
        and conflict.get("errorMessage") == GENERIC_FULL_BATCH_FAILURE_MESSAGE,
        f"{label} conflictCheck FAIL — generic FullBatchFailureError sai thông điệp envelope chuẩn: {conflict}",
    )
    infra.require(
        conflict.get("runtimeErrorObserved") is True and conflict.get("tracePresent") is True,
        f"{label} conflictCheck INCONCLUSIVE/FAIL — runtime chỉ trả generic FullBatchFailureError không có "
        f"recordErrors nhưng thiếu bằng chứng runtime Invoke Error hoặc trace tương quan cùng requestId: {conflict}",
    )


def wait_for_order_and_empty_queues(ctx, order_id, timeout_seconds, sleep_fn, monotonic_fn):
    deadline = monotonic_fn() + timeout_seconds
    stable = 0
    last_item = None
    last_src = None
    last_dlq = None
    while monotonic_fn() < deadline:
        last_item = read_order_item(ctx["ddb"], ctx["names"]["orders_table"], order_id)
        empty, last_src, last_dlq = queues_are_empty(ctx)
        if last_item is not None and empty:
            stable += 1
            if stable >= 2:
                return last_item, last_src, last_dlq
        else:
            stable = 0
        sleep_fn(3)
    raise RuntimeError(
        f"Timeout {timeout_seconds}s chờ đơn {order_id} và queues rỗng "
        f"(itemExists={last_item is not None}, src={last_src}, dlq={last_dlq})"
    )


def run_preflight(args, ctx):
    empty, src, dlq = queues_are_empty(ctx)
    infra.require(empty, f"Source queue hoặc DLQ chưa rỗng: src={src}, dlq={dlq}")
    targets = target_order_ids(args.case, args.run_id)
    for order_id in targets.values():
        existing = read_order_item(ctx["ddb"], ctx["names"]["orders_table"], order_id)
        infra.require(existing is None, f"orderId mục tiêu đã tồn tại trong Orders: {order_id}")
    print("Targets:", json.dumps(targets))
    print("Queues:", json.dumps({"source": src, "dlq": dlq}))
    print("Consumer FaultMode:", ctx["consumer_env"].get("ORDER_TEST_FAULT_MODE", "off"))
    print("API Endpoint:", ctx["api_endpoint"])
    print(f"W3-09 {args.case.upper()} PREFLIGHT PASS — chỉ đọc, chưa gửi message")


def _is_accepted_202(resp, order_id):
    return (
        isinstance(resp, dict)
        and resp.get("status") == 202
        and isinstance(resp.get("body"), dict)
        and resp["body"].get("orderId") == order_id
        and resp["body"].get("status") == "ACCEPTED"
    )


def run_workload(args, ctx, sleep_fn=time.sleep, monotonic_fn=time.monotonic, time_fn=time.time,
                 random_fn=random.uniform):
    empty, src, dlq = queues_are_empty(ctx)
    infra.require(empty, f"Source queue hoặc DLQ chưa rỗng: src={src}, dlq={dlq}")
    targets = target_order_ids(args.case, args.run_id)
    for order_id in targets.values():
        infra.require(read_order_item(ctx["ddb"], ctx["names"]["orders_table"], order_id) is None,
                      f"orderId mục tiêu đã tồn tại: {order_id}")

    start_ms = int(time_fn() * 1000)
    tc05_mode = getattr(args, "tc05_mode", "strict")
    manifest = {
        "task": "W3-09",
        "case": args.case,
        "account": args.account,
        "region": args.region,
        "prefix": args.prefix,
        "runId": args.run_id,
        "gitSha": args.git_sha,
        "apiZipSha256Base64": args.api_zip_sha256_base64,
        "consumerZipSha256Base64": args.zip_sha256_base64,
        "startedAtMs": start_ms,
        "startedAtUtc": datetime.fromtimestamp(start_ms / 1000, timezone.utc).isoformat(),
        "targets": targets,
        "results": {},
    }
    if args.case == "tc05":
        manifest["tc05Mode"] = tc05_mode
    # Ghi manifest atomic trước khi bắt đầu mutation workload.
    infra.save_manifest(ctx["manifest_path"], manifest)

    if args.case == "tc05":
        set_consumer_fault(ctx, "off", sleep_fn=sleep_fn)
        set_mapping_enabled(ctx, True, sleep_fn=sleep_fn)
        order_id = targets["dup"]
        order_payload = make_order_payload(order_id)
        barrier = threading.Barrier(TC05_CONCURRENT_COUNT, timeout=15)

        if tc05_mode == "strict":
            def send_one(_):
                barrier.wait()
                req_start = int(time_fn() * 1000)
                # Chế độ strict: không tự retry để không che giấu lỗi HTTP hoặc 429/503 thật.
                resp = ctx["http"]("POST", ctx["api_endpoint"], "/orders", order_payload, signed=True)
                req_end = int(time_fn() * 1000)
                return {
                    **resp,
                    "signed": resp.get("signed", True),
                    "startedAtMs": req_start,
                    "finishedAtMs": req_end,
                }

            with ThreadPoolExecutor(max_workers=TC05_CONCURRENT_COUNT) as pool:
                responses = list(pool.map(send_one, range(TC05_CONCURRENT_COUNT)))
            manifest["results"]["responses"] = responses
            infra.save_manifest(ctx["manifest_path"], manifest)
            print(f"TC05 (strict) sent {TC05_CONCURRENT_COUNT} concurrent POST /orders; statuses:",
                  [r["status"] for r in responses])
        else:
            max_retries = getattr(args, "tc05_max_retries", TC05_DEFAULT_MAX_RETRIES)
            base_backoff = getattr(args, "tc05_base_backoff_seconds", TC05_DEFAULT_BASE_BACKOFF_SECONDS)
            max_backoff = getattr(args, "tc05_max_backoff_seconds", TC05_DEFAULT_MAX_BACKOFF_SECONDS)
            max_elapsed = getattr(args, "tc05_max_elapsed_seconds", TC05_DEFAULT_MAX_ELAPSED_SECONDS)
            retry_deadline = monotonic_fn() + max_elapsed

            def send_with_bounded_retry(idx):
                barrier.wait()
                attempts = []
                stop_reason = "max_retries_exhausted"
                for attempt_no in range(1, max_retries + 2):
                    req_start = int(time_fn() * 1000)
                    resp = ctx["http"]("POST", ctx["api_endpoint"], "/orders", order_payload, signed=True)
                    req_end = int(time_fn() * 1000)
                    status = resp.get("status")
                    retryable = status in TC05_RETRYABLE_STATUSES
                    entry = {
                        "attempt": attempt_no,
                        "status": status,
                        "body": resp.get("body"),
                        "signed": resp.get("signed", True),
                        "startedAtMs": req_start,
                        "finishedAtMs": req_end,
                        "retryable": retryable,
                    }
                    if resp.get("errorTypeHeader"):
                        entry["errorTypeHeader"] = resp["errorTypeHeader"]
                    attempts.append(entry)
                    if _is_accepted_202(resp, order_id):
                        stop_reason = "accepted"
                        break
                    if not retryable:
                        stop_reason = "non_retryable_status"
                        break
                    if attempt_no > max_retries:
                        stop_reason = "max_retries_exhausted"
                        break
                    cap = min(max_backoff, base_backoff * (2 ** (attempt_no - 1)))
                    delay = float(random_fn(cap * 0.5, cap))
                    if monotonic_fn() + delay > retry_deadline:
                        stop_reason = "max_elapsed_exceeded"
                        break
                    entry["backoffSeconds"] = round(delay, 4)
                    sleep_fn(delay)

                last = attempts[-1]
                return {
                    "logicalRequestId": idx + 1,
                    "initialStatus": attempts[0]["status"],
                    "finalStatus": last["status"],
                    "status": last["status"],
                    "body": last.get("body"),
                    "signed": all(a.get("signed") is True for a in attempts),
                    "attemptCount": len(attempts),
                    "retryCount": len(attempts) - 1,
                    "startedAtMs": attempts[0]["startedAtMs"],
                    "finishedAtMs": last["finishedAtMs"],
                    "stopReason": stop_reason,
                    "attempts": attempts,
                }

            with ThreadPoolExecutor(max_workers=TC05_CONCURRENT_COUNT) as pool:
                responses = list(pool.map(send_with_bounded_retry, range(TC05_CONCURRENT_COUNT)))
            initial_accepted = sum(1 for r in responses if _is_accepted_202(r["attempts"][0], order_id))
            final_accepted = sum(1 for r in responses if _is_accepted_202(r, order_id))
            total_retries = sum(r["retryCount"] for r in responses)
            stats = {
                "mode": "client-retry",
                "logicalRequests": TC05_CONCURRENT_COUNT,
                "maxRetriesPerRequest": max_retries,
                "maxElapsedSeconds": max_elapsed,
                "initialAccepted": initial_accepted,
                "initialAcceptanceRate": initial_accepted / TC05_CONCURRENT_COUNT,
                "finalAccepted": final_accepted,
                "finalAcceptanceRate": final_accepted / TC05_CONCURRENT_COUNT,
                "totalAttempts": sum(r["attemptCount"] for r in responses),
                "totalRetries": total_retries,
                "initialStatuses": [r["initialStatus"] for r in responses],
                "finalStatuses": [r["finalStatus"] for r in responses],
            }
            manifest["results"]["responses"] = responses
            manifest["results"]["tc05Stats"] = stats
            infra.save_manifest(ctx["manifest_path"], manifest)
            print("TC05 (client-retry) stats:", json.dumps(stats))

    elif args.case == "tc08":
        fault_id = targets["fault"]
        set_consumer_fault(ctx, "post_write_crash", fault_id, sleep_fn=sleep_fn)
        set_mapping_enabled(ctx, True, sleep_fn=sleep_fn)
        submit_resp = ctx["http"]("POST", ctx["api_endpoint"], "/orders", make_order_payload(fault_id), signed=True)
        manifest["results"]["submitResponse"] = submit_resp
        infra.save_manifest(ctx["manifest_path"], manifest)
        infra.require(submit_resp["status"] == 202, f"TC08 POST /orders không trả 202: {submit_resp}")
        wait_for_order_and_empty_queues(ctx, fault_id, args.timeout_seconds, sleep_fn, monotonic_fn)
        retry_deadline = monotonic_fn() + args.timeout_seconds
        retry_ready = False
        while monotonic_fn() < retry_deadline:
            rows, _, _ = fetch_run_logs(ctx, start_ms, fault_id)
            if any(
                r.get("runId") == args.run_id
                and isinstance(r.get("attempt"), int)
                and r.get("attempt") >= 2
                and r.get("outcome") == "SUCCESS"
                and r.get("created") is False
                for r in rows
            ):
                retry_ready = True
                break
            sleep_fn(3)
        infra.require(retry_ready, "TC08 chưa thấy log retry SUCCESS (attempt>=2) trước bước conflict")
        manifest["results"]["conflictCheck"] = invoke_direct_conflict(
            ctx, fault_id, args.run_id, timeout_seconds=args.timeout_seconds,
            sleep_fn=sleep_fn, monotonic_fn=monotonic_fn, time_fn=time_fn,
        )
        infra.save_manifest(ctx["manifest_path"], manifest)
        print("TC08 submitted order and executed mandatory post-retry conflict check")

    else:
        set_consumer_fault(ctx, "off", sleep_fn=sleep_fn)
        set_mapping_enabled(ctx, True, sleep_fn=sleep_fn)
        valid_id = targets["valid"]
        unauth_health = ctx["http"]("GET", ctx["api_endpoint"], "/health", None, signed=False)
        unauth_post = ctx["http"]("POST", ctx["api_endpoint"], "/orders", make_order_payload(valid_id), signed=False)
        auth_health = ctx["http"]("GET", ctx["api_endpoint"], "/health", None, signed=True)
        invalid_resp = ctx["http"](
            "POST", ctx["api_endpoint"], "/orders",
            make_order_payload(targets["invalid"], quantity=0), signed=True,
        )
        valid_resp = ctx["http"]("POST", ctx["api_endpoint"], "/orders", make_order_payload(valid_id), signed=True)
        missing_get = ctx["http"]("GET", ctx["api_endpoint"], f"/orders/{targets['missing']}", None, signed=True)
        manifest["results"] = {
            "unauthHealth": unauth_health,
            "unauthPost": unauth_post,
            "authHealth": auth_health,
            "invalidPost": invalid_resp,
            "validPost": valid_resp,
            "missingGet": missing_get,
        }
        infra.save_manifest(ctx["manifest_path"], manifest)
        wait_for_order_and_empty_queues(ctx, valid_id, args.timeout_seconds, sleep_fn, monotonic_fn)
        valid_get = ctx["http"]("GET", ctx["api_endpoint"], f"/orders/{valid_id}", None, signed=True)
        dup_post = ctx["http"]("POST", ctx["api_endpoint"], "/orders", make_order_payload(valid_id), signed=True)
        wait_for_order_and_empty_queues(ctx, valid_id, args.timeout_seconds, sleep_fn, monotonic_fn)
        conflict_check = invoke_direct_conflict(
            ctx, valid_id, args.run_id, timeout_seconds=args.timeout_seconds,
            sleep_fn=sleep_fn, monotonic_fn=monotonic_fn, time_fn=time_fn,
        )
        manifest["results"].update({
            "validGet": valid_get,
            "duplicatePost": dup_post,
            "conflictCheck": conflict_check,
        })
        infra.save_manifest(ctx["manifest_path"], manifest)
        print("TC15 integration workload completed")

    print("Saved manifest:", ctx["manifest_path"])
    print(f"W3-09 {args.case.upper()} RUN PASS — tiếp tục chạy --phase verify để đối chiếu")
    return manifest


def _validate_run_manifest(manifest, args):
    expected_targets = target_order_ids(args.case, args.run_id)
    infra.require(
        manifest.get("task") == "W3-09"
        and manifest.get("case") == args.case
        and manifest.get("account") == args.account
        and manifest.get("region") == args.region
        and manifest.get("prefix") == args.prefix
        and manifest.get("runId") == args.run_id
        and manifest.get("gitSha") == args.git_sha
        and manifest.get("apiZipSha256Base64") == args.api_zip_sha256_base64
        and manifest.get("consumerZipSha256Base64") == args.zip_sha256_base64
        and manifest.get("targets") == expected_targets,
        "Manifest kiểm thử W3-09 không khớp case/account/region/prefix/runId/gitSha/artifact hashes/targets",
    )
    if args.case == "tc05":
        expected_mode = getattr(args, "tc05_mode", "strict")
        actual_mode = manifest.get("tc05Mode", "strict")
        infra.require(
            actual_mode == expected_mode,
            f"Manifest TC05 có tc05Mode={actual_mode!r} != --tc05-mode={expected_mode!r}",
        )


def _match_tc08_chain(msg_rows):
    """Tìm chuỗi EXECUTED(1)->FAILED(1) cùng requestId và EXECUTED(>=2)->SUCCESS(>=2) cùng requestId khác."""
    exec1_list = [
        r for r in msg_rows
        if r.get("attempt") == 1 and r.get("outcome") == "EXECUTED"
        and r.get("created") is True and r.get("processingCount") == 1 and r.get("requestId")
    ]
    fail1_list = [
        r for r in msg_rows
        if r.get("attempt") == 1 and r.get("outcome") == "FAILED"
        and r.get("errorType") == "SimulatedPostWriteCrashError" and r.get("requestId")
    ]
    exec_retry_list = [
        r for r in msg_rows
        if isinstance(r.get("attempt"), int) and r.get("attempt") >= 2
        and r.get("outcome") == "EXECUTED" and r.get("created") is False
        and r.get("processingCount") == 1 and r.get("requestId")
    ]
    succ_retry_list = [
        r for r in msg_rows
        if isinstance(r.get("attempt"), int) and r.get("attempt") >= 2
        and r.get("outcome") == "SUCCESS" and r.get("created") is False
        and r.get("processingCount") == 1 and r.get("requestId")
    ]
    for e1 in exec1_list:
        for f1 in fail1_list:
            if e1["requestId"] != f1["requestId"]:
                continue
            for er in exec_retry_list:
                if er["requestId"] == e1["requestId"]:
                    continue
                for sr in succ_retry_list:
                    if sr["requestId"] != er["requestId"] or sr["attempt"] != er["attempt"]:
                        continue
                    if all("_eventTimestamp" in r for r in (e1, f1, er, sr)):
                        if not (e1["_eventTimestamp"] <= f1["_eventTimestamp"]
                                < er["_eventTimestamp"] <= sr["_eventTimestamp"]):
                            continue
                    return {
                        "attempt1RequestId": e1["requestId"],
                        "retryRequestId": er["requestId"],
                        "retryAttempt": er["attempt"],
                    }
    return None


FORBIDDEN_METRIC_DIMS = frozenset({"orderId", "messageId", "requestId", "runId", "timestamp", "errorMessage"})


def _emf_has_tc15_metrics(emf_rows, workload_rows, window_ms=30000):
    """Đối chiếu EMF OrderProcessing theo logStreamName và cửa sổ thời gian invocation của workload.

    Không sử dụng orderId/requestId làm metric dimension (chỉ dùng dimension service=order-processing).
    """
    workload_streams = {r["_logStreamName"] for r in workload_rows if r.get("_logStreamName")}
    workload_times = [r["_eventTimestamp"] for r in workload_rows if isinstance(r.get("_eventTimestamp"), (int, float))]
    min_ts = (min(workload_times) - window_ms) if workload_times else None
    max_ts = (max(workload_times) + window_ms) if workload_times else None

    seen_metrics = set()
    matched_streams = set()
    for emf in emf_rows:
        if emf.get("service") != "order-processing":
            continue
        stream = emf.get("_logStreamName")
        if workload_streams and stream not in workload_streams:
            continue
        emf_ts = emf.get("_eventTimestamp")
        if emf_ts is None:
            emf_ts = emf.get("_aws", {}).get("Timestamp")
        if min_ts is not None and max_ts is not None:
            if not isinstance(emf_ts, (int, float)) or not (min_ts <= emf_ts <= max_ts):
                continue
        for block in emf.get("_aws", {}).get("CloudWatchMetrics", []):
            if block.get("Namespace") != "OrderProcessing":
                continue
            dims = block.get("Dimensions") or []
            flat_dims = {d for group in dims if isinstance(group, list) for d in group}
            if flat_dims & FORBIDDEN_METRIC_DIMS:
                raise RuntimeError(f"TC15 phát hiện metric dimension high-cardinality bị cấm: {sorted(flat_dims & FORBIDDEN_METRIC_DIMS)}")
            if not any(group == ["service"] for group in dims if isinstance(group, list)):
                continue
            for m in block.get("Metrics", []):
                name = m.get("Name")
                if name and name in emf:
                    seen_metrics.add(name)
                    if stream:
                        matched_streams.add(stream)
    required = {"OrdersReceived", "OrdersProcessed", "DuplicateOrders"}
    return required.issubset(seen_metrics), sorted(seen_metrics), sorted(matched_streams)


def run_verify(args, ctx, sleep_fn=time.sleep, monotonic_fn=time.monotonic):
    manifest = infra.load_manifest(ctx["manifest_path"])
    _validate_run_manifest(manifest, args)
    start_ms = manifest["startedAtMs"]
    targets = manifest["targets"]
    results = manifest.get("results", {})
    table_name = ctx["names"]["orders_table"]

    if args.case == "tc05":
        order_id = targets["dup"]
        tc05_mode = manifest.get("tc05Mode", "strict")
        responses = results.get("responses", [])
        infra.require(len(responses) == TC05_CONCURRENT_COUNT, "TC05 thiếu đủ 10 HTTP responses trong manifest")
        infra.require(all(r.get("signed") is True for r in responses), "TC05 có request không xác thực SigV4")

        if tc05_mode == "strict":
            infra.require(
                all(_is_accepted_202(r, order_id) for r in responses),
                f"TC05 (strict) có HTTP response không hợp lệ (không che giấu 429/503/lỗi HTTP): {responses}",
            )
            initial_accepted = len(responses)
            final_accepted = len(responses)
            total_retries = 0
            initial_statuses = [r.get("status") for r in responses]
            final_statuses = list(initial_statuses)
        else:
            max_retries = getattr(args, "tc05_max_retries", TC05_DEFAULT_MAX_RETRIES)
            for idx, req in enumerate(responses, start=1):
                attempts = req.get("attempts")
                infra.require(isinstance(attempts, list) and len(attempts) >= 1,
                              f"TC05 (client-retry) logical request #{idx} thiếu lịch sử attempts")
                infra.require(all(a.get("signed") is True for a in attempts),
                              f"TC05 (client-retry) logical request #{idx} có attempt không ký SigV4")
                infra.require(len(attempts) - 1 <= max_retries,
                              f"TC05 (client-retry) logical request #{idx} vượt giới hạn retry ({len(attempts) - 1} > {max_retries})")
                for prior in attempts[:-1]:
                    infra.require(
                        prior.get("status") in TC05_RETRYABLE_STATUSES,
                        f"TC05 (client-retry) logical request #{idx} đã retry lỗi không được phép retry: {prior.get('status')}",
                    )
            initial_statuses = [r["attempts"][0].get("status") for r in responses]
            final_statuses = [r["attempts"][-1].get("status") for r in responses]
            initial_accepted = sum(1 for r in responses if _is_accepted_202(r["attempts"][0], order_id))
            final_accepted = sum(1 for r in responses if _is_accepted_202(r["attempts"][-1], order_id))
            total_retries = sum(len(r["attempts"]) - 1 for r in responses)
            infra.require(
                final_accepted == TC05_CONCURRENT_COUNT,
                f"TC05 (client-retry) chưa đạt 10/10 HTTP 202 cuối cùng: "
                f"initialAccepted={initial_accepted}/{TC05_CONCURRENT_COUNT}, "
                f"finalAccepted={final_accepted}/{TC05_CONCURRENT_COUNT}, "
                f"totalRetries={total_retries}, initialStatuses={initial_statuses}, finalStatuses={final_statuses}, "
                f"stopReasons={[r.get('stopReason') for r in responses]}",
            )

        item, src, dlq = wait_for_order_and_empty_queues(ctx, order_id, args.timeout_seconds, sleep_fn, monotonic_fn)
        expected_fp = compute_payload_fingerprint(order_id, DEFAULT_PRODUCT_ID, DEFAULT_QUANTITY, DEFAULT_UNIT_PRICE)
        infra.require(_ddb_int(item, "processingCount") == 1, f"TC05 processingCount != 1: {item}")
        infra.require(_ddb_str(item, "status") == "PROCESSED", f"TC05 status != PROCESSED: {item}")
        infra.require(_ddb_str(item, "productId") == DEFAULT_PRODUCT_ID, "TC05 sai productId")
        infra.require(_ddb_int(item, "quantity") == DEFAULT_QUANTITY, "TC05 sai quantity")
        infra.require(_ddb_int(item, "unitPrice") == DEFAULT_UNIT_PRICE, "TC05 sai unitPrice")
        infra.require(_ddb_int(item, "totalAmount") == DEFAULT_QUANTITY * DEFAULT_UNIT_PRICE, "TC05 sai totalAmount")
        infra.require(_ddb_str(item, "payloadFingerprint") == expected_fp, "TC05 payloadFingerprint bị thay đổi")

        deadline = monotonic_fn() + args.timeout_seconds
        while monotonic_fn() < deadline:
            rows, _, _ = fetch_run_logs(ctx, start_ms, order_id)
            run_rows = [r for r in rows if r.get("runId") == args.run_id]
            unexpected_errors = [
                r for r in run_rows
                if r.get("outcome") == "FAILED" and r.get("errorType") != "IdempotencyAlreadyInProgressError"
            ]
            infra.require(not unexpected_errors, f"TC05 phát hiện lỗi consumer ngoài dự kiến: {unexpected_errors}")
            executed_created = [r for r in run_rows if r.get("outcome") == "EXECUTED" and r.get("created") is True]
            success_msg_ids = {
                r.get("messageId")
                for r in run_rows
                if r.get("outcome") == "SUCCESS" and r.get("processingCount") == 1 and r.get("messageId")
            }
            in_progress_retries = [r for r in run_rows if r.get("errorType") == "IdempotencyAlreadyInProgressError"]
            if len(success_msg_ids) >= TC05_CONCURRENT_COUNT and len(executed_created) == 1:
                print("TC05 summary:", json.dumps({
                    "orderId": order_id,
                    "mode": tc05_mode,
                    "httpAccepted": final_accepted,
                    "initialAccepted": initial_accepted,
                    "initialAcceptanceRate": initial_accepted / TC05_CONCURRENT_COUNT,
                    "finalAccepted": final_accepted,
                    "finalAcceptanceRate": final_accepted / TC05_CONCURRENT_COUNT,
                    "totalRetries": total_retries,
                    "initialStatuses": initial_statuses,
                    "finalStatuses": final_statuses,
                    "distinctSuccessMessageIds": len(success_msg_ids),
                    "processingCount": 1,
                    "executedCreated": len(executed_created),
                    "inProgressRetriesObserved": len(in_progress_retries),
                    "queues": {"source": src, "dlq": dlq},
                }))
                if tc05_mode == "strict":
                    print("W3-09 TC05 VERIFY PASS — 10 yêu cầu trùng đồng thời chỉ tạo 1 side effect")
                else:
                    print(
                        f"W3-09 TC05 (CLIENT-RETRY) VERIFY PASS — initialAccepted={initial_accepted}/{TC05_CONCURRENT_COUNT}, "
                        f"finalAccepted={final_accepted}/{TC05_CONCURRENT_COUNT}, totalRetries={total_retries} "
                        "(không đánh đồng với 10/10 chấp nhận ngay lần đầu; chỉ tạo 1 side effect)"
                    )
                return
            infra.require(len(executed_created) <= 1, f"TC05 có nhiều hơn 1 lần EXECUTED(created=True): {len(executed_created)}")
            sleep_fn(3)
        raise RuntimeError(
            "TC05 chưa đủ bằng chứng consumer processing (cần ít nhất 10 messageId phân biệt SUCCESS "
            "và đúng 1 lần EXECUTED(created=True))"
        )

    elif args.case == "tc08":
        order_id = targets["fault"]
        # Conflict check là điều kiện BẮT BUỘC của TC08 (không cho phép PASS khi thiếu).
        verify_conflict_check(results.get("conflictCheck"), order_id, args.run_id, "TC08")

        item, src, dlq = wait_for_order_and_empty_queues(ctx, order_id, args.timeout_seconds, sleep_fn, monotonic_fn)
        expected_fp = compute_payload_fingerprint(order_id, DEFAULT_PRODUCT_ID, DEFAULT_QUANTITY, DEFAULT_UNIT_PRICE)
        infra.require(_ddb_int(item, "processingCount") == 1, f"TC08 processingCount != 1: {item}")
        infra.require(_ddb_str(item, "status") == "PROCESSED", f"TC08 status != PROCESSED: {item}")
        infra.require(_ddb_str(item, "productId") == DEFAULT_PRODUCT_ID, "TC08 sai productId")
        infra.require(_ddb_int(item, "quantity") == DEFAULT_QUANTITY, "TC08 sai quantity")
        infra.require(_ddb_int(item, "unitPrice") == DEFAULT_UNIT_PRICE, "TC08 sai unitPrice")
        infra.require(_ddb_int(item, "totalAmount") == DEFAULT_QUANTITY * DEFAULT_UNIT_PRICE, "TC08 sai totalAmount")
        infra.require(_ddb_str(item, "payloadFingerprint") == expected_fp, "TC08 payloadFingerprint bị thay đổi")

        deadline = monotonic_fn() + args.timeout_seconds
        while monotonic_fn() < deadline:
            rows, _, _ = fetch_run_logs(ctx, start_ms, order_id)
            run_rows = [r for r in rows if r.get("runId") == args.run_id]
            bad_meta = [r for r in run_rows if r.get("errorType") == "InvalidFaultMetadataError"]
            infra.require(not bad_meta, "TC08 phát hiện InvalidFaultMetadataError — không được coi là lỗi TC08 hợp lệ")

            by_msg = {}
            for row in run_rows:
                msg_id = row.get("messageId")
                if msg_id and msg_id != f"{args.run_id}-DIRECT-CONFLICT":
                    by_msg.setdefault(msg_id, []).append(row)

            matched_msg_id = None
            matched_chain = None
            for msg_id, msg_rows in by_msg.items():
                chain = _match_tc08_chain(msg_rows)
                if chain is not None:
                    matched_msg_id = msg_id
                    matched_chain = chain
                    break

            if matched_msg_id is not None:
                conflict_info = results["conflictCheck"]
                print("TC08 summary:", json.dumps({
                    "orderId": order_id,
                    "messageId": matched_msg_id,
                    **matched_chain,
                    "conflictRequestId": conflict_info["requestId"],
                    "conflictLogSource": conflict_info.get("logSource"),
                    "conflictVerificationMode": conflict_info.get("verificationMode"),
                    "conflictNestedRecordErrorsPresent": conflict_info.get("nestedRecordErrorsPresent"),
                    "conflictNestedRecordErrorsVerified": conflict_info.get("nestedRecordErrorsVerified"),
                    "conflictNestedRecordErrorsSource": conflict_info.get("nestedRecordErrorsSource"),
                    "faultNature": "controlled post-write exception (KHÔNG phải hard runtime crash)",
                    "processingCount": 1,
                    "queues": {"source": src, "dlq": dlq},
                }, ensure_ascii=False))
                print("W3-09 TC08 VERIFY PASS — lỗi mô phỏng sau write không lặp side effect khi retry và conflict bị chặn")
                return
            sleep_fn(3)
        raise RuntimeError(
            "TC08 chưa đủ log tương quan cùng messageId/orderId/runId/requestId chứng minh "
            "EXECUTED(attempt=1, created=True) -> FAILED(SimulatedPostWriteCrashError) -> "
            "EXECUTED(attempt>=2, created=False) -> SUCCESS(attempt>=2, created=False)"
        )

    else:
        valid_id = targets["valid"]

        def is_iam_denial(resp, label):
            body = resp.get("body") if isinstance(resp.get("body"), dict) else {}
            msg = str(body.get("message", ""))
            err_hdr = str(resp.get("errorTypeHeader", "")).lower()
            lower_msg = msg.lower()
            infra.require(resp.get("status") == 403, f"TC15 {label} phải trả 403, thực tế {resp.get('status')}")
            infra.require(
                "not found" not in lower_msg
                and "expired" not in lower_msg
                and "invalidclienttokenid" not in lower_msg
                and "expiredtoken" not in err_hdr,
                f"TC15 {label} trả 403 không phải do thiếu xác thực AWS_IAM: {resp}",
            )
            infra.require(
                msg == "Forbidden" or "missing authentication token" in lower_msg or "accessdenied" in err_hdr,
                f"TC15 {label} thiếu dấu hiệu từ chối AWS_IAM rõ ràng: {resp}",
            )

        is_iam_denial(results.get("unauthHealth", {}), "unauthenticated GET /health")
        is_iam_denial(results.get("unauthPost", {}), "unauthenticated POST /orders")
        auth_health = results.get("authHealth", {})
        infra.require(
            auth_health.get("status") == 200 and isinstance(auth_health.get("body"), dict) and auth_health["body"].get("status") == "OK",
            f"TC15 authenticated GET /health phải trả 200 OK: {auth_health}",
        )
        infra.require(results.get("invalidPost", {}).get("status") == 400, "TC15 invalid POST /orders phải trả 400")
        valid_post = results.get("validPost", {})
        infra.require(
            valid_post.get("status") == 202
            and isinstance(valid_post.get("body"), dict)
            and valid_post["body"].get("orderId") == valid_id
            and valid_post["body"].get("status") == "ACCEPTED",
            f"TC15 valid POST /orders phải trả 202 ACCEPTED: {valid_post}",
        )
        infra.require(results.get("missingGet", {}).get("status") == 404, "TC15 missing GET /orders phải trả 404")
        valid_get = results.get("validGet", {})
        infra.require(
            valid_get.get("status") == 200
            and isinstance(valid_get.get("body"), dict)
            and valid_get["body"].get("orderId") == valid_id
            and valid_get["body"].get("status") == "PROCESSED",
            f"TC15 valid GET /orders phải trả 200 PROCESSED: {valid_get}",
        )
        infra.require(results.get("duplicatePost", {}).get("status") == 202, "TC15 duplicate POST /orders phải trả 202")
        verify_conflict_check(results.get("conflictCheck"), valid_id, args.run_id, "TC15")

        item, src, dlq = wait_for_order_and_empty_queues(ctx, valid_id, args.timeout_seconds, sleep_fn, monotonic_fn)
        expected_fp = compute_payload_fingerprint(valid_id, DEFAULT_PRODUCT_ID, DEFAULT_QUANTITY, DEFAULT_UNIT_PRICE)
        infra.require(_ddb_int(item, "processingCount") == 1, "TC15 processingCount != 1")
        infra.require(_ddb_str(item, "payloadFingerprint") == expected_fp, "TC15 payloadFingerprint bị thay đổi")
        infra.require(read_order_item(ctx["ddb"], table_name, targets["invalid"]) is None, "TC15 invalid order không được tồn tại")
        infra.require(read_order_item(ctx["ddb"], table_name, targets["missing"]) is None, "TC15 missing order không được tồn tại")

        # Polling hữu hạn CloudWatch Logs/EMF cho structured logs, duplicate và EMF gắn đúng log stream + cửa sổ invocation.
        deadline = monotonic_fn() + args.timeout_seconds
        matched_initial = None
        matched_dup = None
        seen_metrics = []
        matched_streams = []
        while monotonic_fn() < deadline:
            rows, emf_rows, _ = fetch_run_logs(ctx, start_ms, valid_id)
            run_rows = [r for r in rows if r.get("runId") == args.run_id and r.get("orderId") == valid_id]
            initial_success = [
                r for r in run_rows
                if r.get("outcome") == "SUCCESS" and r.get("created") is True
                and r.get("processingCount") == 1 and r.get("messageId") and r.get("requestId")
            ]
            dup_success = [
                r for r in run_rows
                if r.get("outcome") == "SUCCESS" and r.get("created") is False
                and r.get("processingCount") == 1 and r.get("messageId") and r.get("requestId")
            ]
            if initial_success and dup_success:
                init_msg_ids = {r["messageId"] for r in initial_success}
                distinct_dup = [r for r in dup_success if r["messageId"] not in init_msg_ids]
                if distinct_dup:
                    cand_init = initial_success[0]
                    cand_dup = distinct_dup[0]
                    emf_ok, seen_metrics, matched_streams = _emf_has_tc15_metrics(emf_rows, [cand_init, cand_dup])
                    if emf_ok:
                        matched_initial = cand_init
                        matched_dup = cand_dup
                        break
            sleep_fn(3)
        infra.require(
            matched_initial is not None and matched_dup is not None,
            f"TC15 chưa đủ structured log SUCCESS (initial created=True và duplicate created=False khác messageId) "
            f"hoặc EMF OrderProcessing khớp log stream và cửa sổ invocation (seen={seen_metrics})",
        )

        audit_args = argparse.Namespace(
            account=args.account,
            region=args.region,
            prefix=args.prefix,
            repo_root=args.repo_root,
            artifacts=args.artifacts,
            api_zip_sha256_base64=args.api_zip_sha256_base64,
            consumer_zip_sha256_base64=args.zip_sha256_base64,
            monitoring_manifest=None,
        )
        audit_report = infra.run_security_audit(audit_args, ctx)
        conflict_info = results["conflictCheck"]
        print("TC15 correlation:", json.dumps({
            "orderId": valid_id,
            "initialMessageId": matched_initial["messageId"],
            "initialRequestId": matched_initial["requestId"],
            "duplicateMessageId": matched_dup["messageId"],
            "duplicateRequestId": matched_dup["requestId"],
            "conflictRequestId": conflict_info["requestId"],
            "conflictLogSource": conflict_info.get("logSource"),
            "conflictVerificationMode": conflict_info.get("verificationMode"),
            "conflictNestedRecordErrorsPresent": conflict_info.get("nestedRecordErrorsPresent"),
            "conflictNestedRecordErrorsVerified": conflict_info.get("nestedRecordErrorsVerified"),
            "conflictNestedRecordErrorsSource": conflict_info.get("nestedRecordErrorsSource"),
            "emfMetricsObserved": seen_metrics,
            "emfLogStreams": matched_streams,
            "queues": {"source": src, "dlq": dlq},
            "throttlingConfigStatus": audit_report["checks"].get("apiGateway", {}).get("throttlingConfigStatus"),
            "liveThrottling429Test": "NOT_RUN",
        }))
        print("W3-09 TC15 VERIFY PASS — tích hợp đầy đủ, bảo mật và cấu hình cuối phiên hợp lệ (live 429 test: NOT_RUN)")


def run_cleanup(args, ctx, sleep_fn=time.sleep):
    set_consumer_fault(ctx, "off", sleep_fn=sleep_fn)
    set_mapping_enabled(ctx, False, sleep_fn=sleep_fn)

    # Xác minh lại trạng thái thực tế của Consumer env và Event Source Mapping.
    live_cfg = infra.call_aws(
        "lambda:GetFunction",
        ctx["lam"].get_function,
        FunctionName=ctx["names"]["consumer_fn"],
    )["Configuration"]
    live_env = live_cfg.get("Environment", {}).get("Variables", {})
    infra.require(
        live_env.get("ORDER_TEST_FAULT_MODE", "off") == "off"
        and "ORDER_TEST_FAULT_ORDER_ID" not in live_env,
        f"W3-09 {args.case.upper()} CLEANUP BLOCKED — fault injection chưa tắt sạch: "
        f"mode={live_env.get('ORDER_TEST_FAULT_MODE')}, hasTarget={'ORDER_TEST_FAULT_ORDER_ID' in live_env}",
    )
    live_mapping = infra.call_aws(
        "lambda:GetEventSourceMapping",
        ctx["lam"].get_event_source_mapping,
        UUID=ctx["mapping"]["UUID"],
    )
    infra.require(
        live_mapping.get("State") == "Disabled",
        f"W3-09 {args.case.upper()} CLEANUP BLOCKED — Event Source Mapping chưa ở trạng thái Disabled: "
        f"{live_mapping.get('State')}",
    )

    # Bắt buộc source queue và DLQ rỗng ổn định (2 lần kiểm tra liên tiếp); không purge, không tự redrive, không xóa queue.
    last_src = {}
    last_dlq = {}
    stably_empty = True
    for poll in range(2):
        empty, last_src, last_dlq = queues_are_empty(ctx)
        if not empty:
            stably_empty = False
            break
        if poll == 0:
            sleep_fn(2)
    print("Final queues (không purge):", json.dumps({"empty": stably_empty, "source": last_src, "dlq": last_dlq}))
    infra.require(
        stably_empty,
        f"W3-09 {args.case.upper()} CLEANUP BLOCKED — source queue hoặc DLQ chưa rỗng ổn định "
        f"(không purge, không tự redrive, không xóa queue): source={last_src}, dlq={last_dlq}",
    )
    print("Fault mode: off; target cleared; Mapping: Disabled")
    print(f"W3-09 {args.case.upper()} CLEANUP PASS")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--prefix", default=infra.DEFAULT_PREFIX)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--zip-sha256-base64", required=True)
    parser.add_argument("--api-zip-sha256-base64", required=True)
    parser.add_argument("--case", choices=["tc05", "tc08", "tc15"], required=True)
    parser.add_argument("--phase", choices=["preflight", "run", "verify", "cleanup"], required=True)
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--artifacts", default="artifacts/improved")
    parser.add_argument("--timeout-seconds", type=int, default=240)
    parser.add_argument("--tc05-mode", choices=["strict", "client-retry"], default="strict")
    parser.add_argument("--tc05-max-retries", type=int, default=TC05_DEFAULT_MAX_RETRIES)
    parser.add_argument("--tc05-base-backoff-seconds", type=float, default=TC05_DEFAULT_BASE_BACKOFF_SECONDS)
    parser.add_argument("--tc05-max-backoff-seconds", type=float, default=TC05_DEFAULT_MAX_BACKOFF_SECONDS)
    parser.add_argument("--tc05-max-elapsed-seconds", type=float, default=TC05_DEFAULT_MAX_ELAPSED_SECONDS)
    parser.add_argument("--apply", action="store_true")
    return parser


def main():
    args = build_parser().parse_args()
    try:
        ctx = build_context(args)
        if args.phase == "preflight":
            run_preflight(args, ctx)
        elif args.phase == "run":
            infra.require(args.apply, "Phase run yêu cầu cờ --apply")
            run_workload(args, ctx)
        elif args.phase == "verify":
            run_verify(args, ctx)
        else:
            infra.require(args.apply, "Phase cleanup yêu cầu cờ --apply")
            run_cleanup(args, ctx)
    except infra.ImprovedAwsAccessDeniedError:
        sys.exit(2)


if __name__ == "__main__":
    main()
