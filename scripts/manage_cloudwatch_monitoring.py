"""Quản lý CloudWatch Dashboard và Alarms cho W3-08 trên AWS Learner Lab.

Hỗ trợ 4 phase qua --phase preflight|deploy|verify|cleanup:
- preflight: chỉ đọc; kiểm tra account, region, tài nguyên nền W3-07, quyền đọc
  CloudWatch, va chạm tên tài nguyên và metric custom hiện có.
- deploy: mặc định dry-run; chỉ tạo/cập nhật idempotent 1 Dashboard và 2 Alarms
  (không SNS, không AlarmActions) khi truyền cờ --apply, kèm manifest cục bộ
  lưu tăng dần (IN_PROGRESS / PARTIAL / COMPLETE) để có thể cleanup hoặc chạy
  lại an toàn nếu lỗi giữa chừng.
- verify: chỉ đọc; kiểm tra cấu hình thực tế, ownership, metric dimensions,
  ngưỡng cảnh báo, trạng thái alarm và datapoints lịch sử (không coi thiếu
  datapoint là 0, không dùng SetAlarmState).
- cleanup: mặc định dry-run; chỉ xóa đúng Dashboard và 2 Alarms đã xác minh
  ownership + đối chiếu nhất quán với manifest (COMPLETE/PARTIAL/IN_PROGRESS/CLEANED)
  khi truyền cờ --apply. Không xóa Lambda, SQS, DynamoDB hoặc CloudWatch Logs.
"""
import argparse
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import sys
import tempfile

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
QUEUE_NAME = PREFIX + "-queue"
DLQ_NAME = PREFIX + "-dlq"
TABLE = PREFIX + "-orders"
IDEMPOTENCY_TABLE = "lambda-powertools-improved-idempotency"

TAGS = {
    "Project": "lambda-powertools-order-processing",
    "Owner": "y0unglewis",
}
ALARM_TAGS = {
    **TAGS,
    "Task": "W3-08",
    "ManagedBy": "manage_cloudwatch_monitoring",
}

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

DASHBOARD_NAME = "lambda-powertools-order-processing-monitoring"
DLQ_ALARM_NAME = "lambda-powertools-order-processing-dlq-messages-alarm"
LAMBDA_ERRORS_ALARM_NAME = "lambda-powertools-order-processing-lambda-errors-alarm"
OWNERSHIP_MARKER = "[MANAGED-BY:y0unglewis/lambda-powertools-order-processing/W3-08]"

COUNT_METRICS = (
    "OrdersReceived",
    "OrdersProcessed",
    "DuplicateOrders",
    "OrderConflicts",
    "OrderErrors",
    "OrderRetries",
)
DURATION_METRIC = "ProcessingDuration"
METRIC_PERIOD_SECONDS = 60
MAX_DATAPOINTS_PER_QUERY = 1440

ACCESS_DENIED_CODES = frozenset({
    "AccessDenied",
    "AccessDeniedException",
    "UnauthorizedOperation",
    "AWS.SimpleQueueService.AccessDenied",
})
DASHBOARD_NOT_FOUND_CODES = frozenset({
    "ResourceNotFound",
    "DashboardNotFoundError",
})


class MonitoringAccessDeniedError(RuntimeError):
    """Lỗi phân quyền khi Learner Lab từ chối thao tác AWS CloudWatch/API."""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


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
        print(f"W3-08 BLOCKED (Learner Lab) — {operation} bị từ chối quyền: {code}: {msg}", flush=True)
        raise MonitoringAccessDeniedError(f"{operation}: {code}: {msg}") from exc
    raise RuntimeError(f"Lỗi AWS API hoặc cấu hình khi gọi {operation} ({code}): {msg}") from exc


def call_aws(operation, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ClientError as exc:
        handle_client_error(operation, exc)


def owned(tags):
    return all(tags.get(key) == value for key, value in TAGS.items())


def alarm_owned(tags):
    return (
        owned(tags)
        and tags.get("Task") == "W3-08"
        and tags.get("ManagedBy") == "manage_cloudwatch_monitoring"
    )


def make_session(region, session=None):
    if session is not None:
        return session, None
    require(boto3 is not None and Config is not None, "Thiếu thư viện boto3/botocore để gọi AWS")
    return boto3.Session(region_name=region), Config(retries={"total_max_attempts": 1})


def make_client(session, config, service):
    return session.client(service, config=config) if config is not None else session.client(service)


def build_alarm_specs():
    return [
        {
            "AlarmName": DLQ_ALARM_NAME,
            "AlarmDescription": (
                "Cảnh báo khi có ít nhất 1 message hiển thị trong DLQ "
                f"({DLQ_NAME}) — không cấu hình SNS/AlarmActions."
            ),
            "Namespace": "AWS/SQS",
            "MetricName": "ApproximateNumberOfMessagesVisible",
            "Dimensions": [{"Name": "QueueName", "Value": DLQ_NAME}],
            "Statistic": "Maximum",
            "Period": 60,
            "EvaluationPeriods": 1,
            "DatapointsToAlarm": 1,
            "Threshold": 1.0,
            "ComparisonOperator": "GreaterThanOrEqualToThreshold",
            "TreatMissingData": "notBreaching",
            "ActionsEnabled": False,
            "AlarmActions": [],
            "OKActions": [],
            "InsufficientDataActions": [],
        },
        {
            "AlarmName": LAMBDA_ERRORS_ALARM_NAME,
            "AlarmDescription": (
                "Cảnh báo khi Lambda Consumer phát sinh invocation Errors >= 1 "
                "(khác với custom OrderErrors hoặc partial record failure) — không SNS/AlarmActions."
            ),
            "Namespace": "AWS/Lambda",
            "MetricName": "Errors",
            "Dimensions": [{"Name": "FunctionName", "Value": CONSUMER}],
            "Statistic": "Sum",
            "Period": 60,
            "EvaluationPeriods": 1,
            "DatapointsToAlarm": 1,
            "Threshold": 1.0,
            "ComparisonOperator": "GreaterThanOrEqualToThreshold",
            "TreatMissingData": "notBreaching",
            "ActionsEnabled": False,
            "AlarmActions": [],
            "OKActions": [],
            "InsufficientDataActions": [],
        },
    ]


def build_dashboard_body(region, account):
    # Không hardcode số liệu kiểm thử lịch sử (ví dụ TC14) vào Dashboard.
    ownership_markdown = (
        f"## Order Processing Monitoring (W3-08)\n\n"
        f"{OWNERSHIP_MARKER}\n\n"
        f"- Account: {account}\n"
        f"- Region: {region}\n"
        f"- Custom namespace: `{METRICS_NAMESPACE}` (`service={METRICS_SERVICE_NAME}`)\n"
        f"- Lưu ý: Partial record failure chỉ tăng custom `OrderErrors`; "
        f"`AWS/Lambda Errors` chỉ tăng khi cả invocation lỗi hoặc timeout."
    )
    return {
        "widgets": [
            {
                "type": "text",
                "x": 0,
                "y": 0,
                "width": 24,
                "height": 3,
                "properties": {"markdown": ownership_markdown},
            },
            {
                "type": "metric",
                "x": 0,
                "y": 3,
                "width": 12,
                "height": 6,
                "properties": {
                    "title": "OrdersReceived & OrdersProcessed (Sum)",
                    "region": region,
                    "view": "timeSeries",
                    "stat": "Sum",
                    "period": 60,
                    "metrics": [
                        [METRICS_NAMESPACE, "OrdersReceived", "service", METRICS_SERVICE_NAME, {"stat": "Sum"}],
                        [METRICS_NAMESPACE, "OrdersProcessed", "service", METRICS_SERVICE_NAME, {"stat": "Sum"}],
                    ],
                },
            },
            {
                "type": "metric",
                "x": 12,
                "y": 3,
                "width": 12,
                "height": 6,
                "properties": {
                    "title": "DuplicateOrders & OrderConflicts (Sum)",
                    "region": region,
                    "view": "timeSeries",
                    "stat": "Sum",
                    "period": 60,
                    "metrics": [
                        [METRICS_NAMESPACE, "DuplicateOrders", "service", METRICS_SERVICE_NAME, {"stat": "Sum"}],
                        [METRICS_NAMESPACE, "OrderConflicts", "service", METRICS_SERVICE_NAME, {"stat": "Sum"}],
                    ],
                },
            },
            {
                "type": "metric",
                "x": 0,
                "y": 9,
                "width": 12,
                "height": 6,
                "properties": {
                    "title": "OrderErrors & OrderRetries (Sum)",
                    "region": region,
                    "view": "timeSeries",
                    "stat": "Sum",
                    "period": 60,
                    "metrics": [
                        [METRICS_NAMESPACE, "OrderErrors", "service", METRICS_SERVICE_NAME, {"stat": "Sum"}],
                        [METRICS_NAMESPACE, "OrderRetries", "service", METRICS_SERVICE_NAME, {"stat": "Sum"}],
                    ],
                },
            },
            {
                "type": "metric",
                "x": 12,
                "y": 9,
                "width": 12,
                "height": 6,
                "properties": {
                    "title": "ProcessingDuration (Average, ms)",
                    "region": region,
                    "view": "timeSeries",
                    "stat": "Average",
                    "period": 60,
                    "metrics": [
                        [METRICS_NAMESPACE, "ProcessingDuration", "service", METRICS_SERVICE_NAME, {"stat": "Average"}],
                    ],
                },
            },
            {
                "type": "metric",
                "x": 0,
                "y": 15,
                "width": 24,
                "height": 6,
                "properties": {
                    "title": "Lambda Consumer — Invocations, Errors & Duration",
                    "region": region,
                    "view": "timeSeries",
                    "period": 60,
                    "metrics": [
                        ["AWS/Lambda", "Invocations", "FunctionName", CONSUMER, {"stat": "Sum"}],
                        ["AWS/Lambda", "Errors", "FunctionName", CONSUMER, {"stat": "Sum"}],
                        ["AWS/Lambda", "Duration", "FunctionName", CONSUMER, {"stat": "Average", "yAxis": "right"}],
                    ],
                },
            },
            {
                "type": "metric",
                "x": 0,
                "y": 21,
                "width": 12,
                "height": 6,
                "properties": {
                    "title": "SQS Source Queue — Visible & NotVisible (Maximum)",
                    "region": region,
                    "view": "timeSeries",
                    "stat": "Maximum",
                    "period": 60,
                    "metrics": [
                        ["AWS/SQS", "ApproximateNumberOfMessagesVisible", "QueueName", QUEUE_NAME, {"stat": "Maximum"}],
                        ["AWS/SQS", "ApproximateNumberOfMessagesNotVisible", "QueueName", QUEUE_NAME, {"stat": "Maximum"}],
                    ],
                },
            },
            {
                "type": "metric",
                "x": 12,
                "y": 21,
                "width": 12,
                "height": 6,
                "properties": {
                    "title": "SQS DLQ — Visible Messages (Maximum)",
                    "region": region,
                    "view": "timeSeries",
                    "stat": "Maximum",
                    "period": 60,
                    "metrics": [
                        ["AWS/SQS", "ApproximateNumberOfMessagesVisible", "QueueName", DLQ_NAME, {"stat": "Maximum"}],
                    ],
                },
            },
        ]
    }


def extract_dashboard_metrics(body):
    entries = []
    for widget in body.get("widgets", []):
        if widget.get("type") != "metric":
            continue
        props = widget.get("properties", {})
        default_stat = props.get("stat")
        for row in props.get("metrics", []):
            require(isinstance(row, list) and len(row) >= 2, f"Metric entry không hợp lệ trong Dashboard: {row}")
            namespace = row[0]
            metric_name = row[1]
            tail = list(row[2:])
            opts = tail.pop() if tail and isinstance(tail[-1], dict) else {}
            require(len(tail) % 2 == 0, f"Dimension cặp key/value không hợp lệ cho {namespace}/{metric_name}")
            dims = {tail[i]: tail[i + 1] for i in range(0, len(tail), 2)}
            stat = opts.get("stat", default_stat)
            entries.append((namespace, metric_name, dims, stat))
    return entries


def dashboard_has_ownership(body, account, region):
    expected_account_line = f"- Account: {account}"
    expected_region_line = f"- Region: {region}"
    for widget in body.get("widgets", []):
        if widget.get("type") != "text":
            continue
        markdown = widget.get("properties", {}).get("markdown", "")
        if not isinstance(markdown, str):
            continue
        lines = {line.strip() for line in markdown.splitlines()}
        if (
            OWNERSHIP_MARKER in lines
            and expected_account_line in lines
            and expected_region_line in lines
        ):
            return True
    return False


def validate_dashboard_body(body, account, region):
    require(dashboard_has_ownership(body, account, region),
            f"Dashboard {DASHBOARD_NAME} thiếu ownership marker hoặc sai Account ID / Region")
    for widget in body.get("widgets", []):
        if widget.get("type") != "metric":
            continue
        props = widget.get("properties", {})
        require(props.get("region") == region,
                f"Dashboard {DASHBOARD_NAME} widget sai region: {props.get('region')} != {region}")
        require(props.get("period") == 60,
                f"Dashboard {DASHBOARD_NAME} widget sai period: {props.get('period')} != 60")
    entries = extract_dashboard_metrics(body)
    for _, metric_name, dims, _ in entries:
        for dim_key in dims:
            require(dim_key not in FORBIDDEN_DIMENSIONS,
                    f"Phát hiện dimension high-cardinality bị cấm trong Dashboard ({metric_name}): {dim_key}")

    expected = {
        (METRICS_NAMESPACE, "OrdersReceived", (("service", METRICS_SERVICE_NAME),), "Sum"),
        (METRICS_NAMESPACE, "OrdersProcessed", (("service", METRICS_SERVICE_NAME),), "Sum"),
        (METRICS_NAMESPACE, "DuplicateOrders", (("service", METRICS_SERVICE_NAME),), "Sum"),
        (METRICS_NAMESPACE, "OrderConflicts", (("service", METRICS_SERVICE_NAME),), "Sum"),
        (METRICS_NAMESPACE, "OrderErrors", (("service", METRICS_SERVICE_NAME),), "Sum"),
        (METRICS_NAMESPACE, "OrderRetries", (("service", METRICS_SERVICE_NAME),), "Sum"),
        (METRICS_NAMESPACE, "ProcessingDuration", (("service", METRICS_SERVICE_NAME),), "Average"),
        ("AWS/Lambda", "Invocations", (("FunctionName", CONSUMER),), "Sum"),
        ("AWS/Lambda", "Errors", (("FunctionName", CONSUMER),), "Sum"),
        ("AWS/Lambda", "Duration", (("FunctionName", CONSUMER),), "Average"),
        ("AWS/SQS", "ApproximateNumberOfMessagesVisible", (("QueueName", QUEUE_NAME),), "Maximum"),
        ("AWS/SQS", "ApproximateNumberOfMessagesNotVisible", (("QueueName", QUEUE_NAME),), "Maximum"),
        ("AWS/SQS", "ApproximateNumberOfMessagesVisible", (("QueueName", DLQ_NAME),), "Maximum"),
    }
    actual = {
        (ns, name, tuple(sorted(dims.items())), stat)
        for ns, name, dims, stat in entries
    }
    missing = expected - actual
    unexpected = actual - expected
    require(not missing, f"Dashboard thiếu metric bắt buộc: {sorted(missing)}")
    require(not unexpected, f"Dashboard chứa metric/dimension/stat ngoài đặc tả: {sorted(unexpected)}")


def validate_alarm_config(alarm, spec, tags):
    require(alarm_owned(tags),
            f"Alarm {spec['AlarmName']} thiếu tags ownership hợp lệ ({ALARM_TAGS})")
    for field in (
        "AlarmName",
        "Namespace",
        "MetricName",
        "Statistic",
        "Period",
        "EvaluationPeriods",
        "DatapointsToAlarm",
        "Threshold",
        "ComparisonOperator",
        "TreatMissingData",
    ):
        require(alarm.get(field) == spec[field],
                f"Alarm {spec['AlarmName']} sai trường {field}: {alarm.get(field)} != {spec[field]}")

    actual_dims = sorted((d.get("Name"), d.get("Value")) for d in alarm.get("Dimensions", []))
    expected_dims = sorted((d["Name"], d["Value"]) for d in spec["Dimensions"])
    require(actual_dims == expected_dims,
            f"Alarm {spec['AlarmName']} sai Dimensions: {actual_dims} != {expected_dims}")
    require(not alarm.get("Metrics"),
            f"Alarm {spec['AlarmName']} không được dùng metric math (Metrics)")
    require(not alarm.get("ExtendedStatistic"),
            f"Alarm {spec['AlarmName']} không được dùng ExtendedStatistic")
    require(alarm.get("ActionsEnabled") is False,
            f"Alarm {spec['AlarmName']} phải đặt ActionsEnabled=False")
    for action_field in ("AlarmActions", "OKActions", "InsufficientDataActions"):
        require(not alarm.get(action_field),
                f"Alarm {spec['AlarmName']} không được cấu hình {action_field} (không SNS/notifications)")


def inspect_existing_dashboard(cw, account, region):
    try:
        resp = cw.get_dashboard(DashboardName=DASHBOARD_NAME)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in DASHBOARD_NOT_FOUND_CODES:
            return None
        handle_client_error("cloudwatch:GetDashboard", exc)
    raw_body = resp.get("DashboardBody", "{}")
    try:
        body = json.loads(raw_body)
    except ValueError as exc:
        raise RuntimeError(f"DashboardBody hiện có của {DASHBOARD_NAME} không phải JSON hợp lệ") from exc
    require(dashboard_has_ownership(body, account, region),
            f"Va chạm tên Dashboard: {DASHBOARD_NAME} đã tồn tại nhưng không xác minh được ownership W3-08")
    return body


def inspect_existing_alarm(cw, alarm_name, account, region):
    resp = call_aws(
        "cloudwatch:DescribeAlarms",
        cw.describe_alarms,
        AlarmNames=[alarm_name],
        AlarmTypes=["MetricAlarm"],
    )
    alarms = resp.get("MetricAlarms", [])
    if not alarms:
        return None, {}
    require(len(alarms) == 1, f"Không xác định duy nhất Alarm {alarm_name}")
    alarm = alarms[0]
    expected_arn = f"arn:aws:cloudwatch:{region}:{account}:alarm:{alarm_name}"
    require(alarm.get("AlarmName") == alarm_name and alarm.get("AlarmArn") == expected_arn,
            f"Va chạm hoặc sai ARN Alarm {alarm_name}: {alarm.get('AlarmArn')} != {expected_arn}")
    tag_list = call_aws(
        "cloudwatch:ListTagsForResource",
        cw.list_tags_for_resource,
        ResourceARN=alarm["AlarmArn"],
    ).get("Tags", [])
    tags = {item["Key"]: item["Value"] for item in tag_list}
    require(alarm_owned(tags),
            f"Va chạm tên Alarm: {alarm_name} đã tồn tại nhưng không thuộc ownership W3-08")
    return alarm, tags


def validate_cli_args(args):
    require(re.fullmatch(r"\d{12}", args.account), "Account ID không hợp lệ")
    require(re.fullmatch(r"[0-9a-f]{40}", args.git_sha), "Git SHA không hợp lệ")
    require(1 <= args.lookback_hours <= 336, "--lookback-hours phải trong khoảng 1..336")
    if args.phase in ("preflight", "verify"):
        require(not args.apply, f"Phase {args.phase} chỉ đọc, không dùng cờ --apply")


def inspect_base_resources(args, session=None):
    validate_cli_args(args)
    sess, config = make_session(args.region, session)
    sts = make_client(sess, config, "sts")
    account = call_aws("sts:GetCallerIdentity", sts.get_caller_identity)["Account"]
    require(account == args.account, "Sai AWS Account")

    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Git SHA:", args.git_sha)
    print("Phase:", args.phase.upper())
    print("Apply:", bool(args.apply), flush=True)

    lam = make_client(sess, config, "lambda")
    sqs = make_client(sess, config, "sqs")
    ddb = make_client(sess, config, "dynamodb")
    cw = make_client(sess, config, "cloudwatch")

    fn = call_aws("lambda:GetFunctionConfiguration", lam.get_function_configuration, FunctionName=CONSUMER)
    expected_arn = f"arn:aws:lambda:{args.region}:{args.account}:function:{CONSUMER}"
    require(fn["FunctionArn"] == expected_arn, "Sai Consumer ARN")
    require(owned(call_aws("lambda:ListTags", lam.list_tags, Resource=fn["FunctionArn"])["Tags"]),
            "Sai tags Consumer")
    require(fn["State"] == "Active" and fn["LastUpdateStatus"] == "Successful", "Consumer chưa sẵn sàng")
    require(fn["Role"] == f"arn:aws:iam::{args.account}:role/LabRole", "Sai LabRole")
    require(fn["Runtime"] == "nodejs22.x" and fn["Timeout"] == 10, "Sai runtime/timeout Consumer")

    for name in (TABLE, IDEMPOTENCY_TABLE):
        table = call_aws("dynamodb:DescribeTable", ddb.describe_table, TableName=name)["Table"]
        require(table["TableStatus"] == "ACTIVE", f"Bảng {name} chưa sẵn sàng")
        ddb_tags = call_aws(
            "dynamodb:ListTagsOfResource",
            ddb.list_tags_of_resource,
            ResourceArn=table["TableArn"],
        )["Tags"]
        require(owned({t["Key"]: t["Value"] for t in ddb_tags}), f"Sai tags bảng {name}")

    queue_url = call_aws("sqs:GetQueueUrl", sqs.get_queue_url, QueueName=QUEUE_NAME)["QueueUrl"]
    dlq_url = call_aws("sqs:GetQueueUrl", sqs.get_queue_url, QueueName=DLQ_NAME)["QueueUrl"]
    queue_arn = f"arn:aws:sqs:{args.region}:{args.account}:{QUEUE_NAME}"
    dlq_arn = f"arn:aws:sqs:{args.region}:{args.account}:{DLQ_NAME}"
    source = None
    for url, arn in ((queue_url, queue_arn), (dlq_url, dlq_arn)):
        require(owned(call_aws("sqs:ListQueueTags", sqs.list_queue_tags, QueueUrl=url).get("Tags", {})),
                "Sai tags queue")
        attrs = call_aws("sqs:GetQueueAttributes", sqs.get_queue_attributes, QueueUrl=url, AttributeNames=["All"])["Attributes"]
        require(attrs["QueueArn"] == arn and attrs.get("FifoQueue", "false") == "false",
                "Sai queue ARN hoặc loại queue")
        require(attrs.get("SqsManagedSseEnabled") == "true" or attrs.get("KmsMasterKeyId"),
                "Queue chưa xác minh encryption")
        if arn == queue_arn:
            source = attrs

    policy = json.loads(source["RedrivePolicy"])
    require(policy["deadLetterTargetArn"] == dlq_arn and int(policy["maxReceiveCount"]) == 5,
            "Sai redrive policy")

    mappings = [
        mapping
        for page in call_aws(
            "lambda:ListEventSourceMappings",
            lambda: lam.get_paginator("list_event_source_mappings").paginate(FunctionName=CONSUMER),
        )
        for mapping in page["EventSourceMappings"]
    ]
    require(len(mappings) == 1, "Số lượng Event Source Mapping không đúng")
    mapping = mappings[0]
    require(mapping["EventSourceArn"] == queue_arn
            and mapping["FunctionArn"] == fn["FunctionArn"]
            and "ReportBatchItemFailures" in (mapping.get("FunctionResponseTypes") or [])
            and mapping["BatchSize"] == 5
            and mapping["MaximumBatchingWindowInSeconds"] == 0,
            "Sai cấu hình Event Source Mapping")
    require(mapping.get("ScalingConfig", {}).get("MaximumConcurrency") == 5
            and call_aws("lambda:GetFunctionConcurrency", lam.get_function_concurrency, FunctionName=CONSUMER).get("ReservedConcurrentExecutions") == 5
            and call_aws("lambda:GetFunctionConcurrency", lam.get_function_concurrency, FunctionName=API_FUNCTION).get("ReservedConcurrentExecutions") == 2,
            "Sai concurrency so với giới hạn Lab")

    return {"cw": cw, "mapping": mapping, "fn": fn}


def save_manifest(path_str, data):
    path = Path(path_str)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, indent=2)
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=f".{path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(payload)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, path)
        tmp_path = None
    except Exception:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise
    return path


def load_manifest(path_str):
    path = Path(path_str)
    require(path.is_file(), f"Không tìm thấy manifest W3-08: {path_str}")
    return json.loads(path.read_text(encoding="utf-8"))


def build_manifest(
    args,
    status,
    deployed_dashboard,
    deployed_alarms,
    failed_step=None,
    error_type=None,
    validation_messages=None,
):
    now_iso = datetime.now(timezone.utc).isoformat()
    manifest = {
        "task": "W3-08",
        "status": status,
        "account": args.account,
        "region": args.region,
        "gitSha": args.git_sha,
        "updatedAtUtc": now_iso,
        "ownershipMarker": OWNERSHIP_MARKER,
        "dashboardName": DASHBOARD_NAME,
        "alarms": [spec["AlarmName"] for spec in build_alarm_specs()],
        "deployedResources": {
            "dashboard": bool(deployed_dashboard),
            "alarms": list(deployed_alarms),
        },
        "tags": ALARM_TAGS,
    }
    if status == "COMPLETE":
        manifest["deployedAtUtc"] = now_iso
    if status == "CLEANED":
        manifest["cleanedAtUtc"] = now_iso
    if failed_step is not None:
        manifest["failedStep"] = failed_step
    if error_type is not None:
        manifest["errorType"] = error_type
    if validation_messages is not None:
        manifest["validationMessages"] = list(validation_messages)
    return manifest


def validate_manifest_for_cleanup(manifest, args, expected_alarms):
    require(isinstance(manifest, dict), "Manifest W3-08 không phải JSON object hợp lệ")
    status = manifest.get("status", "COMPLETE")
    require(
        manifest.get("task") == "W3-08"
        and status in ("COMPLETE", "PARTIAL", "IN_PROGRESS", "CLEANED")
        and manifest.get("ownershipMarker") == OWNERSHIP_MARKER
        and manifest.get("account") == args.account
        and manifest.get("region") == args.region
        and manifest.get("dashboardName") == DASHBOARD_NAME
        and manifest.get("alarms") == expected_alarms,
        "Manifest W3-08 không khớp ownership, trạng thái, tài khoản, region hoặc danh sách tài nguyên",
    )

    deployed = manifest.get("deployedResources")
    require(
        isinstance(deployed, dict),
        "Manifest W3-08 thiếu hoặc sai định dạng deployedResources. "
        "Recovery: kiểm tra bằng --phase preflight rồi đồng bộ lại manifest bằng --phase deploy --apply.",
    )
    manifest_dashboard = deployed.get("dashboard")
    manifest_alarms = deployed.get("alarms")
    expected_alarm_set = set(expected_alarms)
    require(
        isinstance(manifest_dashboard, bool)
        and isinstance(manifest_alarms, list)
        and all(isinstance(name, str) and name in expected_alarm_set for name in manifest_alarms)
        and len(set(manifest_alarms)) == len(manifest_alarms),
        "Manifest W3-08 có deployedResources không hợp lệ hoặc chứa tài nguyên ngoài danh sách W3-08. "
        "Recovery: kiểm tra thủ công và không tự động xóa tài nguyên ngoài manifest.",
    )

    if status == "CLEANED":
        require(
            not manifest_dashboard and not manifest_alarms,
            "Manifest W3-08 không nhất quán nội tại: status=CLEANED nhưng deployedResources chưa rỗng. "
            "Recovery: kiểm tra bằng --phase preflight và đồng bộ lại bằng --phase deploy --apply trước khi cleanup.",
        )
    elif status == "COMPLETE":
        require(
            manifest_dashboard and set(manifest_alarms) == expected_alarm_set,
            "Manifest W3-08 không nhất quán nội tại: status=COMPLETE nhưng deployedResources không đủ tài nguyên. "
            "Recovery: kiểm tra bằng --phase preflight và đồng bộ lại bằng --phase deploy --apply trước khi cleanup.",
        )

    return status, manifest_dashboard, list(manifest_alarms)


def run_preflight(args, ctx):
    cw = ctx["cw"]
    dashboards = call_aws("cloudwatch:ListDashboards", cw.list_dashboards).get("DashboardEntries", [])
    existing_dashboard = inspect_existing_dashboard(cw, args.account, args.region)
    alarm_specs = build_alarm_specs()
    existing_alarms = {}
    for spec in alarm_specs:
        alarm, _ = inspect_existing_alarm(cw, spec["AlarmName"], args.account, args.region)
        existing_alarms[spec["AlarmName"]] = alarm is not None

    metrics_resp = call_aws(
        "cloudwatch:ListMetrics",
        cw.list_metrics,
        Namespace=METRICS_NAMESPACE,
        Dimensions=[{"Name": "service", "Value": METRICS_SERVICE_NAME}],
    )
    discovered = sorted({item["MetricName"] for item in metrics_resp.get("Metrics", [])})
    print("Total dashboards in region:", len(dashboards))
    print("Existing W3-08 dashboard:", existing_dashboard is not None)
    print("Existing W3-08 alarms:", json.dumps(existing_alarms))
    print("Discovered custom metrics (OrderProcessing):", json.dumps(discovered))
    print("Planned resources:", json.dumps({
        "dashboard": DASHBOARD_NAME,
        "alarms": [spec["AlarmName"] for spec in alarm_specs],
    }))
    print("W3-08 PREFLIGHT PASS — chỉ đọc, đã xác minh quyền và kiểm tra va chạm tên")


def run_deploy(args, ctx):
    cw = ctx["cw"]
    existing_dashboard = inspect_existing_dashboard(cw, args.account, args.region)
    alarm_specs = build_alarm_specs()
    existing_alarms = {}
    for spec in alarm_specs:
        alarm, _ = inspect_existing_alarm(cw, spec["AlarmName"], args.account, args.region)
        existing_alarms[spec["AlarmName"]] = alarm is not None

    dashboard_body = build_dashboard_body(args.region, args.account)
    validate_dashboard_body(dashboard_body, args.account, args.region)

    if not args.apply:
        print("DRY-RUN PLAN:", json.dumps({
            "dashboard": {
                "name": DASHBOARD_NAME,
                "action": "update" if existing_dashboard is not None else "create",
                "widgets": len(dashboard_body["widgets"]),
            },
            "alarms": [
                {
                    "name": spec["AlarmName"],
                    "action": "update" if existing_alarms[spec["AlarmName"]] else "create",
                    "namespace": spec["Namespace"],
                    "metric": spec["MetricName"],
                    "statistic": spec["Statistic"],
                    "threshold": spec["Threshold"],
                }
                for spec in alarm_specs
            ],
        }))
        print("W3-08 DEPLOY DRY-RUN — chưa thay đổi AWS (cần --apply)")
        return

    deployed_dashboard = existing_dashboard is not None
    deployed_alarms = [name for name, exists in existing_alarms.items() if exists]
    tags_payload = [{"Key": k, "Value": v} for k, v in ALARM_TAGS.items()]
    current_step = f"dashboard:{DASHBOARD_NAME}"
    partial_manifest_saved = False

    try:
        put_resp = call_aws(
            "cloudwatch:PutDashboard",
            cw.put_dashboard,
            DashboardName=DASHBOARD_NAME,
            DashboardBody=json.dumps(dashboard_body),
        )
        validation_msgs = put_resp.get("DashboardValidationMessages", [])
        if validation_msgs:
            # AWS vẫn có thể đã tạo/cập nhật Dashboard dù trả DashboardValidationMessages (warning).
            live_dashboard = inspect_existing_dashboard(cw, args.account, args.region)
            deployed_dashboard = live_dashboard is not None
            if deployed_dashboard or deployed_alarms:
                partial_manifest = save_manifest(
                    args.manifest,
                    build_manifest(
                        args,
                        "PARTIAL",
                        deployed_dashboard,
                        deployed_alarms,
                        failed_step=current_step,
                        error_type="DashboardValidationWarning",
                        validation_messages=validation_msgs,
                    ),
                )
                partial_manifest_saved = True
                print(
                    f"W3-08 PARTIAL DEPLOY — PutDashboard trả warning nhưng đã xác minh tài nguyên thực tế "
                    f"(dashboardExists={deployed_dashboard}) và lưu manifest tại {partial_manifest}. "
                    "Chạy --phase cleanup --apply để dọn sạch hoặc sửa lỗi và chạy lại --phase deploy --apply.",
                    flush=True,
                )
            raise RuntimeError(
                "Dashboard validation cảnh báo/lỗi "
                f"(đã xác minh tài nguyên thực tế dashboardExists={deployed_dashboard}): {validation_msgs}"
            )
        deployed_dashboard = True
        save_manifest(
            args.manifest,
            build_manifest(args, "IN_PROGRESS", deployed_dashboard, deployed_alarms),
        )

        for spec in alarm_specs:
            alarm_name = spec["AlarmName"]
            current_step = f"alarm:{alarm_name}"
            # AWS CloudWatch PutMetricAlarm chỉ chấp nhận Tags khi tạo mới;
            # khi cập nhật alarm W3-08 đã tồn tại (đã xác minh tags ở trên), không truyền lại Tags.
            if existing_alarms[alarm_name]:
                call_aws("cloudwatch:PutMetricAlarm", cw.put_metric_alarm, **spec)
            else:
                call_aws("cloudwatch:PutMetricAlarm", cw.put_metric_alarm, **spec, Tags=tags_payload)
            if alarm_name not in deployed_alarms:
                deployed_alarms.append(alarm_name)
            save_manifest(
                args.manifest,
                build_manifest(args, "IN_PROGRESS", deployed_dashboard, deployed_alarms),
            )
    except Exception as exc:
        if not partial_manifest_saved and (deployed_dashboard or deployed_alarms):
            partial_manifest = save_manifest(
                args.manifest,
                build_manifest(
                    args,
                    "PARTIAL",
                    deployed_dashboard,
                    deployed_alarms,
                    failed_step=current_step,
                    error_type=type(exc).__name__,
                ),
            )
            print(
                f"W3-08 PARTIAL DEPLOY — đã lưu manifest tại {partial_manifest} ở bước {current_step}. "
                "Chạy --phase cleanup --apply để dọn sạch hoặc chạy lại --phase deploy --apply để hoàn tất idempotent.",
                flush=True,
            )
        raise

    saved = save_manifest(
        args.manifest,
        build_manifest(args, "COMPLETE", deployed_dashboard, deployed_alarms),
    )
    print("Saved manifest:", saved)
    print("W3-08 DEPLOY PASS — đã tạo/cập nhật idempotent 1 Dashboard và 2 Alarms")


def _to_utc(dt):
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def align_utc_minute_window(start_dt, end_dt):
    start_utc = _to_utc(start_dt)
    end_utc = _to_utc(end_dt)
    aligned_start = start_utc.replace(second=0, microsecond=0)
    if end_utc.second > 0 or end_utc.microsecond > 0:
        aligned_end = end_utc.replace(second=0, microsecond=0) + timedelta(minutes=1)
    else:
        aligned_end = end_utc.replace(second=0, microsecond=0)
    require(aligned_end > aligned_start, "Khoảng thời gian truy vấn metric không hợp lệ")
    return aligned_start, aligned_end


def iter_metric_windows(start_dt, end_dt, period=METRIC_PERIOD_SECONDS, max_datapoints=MAX_DATAPOINTS_PER_QUERY):
    require(period > 0 and max_datapoints > 0, "Tham số phân đoạn metric không hợp lệ")
    aligned_start, aligned_end = align_utc_minute_window(start_dt, end_dt)
    step = timedelta(seconds=period * max_datapoints)
    cursor = aligned_start
    while cursor < aligned_end:
        chunk_end = min(cursor + step, aligned_end)
        yield cursor, chunk_end
        cursor = chunk_end


def _normalize_timestamp_key(raw_ts):
    if isinstance(raw_ts, datetime):
        return _to_utc(raw_ts).isoformat()
    return str(raw_ts)


def query_historical_stats(cw, namespace, metric_name, dimensions, statistic, start_dt, end_dt):
    stats_fields = [statistic] if statistic != "Average" else ["SampleCount", "Average", "Sum"]
    dedup_by_ts = {}
    unkeyed_points = []
    for chunk_start, chunk_end in iter_metric_windows(
        start_dt,
        end_dt,
        period=METRIC_PERIOD_SECONDS,
        max_datapoints=MAX_DATAPOINTS_PER_QUERY,
    ):
        chunk_points = call_aws(
            "cloudwatch:GetMetricStatistics",
            cw.get_metric_statistics,
            Namespace=namespace,
            MetricName=metric_name,
            Dimensions=dimensions,
            StartTime=chunk_start,
            EndTime=chunk_end,
            Period=METRIC_PERIOD_SECONDS,
            Statistics=stats_fields,
        ).get("Datapoints", [])
        for point in chunk_points:
            if "Timestamp" in point and point["Timestamp"] is not None:
                key = _normalize_timestamp_key(point["Timestamp"])
                if key not in dedup_by_ts:
                    dedup_by_ts[key] = point
            else:
                unkeyed_points.append(point)

    points = list(dedup_by_ts.values()) + unkeyed_points
    if not points:
        return None
    if statistic == "Sum":
        return {"datapoints": len(points), "Sum": sum(p["Sum"] for p in points)}
    if statistic == "Maximum":
        return {"datapoints": len(points), "Maximum": max(p["Maximum"] for p in points)}
    samples = sum(p["SampleCount"] for p in points)
    total = sum(p["Sum"] for p in points)
    return {
        "datapoints": len(points),
        "SampleCount": samples,
        "Average": (total / samples) if samples > 0 else None,
    }


def run_verify(args, ctx, now_dt=None):
    cw = ctx["cw"]
    dashboard_body = inspect_existing_dashboard(cw, args.account, args.region)
    require(dashboard_body is not None, f"Chưa tồn tại Dashboard {DASHBOARD_NAME}")
    validate_dashboard_body(dashboard_body, args.account, args.region)

    alarm_specs = build_alarm_specs()
    alarm_states = {}
    for spec in alarm_specs:
        alarm, tags = inspect_existing_alarm(cw, spec["AlarmName"], args.account, args.region)
        require(alarm is not None, f"Chưa tồn tại Alarm {spec['AlarmName']}")
        validate_alarm_config(alarm, spec, tags)
        alarm_states[spec["AlarmName"]] = {
            "StateValue": alarm.get("StateValue"),
            "StateReason": alarm.get("StateReason"),
        }

    end_dt = now_dt or datetime.now(timezone.utc)
    start_dt = end_dt - timedelta(hours=args.lookback_hours)
    custom_dims = [{"Name": "service", "Value": METRICS_SERVICE_NAME}]
    observed = {}
    for metric_name in COUNT_METRICS:
        observed[f"{METRICS_NAMESPACE}/{metric_name}"] = query_historical_stats(
            cw, METRICS_NAMESPACE, metric_name, custom_dims, "Sum", start_dt, end_dt
        )
    observed[f"{METRICS_NAMESPACE}/{DURATION_METRIC}"] = query_historical_stats(
        cw, METRICS_NAMESPACE, DURATION_METRIC, custom_dims, "Average", start_dt, end_dt
    )
    observed["AWS/Lambda/Errors"] = query_historical_stats(
        cw, "AWS/Lambda", "Errors", [{"Name": "FunctionName", "Value": CONSUMER}], "Sum", start_dt, end_dt
    )
    observed["AWS/SQS/DLQVisible"] = query_historical_stats(
        cw, "AWS/SQS", "ApproximateNumberOfMessagesVisible", [{"Name": "QueueName", "Value": DLQ_NAME}], "Maximum", start_dt, end_dt
    )

    print("Dashboard verified:", DASHBOARD_NAME)
    print("Alarm states (không dùng SetAlarmState):", json.dumps(alarm_states))
    print(f"Historical datapoints ({args.lookback_hours}h, None = không có datapoint):", json.dumps(observed))
    print("W3-08 VERIFY PASS — cấu hình Dashboard và 2 Alarms hợp lệ (chưa tự cleanup)")


def run_cleanup(args, ctx):
    cw = ctx["cw"]
    manifest = load_manifest(args.manifest)
    expected_alarms = [spec["AlarmName"] for spec in build_alarm_specs()]
    manifest_status, manifest_dashboard, manifest_alarms = validate_manifest_for_cleanup(
        manifest, args, expected_alarms
    )

    live_dashboard = inspect_existing_dashboard(cw, args.account, args.region)
    live_alarms = []
    for name in expected_alarms:
        alarm, _ = inspect_existing_alarm(cw, name, args.account, args.region)
        if alarm is not None:
            live_alarms.append(name)

    untracked_dashboard = (live_dashboard is not None) and not manifest_dashboard
    untracked_alarms = sorted(set(live_alarms) - set(manifest_alarms))
    missing_dashboard = manifest_dashboard and (live_dashboard is None)
    missing_alarms = sorted(set(manifest_alarms) - set(live_alarms))

    if untracked_dashboard or untracked_alarms or missing_dashboard or missing_alarms:
        details = {
            "manifestStatus": manifest_status,
            "untrackedDashboard": DASHBOARD_NAME if untracked_dashboard else None,
            "untrackedAlarms": untracked_alarms,
            "missingDashboard": DASHBOARD_NAME if missing_dashboard else None,
            "missingAlarms": missing_alarms,
        }
        raise RuntimeError(
            "Trạng thái manifest W3-08 không nhất quán với tài nguyên thực tế trên AWS; "
            f"dừng cleanup và không xóa tài nguyên ngoài manifest: {json.dumps(details)}. "
            "Recovery: kiểm tra bằng --phase preflight, sau đó đồng bộ lại trạng thái/manifest "
            "bằng --phase deploy --apply rồi mới chạy lại --phase cleanup --apply."
        )

    if manifest_status == "IN_PROGRESS":
        print(
            "CẢNH BÁO — Phát hiện manifest W3-08 ở trạng thái IN_PROGRESS (phiên triển khai bị gián đoạn). "
            "Đã đối chiếu khớp hoàn toàn với tài nguyên thực tế có ownership W3-08 trước khi cleanup.",
            flush=True,
        )

    delete_dashboard = manifest_dashboard
    delete_alarms = list(manifest_alarms)

    if not args.apply:
        print("CLEANUP DRY-RUN:", json.dumps({
            "manifestStatus": manifest_status,
            "deleteDashboard": DASHBOARD_NAME if delete_dashboard else None,
            "deleteAlarms": delete_alarms,
            "untouched": [CONSUMER, API_FUNCTION, QUEUE_NAME, DLQ_NAME, TABLE, IDEMPOTENCY_TABLE],
        }))
        print("W3-08 CLEANUP DRY-RUN — chưa xóa tài nguyên (cần --apply)")
        return

    remaining_dashboard = delete_dashboard
    remaining_alarms = list(delete_alarms)
    current_step = None
    try:
        if delete_dashboard:
            current_step = f"delete_dashboard:{DASHBOARD_NAME}"
            call_aws("cloudwatch:DeleteDashboards", cw.delete_dashboards, DashboardNames=[DASHBOARD_NAME])
            remaining_dashboard = False
            save_manifest(
                args.manifest,
                build_manifest(args, "IN_PROGRESS", remaining_dashboard, remaining_alarms),
            )
        if delete_alarms:
            current_step = f"delete_alarms:{','.join(delete_alarms)}"
            call_aws("cloudwatch:DeleteAlarms", cw.delete_alarms, AlarmNames=delete_alarms)
            remaining_alarms = []
            save_manifest(
                args.manifest,
                build_manifest(args, "IN_PROGRESS", remaining_dashboard, remaining_alarms),
            )
    except Exception as exc:
        partial_manifest = save_manifest(
            args.manifest,
            build_manifest(
                args,
                "PARTIAL",
                remaining_dashboard,
                remaining_alarms,
                failed_step=current_step,
                error_type=type(exc).__name__,
            ),
        )
        print(
            f"W3-08 PARTIAL CLEANUP — đã lưu manifest tại {partial_manifest} ở bước {current_step}. "
            "Chạy lại --phase cleanup --apply sau khi khắc phục lỗi để hoàn tất.",
            flush=True,
        )
        raise

    require(inspect_existing_dashboard(cw, args.account, args.region) is None, "Dashboard vẫn tồn tại sau cleanup")
    for name in expected_alarms:
        alarm, _ = inspect_existing_alarm(cw, name, args.account, args.region)
        require(alarm is None, f"Alarm {name} vẫn tồn tại sau cleanup")

    save_manifest(args.manifest, build_manifest(args, "CLEANED", False, []))
    print("W3-08 CLEANUP PASS — chỉ xóa tài nguyên monitoring W3-08")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--phase", choices=["preflight", "deploy", "verify", "cleanup"], required=True)
    parser.add_argument("--manifest", default=".w3-08-monitoring-manifest.json")
    parser.add_argument("--lookback-hours", type=int, default=24)
    parser.add_argument("--apply", action="store_true",
                        help="Cho phép tạo/cập nhật (deploy) hoặc xóa (cleanup); mặc định dry-run/chỉ đọc.")
    args = parser.parse_args()

    try:
        ctx = inspect_base_resources(args)
        if args.phase == "preflight":
            run_preflight(args, ctx)
        elif args.phase == "deploy":
            run_deploy(args, ctx)
        elif args.phase == "verify":
            run_verify(args, ctx)
        else:
            run_cleanup(args, ctx)
    except MonitoringAccessDeniedError:
        sys.exit(2)


if __name__ == "__main__":
    main()
