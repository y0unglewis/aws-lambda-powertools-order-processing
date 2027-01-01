"""Kiểm tra bảo mật, triển khai, xác minh, migration và dọn dẹp hệ thống Improved (W3-09).

Tái sử dụng thiết kế Dashboard/Alarms và helper an toàn từ
scripts/manage_cloudwatch_monitoring.py, giữ nguyên cấu hình đã nghiệm thu từ W2 đến W3-08.
Chạy trong AWS CloudShell hoặc môi trường có boto3; không tạo/sửa IAM role, không dùng X-Ray,
không bao giờ gọi purge_queue và không tự redrive.

Các phase hỗ trợ qua --phase:
- preflight: chỉ đọc; account, region, ownership, guard trước mutation, artifact ZIP.
- security-audit: chỉ đọc; AWS_IAM, TLS, throttling (cấu hình, không phải test 429 thật),
  Lambda policy, Function URL, encryption, concurrency, tags, CodeSha256, env, ESM, TTL,
  Dashboard/Alarms và secret scan (repository + evidence + nội dung ZIP).
- secret-scan: chỉ đọc, offline (không cần AWS); quét secret trên repository thật.
- migrate-logs: mặc định chỉ đọc; lập kế hoạch/snapshot adoption cho 2 log group W2 chưa có
  ownership tags. Chỉ gắn tags (không đổi retention, không xóa) khi có --apply kèm
  --confirm-adopt-log-groups, --evidence-saved-ref và --migration-snapshot đã được duyệt.
- deploy: mặc định dry-run; tạo/cập nhật idempotent khi --apply. Tài nguyên đã tồn tại cùng tên
  chỉ được cập nhật tại chỗ khi có --allow-existing-update. Manifest atomic được ghi trước mutation
  đầu tiên và checkpoint ngay sau từng API tạo tài nguyên thành công.
- verify: chỉ đọc; cùng bộ kiểm tra cấu hình với security-audit (không gồm secret scan).
- cleanup: mặc định dry-run; chỉ xóa tài nguyên trong manifest đã xác minh ownership, chỉ xóa queue
  khi rỗng và ổn định, yêu cầu --confirm-data-destruction + --evidence-saved-ref khi xóa dữ liệu.
"""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import zipfile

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

try:
    from scripts import manage_cloudwatch_monitoring as monitoring
except ImportError:  # Hỗ trợ chạy trực tiếp khi upload phẳng hai file lên CloudShell.
    import manage_cloudwatch_monitoring as monitoring

DEFAULT_PREFIX = "lambda-powertools-baseline"
IDEMPOTENCY_TABLE = "lambda-powertools-improved-idempotency"
ROUTES = ("GET /health", "POST /orders", "GET /orders/{orderId}")

BASE_TAGS = {"Project": "lambda-powertools-order-processing", "Owner": "y0unglewis"}
IMPROVED_TAGS = {**BASE_TAGS, "Environment": "lab", "Variant": "improved"}
ADOPTION_TAGS = {**IMPROVED_TAGS, "AdoptedBy": "W3-09-migrate-logs"}
ALARM_TAGS = dict(monitoring.ALARM_TAGS)

RUNTIME = "nodejs22.x"
HANDLER = "index.handler"
TIMEOUT_SECONDS = 10
MEMORY_SIZE_MB = 256
API_CONCURRENCY = 2
CONSUMER_CONCURRENCY = 5
ESM_MAX_CONCURRENCY = 5
LAB_MAX_CONCURRENCY = 10
BATCH_SIZE = 5
BATCH_WINDOW_SECONDS = 0
VISIBILITY_TIMEOUT_SECONDS = 60
QUEUE_RETENTION_SECONDS = 345600
DLQ_RETENTION_SECONDS = 1209600
MAX_RECEIVE_COUNT = 5
IDEMPOTENCY_TTL_SECONDS = 86400
LOG_RETENTION_DAYS = 7
STAGE_THROTTLE_BURST = 10
STAGE_THROTTLE_RATE = 5.0
MAX_ZIP_BYTES = 50 * 1024 * 1024
QUEUE_COUNT_ATTRS = (
    "ApproximateNumberOfMessages",
    "ApproximateNumberOfMessagesNotVisible",
    "ApproximateNumberOfMessagesDelayed",
)
BASE64_SHA256_RE = re.compile(r"[A-Za-z0-9+/]{43}=")

# ---------------------------------------------------------------------------
# Secret scanner
# ---------------------------------------------------------------------------
SECRET_SCAN_REQUIRED_DIRS = ("src", "scripts", "docs", ".github", "tests", "evidence")
SECRET_SCAN_REQUIRED_ROOT_FILES = ("package.json",)
SECRET_SCAN_SKIP_DIRS = frozenset({".git", "node_modules", "dist", "__pycache__", "coverage"})
SECRET_SCAN_TEXT_EXTS = frozenset({
    ".ts", ".js", ".cjs", ".mjs", ".py", ".json", ".yml", ".yaml", ".md", ".txt", ".sh",
    ".ps1", ".cfg", ".ini", ".toml", ".env", ".log", ".csv", ".html", ".xml", ".conf",
})
SECRET_SCAN_TEXT_NAMES = frozenset({".npmrc", ".gitignore", ".gitattributes", ".nvmrc", "Dockerfile"})
ZIP_TEXT_EXTS = frozenset({".js", ".cjs", ".mjs", ".json", ".ts", ".txt", ".md", ".yml", ".yaml", ".env", ".cfg", ".ini"})
MAX_TEXT_FILE_BYTES = 10 * 1024 * 1024
MAX_ZIP_MEMBER_BYTES = 20 * 1024 * 1024
# Khóa ví dụ trong tài liệu AWS (không phải credential); chỉ được bỏ qua bên trong node_modules của ZIP.
DOC_EXAMPLE_KEYS = frozenset({"AKIA" + "IOSFODNN7EXAMPLE", "ASIA" + "IOSFODNN7EXAMPLE"})
SECRET_PATTERNS = {
    "aws-access-key-id": re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),
    "aws-secret-assignment": re.compile(r"aws_secret_access_key\s*[:=]\s*['\"]?[A-Za-z0-9/+=]{20,}", re.I),
    "aws-session-token-assignment": re.compile(r"aws_session_token\s*[:=]\s*['\"]?[A-Za-z0-9/+=]{20,}", re.I),
    "private-key-block": re.compile(r"BEGIN [A-Z ]*PRIVATE KEY"),
    "github-token": re.compile(r"\b(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"),
}
NOT_FOUND_CODES = frozenset({
    "ResourceNotFound",
    "ResourceNotFoundException",
    "DashboardNotFoundError",
    "AWS.SimpleQueueService.NonExistentQueue",
    "QueueDoesNotExist",
    "NotFoundException",
})


class ImprovedAwsAccessDeniedError(RuntimeError):
    """Lỗi phân quyền khi Learner Lab từ chối thao tác AWS API trong W3-09."""


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def _opt(args, name, default=None):
    return getattr(args, name, default)


def is_access_denied_error(exc):
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return False
    code = response.get("Error", {}).get("Code", "")
    return code in monitoring.ACCESS_DENIED_CODES


def handle_client_error(operation, exc):
    response = getattr(exc, "response", {})
    err = response.get("Error", {}) if isinstance(response, dict) else {}
    code = err.get("Code", "Unknown")
    msg = err.get("Message", str(exc))
    if is_access_denied_error(exc):
        pass_role_note = " (blocker iam:PassRole trên LabRole)" if "passrole" in msg.lower() else ""
        print(f"W3-09 BLOCKED (Learner Lab){pass_role_note} — {operation} bị từ chối quyền: {code}: {msg}", flush=True)
        raise ImprovedAwsAccessDeniedError(f"{operation}{pass_role_note}: {code}: {msg}") from exc
    raise RuntimeError(f"Lỗi AWS API hoặc cấu hình khi gọi {operation} ({code}): {msg}") from exc


def call_aws(operation, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ClientError as exc:
        handle_client_error(operation, exc)


def call_optional(operation, fn, not_found_codes=NOT_FOUND_CODES, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        if code in not_found_codes:
            return None
        handle_client_error(operation, exc)


def list_pages(operation, client, method, field, **kwargs):
    def _fetch():
        return [
            item
            for page in client.get_paginator(method).paginate(**kwargs)
            for item in page.get(field, [])
        ]
    return call_aws(operation, _fetch)


def owned(tags):
    return all(tags.get(key) == value for key, value in BASE_TAGS.items())


def alarm_owned(tags):
    return monitoring.alarm_owned(tags)


def make_session(region, session=None):
    if session is not None:
        return session, None
    require(boto3 is not None and Config is not None, "Thiếu thư viện boto3/botocore để gọi AWS")
    return boto3.Session(region_name=region), Config(retries={"total_max_attempts": 1})


def make_client(session, config, service):
    return session.client(service, config=config) if config is not None else session.client(service)


def resource_names(prefix):
    if prefix == monitoring.PREFIX:
        dashboard = monitoring.DASHBOARD_NAME
        dlq_alarm = monitoring.DLQ_ALARM_NAME
        lambda_alarm = monitoring.LAMBDA_ERRORS_ALARM_NAME
        idempotency_table = IDEMPOTENCY_TABLE
    else:
        dashboard = f"{prefix}-monitoring"
        dlq_alarm = f"{prefix}-dlq-messages-alarm"
        lambda_alarm = f"{prefix}-lambda-errors-alarm"
        idempotency_table = f"{prefix}-idempotency"
    return {
        "prefix": prefix,
        "orders_table": f"{prefix}-orders",
        "idempotency_table": idempotency_table,
        "queue": f"{prefix}-queue",
        "dlq": f"{prefix}-dlq",
        "api_fn": f"{prefix}-api",
        "consumer_fn": f"{prefix}-consumer",
        "http_api": f"{prefix}-http-api",
        "api_log_group": f"/aws/lambda/{prefix}-api",
        "consumer_log_group": f"/aws/lambda/{prefix}-consumer",
        "dashboard": dashboard,
        "dlq_alarm": dlq_alarm,
        "lambda_alarm": lambda_alarm,
    }


def arn(region, account, service, resource):
    return f"arn:aws:{service}:{region}:{account}:{resource}"


def build_monitoring_specs(names, region, account):
    if names["prefix"] == monitoring.PREFIX:
        return (
            monitoring.build_dashboard_body(region, account),
            monitoring.build_alarm_specs(),
        )
    base_body = monitoring.build_dashboard_body(region, account)
    raw = json.dumps(base_body)
    raw = raw.replace(monitoring.CONSUMER, names["consumer_fn"])
    raw = raw.replace(monitoring.QUEUE_NAME, names["queue"])
    raw = raw.replace(monitoring.DLQ_NAME, names["dlq"])
    dashboard_body = json.loads(raw)

    alarm_specs = []
    for spec in monitoring.build_alarm_specs():
        updated = dict(spec)
        if spec["AlarmName"] == monitoring.DLQ_ALARM_NAME:
            updated["AlarmName"] = names["dlq_alarm"]
            updated["Dimensions"] = [{"Name": "QueueName", "Value": names["dlq"]}]
            updated["AlarmDescription"] = (
                f"Cảnh báo khi có ít nhất 1 message hiển thị trong DLQ ({names['dlq']}) — không SNS/AlarmActions."
            )
        else:
            updated["AlarmName"] = names["lambda_alarm"]
            updated["Dimensions"] = [{"Name": "FunctionName", "Value": names["consumer_fn"]}]
            updated["AlarmDescription"] = (
                f"Cảnh báo khi Lambda Consumer ({names['consumer_fn']}) phát sinh invocation Errors >= 1 — không SNS/AlarmActions."
            )
        alarm_specs.append(updated)
    return dashboard_body, alarm_specs


def _metric_entry_set(body):
    return {
        (ns, name, tuple(sorted(dims.items())), stat)
        for ns, name, dims, stat in monitoring.extract_dashboard_metrics(body)
    }


def dashboard_matches_specs(body, names, region, account):
    """Dashboard phải đúng ownership, region, period và đúng tập metric/dimension/statistic dự kiến."""
    require(monitoring.dashboard_has_ownership(body, account, region),
            "Dashboard thiếu ownership marker hoặc sai Account ID / Region")
    for widget in body.get("widgets", []):
        if widget.get("type") != "metric":
            continue
        props = widget.get("properties", {})
        require(props.get("region") == region, f"Dashboard widget sai region: {props.get('region')} != {region}")
        require(props.get("period") == 60, f"Dashboard widget sai period: {props.get('period')} != 60")
    actual_entries = monitoring.extract_dashboard_metrics(body)
    for _, metric_name, dims, _ in actual_entries:
        for dim_key in dims:
            require(dim_key not in monitoring.FORBIDDEN_DIMENSIONS,
                    f"Phát hiện dimension high-cardinality bị cấm ({metric_name}): {dim_key}")
    expected_body, _ = build_monitoring_specs(names, region, account)
    expected = _metric_entry_set(expected_body)
    actual = _metric_entry_set(body)
    require(actual == expected,
            f"Dashboard sai metric/dimension/statistic: thiếu={sorted(expected - actual)}, thừa={sorted(actual - expected)}")
    return True


def compute_zip_info(path, expected_sha256_b64=None):
    require(path.is_file(), f"Không tìm thấy artifact ZIP: {path}")
    data = path.read_bytes()
    require(0 < len(data) < MAX_ZIP_BYTES, f"Kích thước artifact không hợp lệ: {path} ({len(data)} bytes)")
    digest = hashlib.sha256(data).digest()
    sha_b64 = base64.b64encode(digest).decode("ascii")
    if expected_sha256_b64 is not None:
        require(sha_b64 == expected_sha256_b64,
                f"Checksum SHA256 Base64 không khớp cho {path.name}: {sha_b64} != {expected_sha256_b64}")
    return {"path": str(path), "bytes": len(data), "sha256Hex": digest.hex(), "sha256Base64": sha_b64, "data": data}


def scan_text_categories(text, allow_doc_examples=False):
    """Trả về danh sách loại secret phát hiện được; không bao giờ trả về giá trị secret."""
    categories = []
    for name, regex in SECRET_PATTERNS.items():
        for match in regex.finditer(text):
            if name == "aws-access-key-id" and allow_doc_examples and match.group(0) in DOC_EXAMPLE_KEYS:
                continue
            categories.append(name)
            break
    return categories


def _is_text_file(path):
    return path.suffix.lower() in SECRET_SCAN_TEXT_EXTS or path.name in SECRET_SCAN_TEXT_NAMES or path.name.startswith(".env")


def _git_file_list(root):
    try:
        out = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True, timeout=30, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    return [Path(root) / part for part in out.decode("utf-8", errors="ignore").split("\x00") if part]


def scan_repository_secrets(repo_root, artifacts_dir=None, require_artifacts=False):
    """Quét toàn bộ repository (file tracked + file mới + root config + .env.* + evidence text) và
    nội dung text trong ZIP deployment artifacts. INCOMPLETE nếu thiếu/không đọc được phạm vi bắt buộc."""
    root = Path(repo_root)
    incomplete = []
    missing_dirs = [rel for rel in SECRET_SCAN_REQUIRED_DIRS if not (root / rel).is_dir()]
    missing_files = [name for name in SECRET_SCAN_REQUIRED_ROOT_FILES if not (root / name).is_file()]
    if missing_dirs:
        incomplete.append(f"thiếu thư mục bắt buộc: {missing_dirs}")
    if missing_files:
        incomplete.append(f"thiếu file root bắt buộc: {missing_files}")

    files = set()
    if root.is_dir():
        for current, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in SECRET_SCAN_SKIP_DIRS]
            for filename in filenames:
                files.add(Path(current) / filename)
    git_files = _git_file_list(root) if root.is_dir() else None
    git_enumeration = "UNAVAILABLE" if git_files is None else "OK"
    for path in git_files or []:
        if path.is_file():
            files.add(path)

    hits = []
    scanned_files = 0
    for path in sorted(files):
        if not _is_text_file(path):
            continue
        rel = path.relative_to(root).as_posix() if root in path.parents or path.parent == root else str(path)
        try:
            if path.stat().st_size > MAX_TEXT_FILE_BYTES:
                incomplete.append(f"file quá lớn, không quét được: {rel}")
                continue
            text = path.read_bytes().decode("utf-8", errors="ignore")
        except OSError:
            incomplete.append(f"không đọc được: {rel}")
            continue
        scanned_files += 1
        categories = scan_text_categories(text)
        if categories:
            hits.append({"path": rel, "categories": categories})

    scanned_zips = 0
    scanned_members = 0
    artifacts_path = Path(artifacts_dir) if artifacts_dir is not None else None
    zips = sorted(artifacts_path.glob("*.zip")) if artifacts_path is not None and artifacts_path.is_dir() else []
    if require_artifacts:
        for expected in ("improved-api.zip", "improved-consumer.zip"):
            if not any(z.name == expected for z in zips):
                incomplete.append(f"thiếu artifact ZIP bắt buộc: {expected}")
    for zip_path in zips:
        try:
            with zipfile.ZipFile(zip_path) as archive:
                scanned_zips += 1
                for info in archive.infolist():
                    if info.is_dir() or Path(info.filename).suffix.lower() not in ZIP_TEXT_EXTS:
                        continue
                    label = f"{zip_path.name}!{info.filename}"
                    if info.file_size > MAX_ZIP_MEMBER_BYTES:
                        incomplete.append(f"member ZIP quá lớn, không quét được: {label}")
                        continue
                    try:
                        text = archive.read(info).decode("utf-8", errors="ignore")
                    except (OSError, zipfile.BadZipFile, RuntimeError):
                        incomplete.append(f"không đọc được member ZIP: {label}")
                        continue
                    scanned_members += 1
                    categories = scan_text_categories(text, allow_doc_examples="node_modules/" in info.filename)
                    if categories:
                        hits.append({"path": label, "categories": categories})
        except (OSError, zipfile.BadZipFile):
            incomplete.append(f"không đọc được ZIP: {zip_path.name}")

    if scanned_files == 0:
        incomplete.append("không quét được file text nào trong repository")
    if hits:
        status = "FAIL"
    elif incomplete:
        status = "INCOMPLETE"
    else:
        status = "PASS"
    return {
        "status": status,
        "scannedFiles": scanned_files,
        "scannedZips": scanned_zips,
        "scannedZipMembers": scanned_members,
        "missingRequiredDirs": missing_dirs,
        "missingRequiredFiles": missing_files,
        "incompleteReasons": incomplete,
        "gitEnumeration": git_enumeration,
        "hits": hits,
    }


def wait_until(call, predicate, label, attempts=40, interval=3, sleep_fn=time.sleep):
    for _ in range(attempts):
        result = call()
        if predicate(result):
            return result
        sleep_fn(interval)
    raise RuntimeError(f"Timeout: {label}")


AWS_PHASES = ("preflight", "security-audit", "deploy", "verify", "cleanup", "migrate-logs")
ALL_PHASES = AWS_PHASES + ("secret-scan",)
READ_ONLY_PHASES = ("preflight", "security-audit", "verify", "secret-scan")


def validate_cli_args(args):
    phase = args.phase
    if phase != "secret-scan":
        require(bool(args.account) and re.fullmatch(r"\d{12}", args.account), "Account ID không hợp lệ")
    require(re.fullmatch(r"[a-z0-9-]+", args.prefix) and len(args.prefix) <= 40, "Prefix không hợp lệ")
    if args.git_sha is not None:
        require(re.fullmatch(r"[0-9a-f]{40}", args.git_sha), "Git SHA không hợp lệ (cần đúng 40 ký tự hex)")
    for name in ("api_zip_sha256_base64", "consumer_zip_sha256_base64"):
        value = _opt(args, name)
        if value is not None:
            require(BASE64_SHA256_RE.fullmatch(value), f"--{name.replace('_', '-')} không phải SHA256 Base64 hợp lệ")
    if phase == "deploy":
        require(args.git_sha is not None, "Phase deploy yêu cầu --git-sha (40 ký tự hex)")
        if args.apply:
            require(_opt(args, "api_zip_sha256_base64") is not None, "Phase deploy --apply yêu cầu --api-zip-sha256-base64")
            require(_opt(args, "consumer_zip_sha256_base64") is not None, "Phase deploy --apply yêu cầu --consumer-zip-sha256-base64")
    if phase in ("verify", "security-audit"):
        require(_opt(args, "api_zip_sha256_base64") is not None and _opt(args, "consumer_zip_sha256_base64") is not None,
                f"Phase {phase} yêu cầu cả --api-zip-sha256-base64 và --consumer-zip-sha256-base64")
    if phase in READ_ONLY_PHASES:
        require(not args.apply, f"Phase {phase} chỉ đọc, không dùng cờ --apply")
    require(not (_opt(args, "enable_mapping") and phase != "deploy"), "--enable-mapping chỉ dùng với --phase deploy")
    require(not (_opt(args, "allow_existing_update") and phase != "deploy"), "--allow-existing-update chỉ dùng với --phase deploy")
    require(not (_opt(args, "expect_enabled") and phase != "verify"), "--expect-enabled chỉ dùng với --phase verify")
    require(not (_opt(args, "confirm_adopt_log_groups") and phase != "migrate-logs"),
            "--confirm-adopt-log-groups chỉ dùng với --phase migrate-logs")


def create_clients(args, session=None):
    validate_cli_args(args)
    sess, config = make_session(args.region, session)
    sts = make_client(sess, config, "sts")
    actual_account = call_aws("sts:GetCallerIdentity", sts.get_caller_identity)["Account"]
    require(actual_account == args.account, f"Sai AWS Account: {actual_account} != {args.account}")
    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Prefix:", args.prefix)
    print("Phase:", args.phase.upper())
    if args.git_sha:
        print("Git SHA:", args.git_sha)
    print("Apply:", bool(args.apply), flush=True)
    return {
        "ddb": make_client(sess, config, "dynamodb"),
        "sqs": make_client(sess, config, "sqs"),
        "lam": make_client(sess, config, "lambda"),
        "api": make_client(sess, config, "apigatewayv2"),
        "logs": make_client(sess, config, "logs"),
        "cw": make_client(sess, config, "cloudwatch"),
        "names": resource_names(args.prefix),
    }


def fetch_inventory(ctx, account, region):
    names = ctx["names"]
    ddb, sqs, lam, api, logs, cw = (ctx[k] for k in ("ddb", "sqs", "lam", "api", "logs", "cw"))

    def desc_table(name):
        resp = call_optional("dynamodb:DescribeTable", ddb.describe_table, TableName=name)
        return resp["Table"] if resp else None

    def get_queue_url(name):
        resp = call_optional("sqs:GetQueueUrl", sqs.get_queue_url, QueueName=name)
        return resp["QueueUrl"] if resp else None

    apis = [
        item for item in list_pages("apigatewayv2:GetApis", api, "get_apis", "Items")
        if item.get("Name") == names["http_api"]
    ]
    require(len(apis) <= 1, f"Có nhiều HTTP API cùng tên {names['http_api']}; dừng để kiểm tra thủ công")

    log_groups = {
        g["logGroupName"]: g
        for g in list_pages(
            "logs:DescribeLogGroups", logs, "describe_log_groups", "logGroups",
            logGroupNamePrefix="/aws/lambda/" + names["prefix"],
        )
        if g["logGroupName"] in (names["api_log_group"], names["consumer_log_group"])
    }

    dash_resp = call_optional(
        "cloudwatch:GetDashboard", cw.get_dashboard,
        not_found_codes=monitoring.DASHBOARD_NOT_FOUND_CODES, DashboardName=names["dashboard"],
    )
    dashboard = None
    if dash_resp is not None:
        try:
            dashboard = json.loads(dash_resp.get("DashboardBody", "{}"))
        except ValueError as exc:
            raise RuntimeError(f"DashboardBody {names['dashboard']} không phải JSON hợp lệ") from exc

    alarms = {}
    for alarm_name in (names["dlq_alarm"], names["lambda_alarm"]):
        resp = call_aws("cloudwatch:DescribeAlarms", cw.describe_alarms, AlarmNames=[alarm_name], AlarmTypes=["MetricAlarm"])
        found = resp.get("MetricAlarms", [])
        require(len(found) <= 1, f"Không xác định duy nhất Alarm {alarm_name}")
        alarms[alarm_name] = found[0] if found else None

    return {
        "orders_table": desc_table(names["orders_table"]),
        "idempotency_table": desc_table(names["idempotency_table"]),
        "queue_url": get_queue_url(names["queue"]),
        "dlq_url": get_queue_url(names["dlq"]),
        "api_fn": call_optional("lambda:GetFunction", lam.get_function, FunctionName=names["api_fn"]),
        "consumer_fn": call_optional("lambda:GetFunction", lam.get_function, FunctionName=names["consumer_fn"]),
        "http_api": apis[0] if apis else None,
        "log_groups": log_groups,
        "dashboard": dashboard,
        "alarms": alarms,
    }


def log_group_arn_of(group):
    return (group.get("logGroupArn") or group.get("arn", "")).removesuffix(":*")


def validate_existing_ownership(ctx, inv, account, region, allow_untagged_logs=True):
    """Kiểm tra ownership toàn bộ tài nguyên. Trả về danh sách log group chưa có tags (chưa adoption)."""
    names = ctx["names"]
    for key in ("orders_table", "idempotency_table"):
        table = inv[key]
        if table:
            tag_list = call_aws("dynamodb:ListTagsOfResource", ctx["ddb"].list_tags_of_resource,
                                ResourceArn=table["TableArn"]).get("Tags", [])
            require(owned({t["Key"]: t["Value"] for t in tag_list}), f"Va chạm ownership DynamoDB table {table['TableName']}")

    for key, label in (("queue_url", names["queue"]), ("dlq_url", names["dlq"])):
        url = inv[key]
        if url:
            tags = call_aws("sqs:ListQueueTags", ctx["sqs"].list_queue_tags, QueueUrl=url).get("Tags", {})
            require(owned(tags), f"Va chạm ownership SQS queue {label}")

    for key, label in (("api_fn", names["api_fn"]), ("consumer_fn", names["consumer_fn"])):
        fn = inv[key]
        if fn:
            tags = fn.get("Tags")
            if tags is None:
                tags = call_aws("lambda:ListTags", ctx["lam"].list_tags,
                                Resource=fn["Configuration"]["FunctionArn"]).get("Tags", {})
            require(owned(tags), f"Va chạm ownership Lambda {label}")

    if inv["http_api"]:
        require(owned(inv["http_api"].get("Tags", {})), f"Va chạm ownership HTTP API {names['http_api']}")

    if inv["dashboard"] is not None:
        require(monitoring.dashboard_has_ownership(inv["dashboard"], account, region),
                f"Va chạm ownership Dashboard {names['dashboard']}")

    for alarm_name, alarm in inv["alarms"].items():
        if alarm is not None:
            expected_arn = arn(region, account, "cloudwatch", f"alarm:{alarm_name}")
            require(alarm.get("AlarmArn") == expected_arn,
                    f"Va chạm hoặc sai ARN Alarm {alarm_name}: {alarm.get('AlarmArn')} != {expected_arn}")
            tag_list = call_aws("cloudwatch:ListTagsForResource", ctx["cw"].list_tags_for_resource,
                                ResourceARN=alarm["AlarmArn"]).get("Tags", [])
            require(alarm_owned({t["Key"]: t["Value"] for t in tag_list}), f"Va chạm ownership Alarm {alarm_name}")

    untagged_logs = []
    for lg_name, group in inv["log_groups"].items():
        tags = call_aws("logs:ListTagsForResource", ctx["logs"].list_tags_for_resource,
                        resourceArn=log_group_arn_of(group)).get("tags", {})
        if not owned(tags):
            if not tags and allow_untagged_logs:
                untagged_logs.append(lg_name)
            else:
                require(False, f"Va chạm ownership Log Group {lg_name}")
    return untagged_logs


# ---------------------------------------------------------------------------
# Manifest
# ---------------------------------------------------------------------------
def _empty_resource_state():
    return {
        "orders_table": False, "idempotency_table": False, "queue": False, "dlq": False,
        "api_fn": False, "consumer_fn": False, "http_api": False,
        "log_groups": [], "dashboard": False, "alarms": [], "esm_uuid": None,
    }


def _merge_state(base, extra):
    merged = _empty_resource_state()
    for source in (base or {}, extra or {}):
        for key, value in source.items():
            if key in ("log_groups", "alarms"):
                merged[key] = sorted(set(merged[key]) | set(value or []))
            elif key == "esm_uuid":
                merged[key] = value or merged[key]
            elif key in merged:
                merged[key] = bool(merged[key] or value)
    return merged


def build_manifest(args, names, status, deployed, artifacts_meta=None, failed_step=None, error_type=None,
                   created_resources=None, adopted_resources=None, extra=None):
    now_iso = datetime.now(timezone.utc).isoformat()
    manifest = {
        "task": "W3-09",
        "status": status,
        "account": args.account,
        "region": args.region,
        "prefix": names["prefix"],
        "gitSha": args.git_sha,
        "updatedAtUtc": now_iso,
        "tags": IMPROVED_TAGS,
        "deployedResources": dict(deployed),
    }
    if created_resources is not None:
        manifest["createdResources"] = dict(created_resources)
    if adopted_resources is not None:
        manifest["existingResourcesAdopted"] = dict(adopted_resources)
    if artifacts_meta:
        manifest["artifacts"] = artifacts_meta
    if extra:
        manifest.update(extra)
    if status == "COMPLETE":
        manifest["deployedAtUtc"] = now_iso
    if status == "CLEANED":
        manifest["cleanedAtUtc"] = now_iso
    if failed_step is not None:
        manifest["failedStep"] = failed_step
    if error_type is not None:
        manifest["errorType"] = error_type
    return manifest


def save_manifest(path_str, data):
    return monitoring.save_manifest(path_str, data)


def load_manifest(path_str):
    path = Path(path_str)
    require(path.is_file(), f"Không tìm thấy manifest W3-09: {path_str}")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise RuntimeError(f"Manifest không phải JSON hợp lệ: {path_str}") from exc


def load_previous_manifest(path_str, args, names):
    path = Path(path_str)
    if not path.is_file():
        return None
    manifest = load_manifest(path_str)
    require(isinstance(manifest, dict) and manifest.get("task") == "W3-09"
            and manifest.get("account") == args.account and manifest.get("region") == args.region
            and manifest.get("prefix") == names["prefix"],
            f"Manifest hiện có {path_str} không khớp task/account/region/prefix; dừng để tránh ghi đè")
    return None if manifest.get("status") == "CLEANED" else manifest


def core_snapshot(inv):
    return {
        "orders_table": inv["orders_table"] is not None,
        "idempotency_table": inv["idempotency_table"] is not None,
        "queue": inv["queue_url"] is not None,
        "dlq": inv["dlq_url"] is not None,
        "api_fn": inv["api_fn"] is not None,
        "consumer_fn": inv["consumer_fn"] is not None,
        "http_api": inv["http_api"] is not None,
    }


def classify_monitoring(inv, prev_dep):
    owned_dashboard = bool(prev_dep.get("dashboard")) and inv["dashboard"] is not None
    owned_alarms = sorted(a for a in prev_dep.get("alarms", []) if inv["alarms"].get(a) is not None)
    return {
        "ownedDashboard": owned_dashboard,
        "ownedAlarms": owned_alarms,
        "externalDashboard": inv["dashboard"] is not None and not owned_dashboard,
        "externalAlarms": sorted(a for a, v in inv["alarms"].items() if v is not None and a not in owned_alarms),
    }


# ---------------------------------------------------------------------------
# Guard trước mutation
# ---------------------------------------------------------------------------
def get_queue_counts(sqs, url):
    attrs = call_aws("sqs:GetQueueAttributes", sqs.get_queue_attributes,
                     QueueUrl=url, AttributeNames=list(QUEUE_COUNT_ATTRS))["Attributes"]
    return {key: int(attrs.get(key, "0")) for key in QUEUE_COUNT_ATTRS}


def assert_queue_stably_empty(sqs, url, label, sleep_fn=time.sleep, checks=2, interval=3):
    counts = None
    for index in range(checks):
        counts = get_queue_counts(sqs, url)
        require(not any(counts.values()),
                f"{label} chưa rỗng ({counts}); dừng — không purge, không xóa message chưa xử lý, không tự redrive")
        if index < checks - 1:
            sleep_fn(interval)
    return counts


def _is_non_negative_int(val):
    return type(val) is int and val >= 0


def _fn_is_owned(ctx, fn):
    tags = fn.get("Tags")
    if tags is None:
        tags = call_aws("lambda:ListTags", ctx["lam"].list_tags,
                        Resource=fn["Configuration"]["FunctionArn"]).get("Tags", {})
    return owned(tags)


def compute_account_concurrency(ctx, inv, names):
    """Tính reserved concurrency toàn account bằng lambda:GetAccountSettings.

    Không duyệt toàn bộ Lambda (tránh truy vấn RoleCreationFunction bị Learner Lab Pvoclabs1
    từ chối quyền). Chỉ gọi lambda:GetFunctionConcurrency trực tiếp cho API Lambda và Consumer
    Lambda thuộc project đã xác minh ownership.
    """
    lam = ctx["lam"]
    settings = call_aws("lambda:GetAccountSettings", lam.get_account_settings)
    require(isinstance(settings, dict) and isinstance(settings.get("AccountLimit"), dict),
            f"Dữ liệu lambda:GetAccountSettings không hợp lệ (thiếu AccountLimit): {settings}")
    limit = settings["AccountLimit"]
    concurrent = limit.get("ConcurrentExecutions")
    unreserved = limit.get("UnreservedConcurrentExecutions")
    require(
        _is_non_negative_int(concurrent) and _is_non_negative_int(unreserved),
        f"Dữ liệu lambda:GetAccountSettings không hợp lệ (ConcurrentExecutions={concurrent!r}, "
        f"UnreservedConcurrentExecutions={unreserved!r})",
    )
    require(
        unreserved <= concurrent,
        f"Dữ liệu lambda:GetAccountSettings không nhất quán: "
        f"UnreservedConcurrentExecutions ({unreserved}) > ConcurrentExecutions ({concurrent})",
    )
    total_reserved = concurrent - unreserved

    fn_reserved = {"api_fn": None, "consumer_fn": None}
    project_reserved = 0
    for key, label in (("api_fn", names["api_fn"]), ("consumer_fn", names["consumer_fn"])):
        fn = inv.get(key)
        if not fn:
            continue
        require(_fn_is_owned(ctx, fn),
                f"Không được gọi lambda:GetFunctionConcurrency cho Lambda chưa xác minh ownership: {label}")
        res = call_aws("lambda:GetFunctionConcurrency", lam.get_function_concurrency, FunctionName=label)
        require(isinstance(res, dict), f"Dữ liệu lambda:GetFunctionConcurrency không hợp lệ cho {label}")
        val = res.get("ReservedConcurrentExecutions")
        if val is not None:
            require(_is_non_negative_int(val),
                    f"ReservedConcurrentExecutions không hợp lệ cho {label}: {val!r}")
            project_reserved += val
        fn_reserved[key] = val

    other_reserved = total_reserved - project_reserved
    require(
        other_reserved >= 0,
        f"Dữ liệu concurrency không nhất quán: totalReserved ({total_reserved}) < projectReserved ({project_reserved})",
    )
    projected_total = other_reserved + API_CONCURRENCY + CONSUMER_CONCURRENCY
    return {
        "accountConcurrentExecutions": concurrent,
        "accountUnreservedConcurrentExecutions": unreserved,
        "totalReserved": total_reserved,
        "apiReserved": fn_reserved["api_fn"],
        "consumerReserved": fn_reserved["consumer_fn"],
        "projectReserved": project_reserved,
        "otherFunctionsReserved": other_reserved,
        "projectedTotal": projected_total,
        "limit": LAB_MAX_CONCURRENCY,
    }


def assert_pre_mutation_guards(args, ctx, inv, sleep_fn=time.sleep, phase="deploy"):
    names = ctx["names"]
    lam = ctx["lam"]
    queue_arn = arn(args.region, args.account, "sqs", names["queue"])
    consumer_arn = arn(args.region, args.account, "lambda", f"function:{names['consumer_fn']}")
    report = {"phase": phase}

    by_queue = list_pages("lambda:ListEventSourceMappings", lam, "list_event_source_mappings",
                          "EventSourceMappings", EventSourceArn=queue_arn) if inv["queue_url"] else []
    by_consumer = list_pages("lambda:ListEventSourceMappings", lam, "list_event_source_mappings",
                             "EventSourceMappings", FunctionName=names["consumer_fn"]) if inv["consumer_fn"] else []
    by_api = list_pages("lambda:ListEventSourceMappings", lam, "list_event_source_mappings",
                        "EventSourceMappings", FunctionName=names["api_fn"]) if inv["api_fn"] else []
    require(all(m["FunctionArn"] == consumer_arn for m in by_queue), "Queue có Event Source Mapping ngoài project")
    require(all(m["EventSourceArn"] == queue_arn for m in by_consumer),
            "Consumer có Event Source Mapping từ nguồn ngoài source queue của project")
    require(not by_api, "API Lambda có Event Source Mapping ngoài thiết kế")
    require(len(by_queue) <= 1 and len(by_consumer) <= 1, "Số Event Source Mapping vượt thiết kế (tối đa 1)")
    if inv["queue_url"] and inv["consumer_fn"]:
        require({m["UUID"] for m in by_queue} == {m["UUID"] for m in by_consumer},
                "Event Source Mapping theo Consumer và theo source queue không khớp nhau")
    report["mappings"] = [m["UUID"] for m in by_queue]

    if inv["dlq_url"]:
        sources = list_pages("sqs:ListDeadLetterSourceQueues", ctx["sqs"], "list_dead_letter_source_queues",
                             "queueUrls", QueueUrl=inv["dlq_url"])
        require(all(url == inv["queue_url"] for url in sources), "DLQ có source queue ngoài project")

    if phase == "deploy":
        conc = compute_account_concurrency(ctx, inv, names)
        require(
            conc["projectedTotal"] <= LAB_MAX_CONCURRENCY,
            f"Tổng reserved concurrency dự kiến sau deploy {conc['projectedTotal']} vượt giới hạn Learner Lab "
            f"{LAB_MAX_CONCURRENCY} (totalReserved={conc['totalReserved']}, projectReserved={conc['projectReserved']}, "
            f"otherReserved={conc['otherFunctionsReserved']})",
        )
        report["concurrency"] = conc
        report["reservedConcurrencyAfterDeploy"] = conc["projectedTotal"]
        if inv["queue_url"]:
            report["sourceQueue"] = assert_queue_stably_empty(ctx["sqs"], inv["queue_url"], "Source queue", sleep_fn)
        if inv["dlq_url"]:
            report["dlqInformational"] = get_queue_counts(ctx["sqs"], inv["dlq_url"])
    else:
        if inv["queue_url"]:
            report["sourceQueue"] = assert_queue_stably_empty(ctx["sqs"], inv["queue_url"], "Source queue", sleep_fn)
        if inv["dlq_url"]:
            report["dlq"] = assert_queue_stably_empty(ctx["sqs"], inv["dlq_url"], "DLQ", sleep_fn)
    return report


# ---------------------------------------------------------------------------
# Đánh giá cấu hình + bảo mật (dùng chung cho security-audit và verify)
# ---------------------------------------------------------------------------
def _expected_api_statement(st, source_arn, account):
    return (
        st.get("Effect") == "Allow"
        and st.get("Principal") == {"Service": "apigateway.amazonaws.com"}
        and st.get("Action") == "lambda:InvokeFunction"
        and st.get("Condition", {}).get("ArnLike", {}).get("AWS:SourceArn") == source_arn
        and st.get("Condition", {}).get("StringEquals", {}).get("AWS:SourceAccount") == account
    )


def evaluate_stack(args, ctx, inv, expected_mapping_state=None):
    names = ctx["names"]
    account, region = args.account, args.region
    lab_role_arn = f"arn:aws:iam::{account}:role/LabRole"
    queue_arn = arn(region, account, "sqs", names["queue"])
    dlq_arn = arn(region, account, "sqs", names["dlq"])
    findings, warnings, checks = [], [], {}
    lam = ctx["lam"]

    try:
        untagged = validate_existing_ownership(ctx, inv, account, region, allow_untagged_logs=True)
        checks["ownership"] = "PASS"
    except RuntimeError as exc:
        checks["ownership"] = "FAIL"
        findings.append(str(exc))
        untagged = []
    if untagged:
        checks["logGroupOwnership"] = "MIGRATION_PENDING"
        findings.append(f"Log groups chưa có ownership tags (MIGRATION_PENDING — chạy --phase migrate-logs): {sorted(untagged)}")
    else:
        checks["logGroupOwnership"] = "PASS"

    for key, label in (
        ("orders_table", names["orders_table"]), ("idempotency_table", names["idempotency_table"]),
        ("queue_url", names["queue"]), ("dlq_url", names["dlq"]), ("api_fn", names["api_fn"]),
        ("consumer_fn", names["consumer_fn"]), ("http_api", names["http_api"]),
    ):
        if not inv[key]:
            findings.append(f"Thiếu tài nguyên {label}")
    for lg in (names["api_log_group"], names["consumer_log_group"]):
        if lg not in inv["log_groups"]:
            findings.append(f"Thiếu CloudWatch log group {lg}")
        elif inv["log_groups"][lg].get("retentionInDays") is None:
            warnings.append(f"Log group {lg} chưa đặt retentionInDays (giữ nguyên để bảo toàn evidence lịch sử)")

    # DynamoDB
    for key, pk in (("orders_table", "orderId"), ("idempotency_table", "id")):
        table = inv[key]
        if not table:
            continue
        if not (table.get("TableStatus") == "ACTIVE"
                and table.get("KeySchema") == [{"AttributeName": pk, "KeyType": "HASH"}]
                and table.get("BillingModeSummary", {}).get("BillingMode") == "PAY_PER_REQUEST"):
            findings.append(f"Sai cấu hình bảng {table.get('TableName')}")
        sse = table.get("SSEDescription")
        if sse and (sse.get("Status") not in (None, "ENABLED", "ENABLING") or sse.get("SSEType") not in (None, "AES256", "KMS")):
            findings.append(f"Bảng {table.get('TableName')} có cấu hình encryption không hợp lệ: {sse}")
    if inv["idempotency_table"]:
        ttl = call_aws("dynamodb:DescribeTimeToLive", ctx["ddb"].describe_time_to_live,
                       TableName=names["idempotency_table"]).get("TimeToLiveDescription", {})
        if ttl.get("TimeToLiveStatus") not in ("ENABLED", "ENABLING") or ttl.get("AttributeName") != "expiration":
            findings.append(f"Bảng Idempotency {names['idempotency_table']} chưa bật TTL expiration đúng thiết kế")

    # SQS
    for key, label, retention in (("queue_url", names["queue"], QUEUE_RETENTION_SECONDS),
                                  ("dlq_url", names["dlq"], DLQ_RETENTION_SECONDS)):
        url = inv[key]
        if not url:
            continue
        attrs = call_aws("sqs:GetQueueAttributes", ctx["sqs"].get_queue_attributes,
                         QueueUrl=url, AttributeNames=["All"])["Attributes"]
        if attrs.get("SqsManagedSseEnabled") != "true" and not attrs.get("KmsMasterKeyId"):
            findings.append(f"SQS queue {label} chưa bật encryption at rest")
        if not (attrs.get("VisibilityTimeout") == str(VISIBILITY_TIMEOUT_SECONDS)
                and attrs.get("MessageRetentionPeriod") == str(retention)
                and attrs.get("FifoQueue", "false") == "false"):
            findings.append(f"Sai cấu hình SQS {label}")
        if key == "queue_url":
            policy = json.loads(attrs.get("RedrivePolicy", "{}") or "{}")
            if not (policy.get("deadLetterTargetArn") == dlq_arn and int(policy.get("maxReceiveCount", 0)) == MAX_RECEIVE_COUNT):
                findings.append("Sai RedrivePolicy của source queue")
            if attrs.get("QueueArn") != queue_arn:
                findings.append("Source queue ARN không khớp account/region/tên")
        else:
            allow = json.loads(attrs.get("RedriveAllowPolicy", "{}") or "{}")
            if not (allow.get("redrivePermission") == "byQueue" and allow.get("sourceQueueArns") == [queue_arn]):
                findings.append("Sai RedriveAllowPolicy của DLQ")

    # Lambda
    expected_hashes = {"api_fn": _opt(args, "api_zip_sha256_base64"), "consumer_fn": _opt(args, "consumer_zip_sha256_base64")}
    conc = compute_account_concurrency(ctx, inv, names)
    reserved_by_key = {"api_fn": conc["apiReserved"], "consumer_fn": conc["consumerReserved"]}
    for key, label, expected_conc in (("api_fn", names["api_fn"], API_CONCURRENCY),
                                      ("consumer_fn", names["consumer_fn"], CONSUMER_CONCURRENCY)):
        fn = inv[key]
        if not fn:
            continue
        cfg = fn["Configuration"]
        if cfg.get("Role") != lab_role_arn:
            findings.append(f"Lambda {label} không dùng LabRole: {cfg.get('Role')}")
        if not (cfg.get("Runtime") == RUNTIME and cfg.get("Handler") == HANDLER and cfg.get("Timeout") == TIMEOUT_SECONDS
                and cfg.get("State") == "Active" and cfg.get("LastUpdateStatus", "Successful") == "Successful"):
            findings.append(f"Sai cấu hình Lambda {label} (runtime/handler/timeout/state)")
        if expected_hashes[key] is None:
            findings.append(f"Không thể xác minh CodeSha256 của {label}: thiếu checksum artifact")
        elif cfg.get("CodeSha256") != expected_hashes[key]:
            findings.append(f"CodeSha256 của {label} không khớp artifact: {cfg.get('CodeSha256')} != {expected_hashes[key]}")
        if call_optional("lambda:GetFunctionUrlConfig", lam.get_function_url_config, FunctionName=label) is not None:
            findings.append(f"Lambda {label} đang bật Function URL ngoài thiết kế")
        reserved = reserved_by_key[key]
        if reserved != expected_conc:
            findings.append(f"Lambda {label} reserved concurrency {reserved} != {expected_conc}")
    checks["concurrency"] = conc
    if conc["totalReserved"] > LAB_MAX_CONCURRENCY:
        findings.append(f"Tổng reserved concurrency hiện tại {conc['totalReserved']} vượt giới hạn Learner Lab {LAB_MAX_CONCURRENCY}")
    if conc["projectedTotal"] > LAB_MAX_CONCURRENCY:
        findings.append(
            f"Tổng reserved concurrency dự kiến {conc['projectedTotal']} "
            f"(otherReserved={conc['otherFunctionsReserved']} + {API_CONCURRENCY} + {CONSUMER_CONCURRENCY}) "
            f"vượt giới hạn Learner Lab {LAB_MAX_CONCURRENCY}"
        )

    queue_url = inv["queue_url"]
    if inv["api_fn"]:
        env = inv["api_fn"]["Configuration"].get("Environment", {}).get("Variables", {})
        if env.get("ORDERS_TABLE_NAME") != names["orders_table"] or env.get("ORDERS_QUEUE_URL") != queue_url:
            findings.append("API Lambda cấu hình sai ORDERS_TABLE_NAME hoặc ORDERS_QUEUE_URL")
    if inv["consumer_fn"]:
        env = inv["consumer_fn"]["Configuration"].get("Environment", {}).get("Variables", {})
        if env.get("ORDERS_TABLE_NAME") != names["orders_table"] or env.get("IDEMPOTENCY_TABLE_NAME") != names["idempotency_table"]:
            findings.append("Consumer cấu hình sai ORDERS_TABLE_NAME hoặc IDEMPOTENCY_TABLE_NAME")
        if env.get("ORDER_TEST_FAULT_MODE", "off") != "off" or env.get("ORDER_TEST_FAULT_ORDER_ID"):
            findings.append("Fault injection của Consumer chưa được tắt (ORDER_TEST_FAULT_MODE != off hoặc còn ORDER_TEST_FAULT_ORDER_ID)")
        consumer_policy = call_optional("lambda:GetPolicy", lam.get_policy, FunctionName=names["consumer_fn"])
        if consumer_policy and json.loads(consumer_policy["Policy"]).get("Statement"):
            findings.append("Consumer có resource policy cho phép invoke ngoài thiết kế")

    # Event Source Mapping
    if inv["consumer_fn"]:
        mappings = list_pages("lambda:ListEventSourceMappings", lam, "list_event_source_mappings",
                              "EventSourceMappings", FunctionName=names["consumer_fn"])
        if len(mappings) != 1:
            findings.append(f"Consumer có {len(mappings)} Event Source Mapping (kỳ vọng 1)")
        else:
            m = mappings[0]
            consumer_arn = inv["consumer_fn"]["Configuration"]["FunctionArn"]
            if m.get("EventSourceArn") != queue_arn or m.get("FunctionArn") != consumer_arn:
                findings.append("Event Source Mapping không trỏ đúng source queue/Consumer của project")
            if m.get("ScalingConfig", {}).get("MaximumConcurrency") != ESM_MAX_CONCURRENCY:
                findings.append(f"ESM MaximumConcurrency {m.get('ScalingConfig', {}).get('MaximumConcurrency')} != {ESM_MAX_CONCURRENCY}")
            if "ReportBatchItemFailures" not in (m.get("FunctionResponseTypes") or []):
                findings.append("ESM chưa bật ReportBatchItemFailures")
            if m.get("BatchSize") != BATCH_SIZE or m.get("MaximumBatchingWindowInSeconds") != BATCH_WINDOW_SECONDS:
                findings.append("ESM BatchSize hoặc MaximumBatchingWindowInSeconds không khớp cấu hình đã nghiệm thu")
            if expected_mapping_state is not None and m.get("State") != expected_mapping_state:
                findings.append(f"ESM State {m.get('State')} != {expected_mapping_state}")

    # HTTP API
    if inv["http_api"]:
        api_obj = inv["http_api"]
        api_id = api_obj["ApiId"]
        endpoint = api_obj.get("ApiEndpoint", "")
        if not endpoint.startswith("https://"):
            findings.append(f"HTTP API endpoint không dùng TLS HTTPS: {endpoint}")
        routes = list_pages("apigatewayv2:GetRoutes", ctx["api"], "get_routes", "Items", ApiId=api_id)
        integrations = list_pages("apigatewayv2:GetIntegrations", ctx["api"], "get_integrations", "Items", ApiId=api_id)
        if {r["RouteKey"] for r in routes} != set(ROUTES) or len(routes) != len(ROUTES):
            findings.append(f"HTTP API routes không khớp {sorted(ROUTES)}: {sorted(r['RouteKey'] for r in routes)}")
        bad_auth = [r["RouteKey"] for r in routes if r.get("AuthorizationType") != "AWS_IAM"]
        if bad_auth:
            findings.append(f"HTTP API routes chưa bật AWS_IAM: {bad_auth}")
        api_fn_arn = arn(region, account, "lambda", f"function:{names['api_fn']}")
        good_integrations = [i for i in integrations if i.get("IntegrationType") == "AWS_PROXY"
                             and i.get("IntegrationUri") == api_fn_arn and i.get("PayloadFormatVersion") == "2.0"]
        if len(integrations) != 1 or len(good_integrations) != 1:
            findings.append("HTTP API phải có đúng 1 integration AWS_PROXY 2.0 trỏ tới API Lambda của project")
        elif any(r.get("Target") != "integrations/" + good_integrations[0]["IntegrationId"] for r in routes):
            findings.append("Có route không trỏ tới integration API Lambda của project")
        stage = call_aws("apigatewayv2:GetStage", ctx["api"].get_stage, ApiId=api_id, StageName="$default")
        default_settings = stage.get("DefaultRouteSettings", {})
        burst, rate = default_settings.get("ThrottlingBurstLimit"), default_settings.get("ThrottlingRateLimit")
        if burst is None or rate is None:
            throttling_status = "AWS_DEFAULT_ONLY"
            findings.append("Stage $default chưa cấu hình explicit throttling (đang dùng mặc định AWS)")
        elif burst != STAGE_THROTTLE_BURST or float(rate) != STAGE_THROTTLE_RATE:
            throttling_status = "MISMATCH"
            findings.append(f"Stage throttling {burst}/{rate} != {STAGE_THROTTLE_BURST}/{STAGE_THROTTLE_RATE}")
        else:
            throttling_status = "EXPLICIT_CONFIGURED"
        for route_key, settings in (stage.get("RouteSettings") or {}).items():
            r_burst, r_rate = settings.get("ThrottlingBurstLimit"), settings.get("ThrottlingRateLimit")
            if (r_burst is not None and r_burst > STAGE_THROTTLE_BURST) or (r_rate is not None and float(r_rate) > STAGE_THROTTLE_RATE):
                findings.append(f"Route override {route_key} vượt giới hạn throttling {STAGE_THROTTLE_BURST}/{STAGE_THROTTLE_RATE}")
        if not stage.get("AutoDeploy"):
            findings.append("Stage $default chưa bật AutoDeploy")
        checks["apiGateway"] = {
            "tls": endpoint.startswith("https://"), "burst": burst, "rate": rate,
            "routeOverrides": sorted((stage.get("RouteSettings") or {}).keys()),
            "throttlingConfigStatus": throttling_status,
            "liveThrottling429Test": "NOT_RUN",
        }

        if inv["api_fn"]:
            policy_resp = call_optional("lambda:GetPolicy", lam.get_policy, FunctionName=names["api_fn"])
            statements = json.loads(policy_resp["Policy"]).get("Statement", []) if policy_resp else []
            source_arn = arn(region, account, "execute-api", f"{api_id}/$default/*/*")
            valid = [s for s in statements if _expected_api_statement(s, source_arn, account)]
            extra = [s.get("Sid") or "?" for s in statements if not _expected_api_statement(s, source_arn, account)]
            if len(valid) != 1:
                findings.append(f"Lambda {names['api_fn']} phải có đúng 1 invoke permission chặt chẽ cho API Gateway (thấy {len(valid)})")
            if extra:
                findings.append(f"Lambda {names['api_fn']} có invocation permission ngoài thiết kế: {extra}")

    # Dashboard & Alarms
    dashboard_body, alarm_specs = build_monitoring_specs(names, region, account)
    if inv["dashboard"] is None:
        findings.append(f"Thiếu Dashboard {names['dashboard']}")
    else:
        try:
            dashboard_matches_specs(inv["dashboard"], names, region, account)
        except RuntimeError as exc:
            findings.append(f"Dashboard sai cấu hình: {exc}")
    for spec in alarm_specs:
        alarm = inv["alarms"].get(spec["AlarmName"])
        if alarm is None:
            findings.append(f"Thiếu Alarm {spec['AlarmName']}")
            continue
        tag_list = call_aws("cloudwatch:ListTagsForResource", ctx["cw"].list_tags_for_resource,
                            ResourceARN=alarm["AlarmArn"]).get("Tags", [])
        try:
            monitoring.validate_alarm_config(alarm, spec, {t["Key"]: t["Value"] for t in tag_list})
        except RuntimeError as exc:
            findings.append(f"Alarm sai cấu hình: {exc}")
    return findings, warnings, checks, conc["totalReserved"]


def run_preflight(args, ctx, sleep_fn=time.sleep):
    names = ctx["names"]
    inv = fetch_inventory(ctx, args.account, args.region)
    untagged_logs = validate_existing_ownership(ctx, inv, args.account, args.region, allow_untagged_logs=True)
    artifacts_dir = Path(args.artifacts)
    artifact_summary = {}
    for variant, expected in (("api", _opt(args, "api_zip_sha256_base64")), ("consumer", _opt(args, "consumer_zip_sha256_base64"))):
        zip_path = artifacts_dir / f"improved-{variant}.zip"
        if zip_path.is_file() or expected is not None:
            meta = compute_zip_info(zip_path, expected)
            artifact_summary[variant] = {"path": meta["path"], "bytes": meta["bytes"], "sha256Base64": meta["sha256Base64"]}
    guards = assert_pre_mutation_guards(args, ctx, inv, sleep_fn=sleep_fn, phase="deploy")
    summary = {**core_snapshot(inv), "log_groups": sorted(inv["log_groups"]),
               "dashboard": inv["dashboard"] is not None,
               "alarms": sorted(n for n, v in inv["alarms"].items() if v is not None)}
    print("Existing resources:", json.dumps(summary))
    print("Untagged legacy log groups (cần migrate-logs):", json.dumps(sorted(untagged_logs)))
    print("Artifacts verified:", json.dumps(artifact_summary))
    print("Guards:", json.dumps(guards))
    print("W3-09 PREFLIGHT PASS — chỉ đọc, không va chạm tài nguyên lạ")
    return summary


def run_security_audit(args, ctx):
    inv = fetch_inventory(ctx, args.account, args.region)
    findings, warnings, checks, total_reserved = evaluate_stack(args, ctx, inv, expected_mapping_state=None)
    secret_scan = scan_repository_secrets(args.repo_root, args.artifacts, require_artifacts=True)
    checks["secretScan"] = {k: secret_scan[k] for k in (
        "status", "scannedFiles", "scannedZips", "scannedZipMembers", "missingRequiredDirs",
        "missingRequiredFiles", "incompleteReasons", "gitEnumeration")}
    if secret_scan["status"] == "FAIL":
        findings.append(f"Phát hiện dấu hiệu secret (không in giá trị): {secret_scan['hits']}")
    elif secret_scan["status"] == "INCOMPLETE":
        findings.append(f"Secret scan INCOMPLETE (không được báo PASS): {secret_scan['incompleteReasons']}")
    lab_role_arn = f"arn:aws:iam::{args.account}:role/LabRole"
    report = {
        "checks": checks,
        "totalReservedConcurrency": total_reserved,
        "labMaxConcurrency": LAB_MAX_CONCURRENCY,
        "findings": findings,
        "warnings": warnings,
        "secretScan": secret_scan,
        "secretScanHits": secret_scan["hits"],
        "iamPassRoleRequirement": (
            f"Tạo/cập nhật Lambda cần quyền iam:PassRole cho {lab_role_arn}; script không tạo/sửa IAM "
            "user/role/policy và chỉ xác minh thực tế khi chạy phase deploy."
        ),
        "labRoleLeastPrivilegeLimitation": (
            "AWS Learner Lab chỉ cho phép sử dụng LabRole dùng chung và cấm tạo/sửa IAM user/role/policy. "
            "Do đó API Lambda và Consumer Lambda không thể tách hai execution role least-privilege riêng biệt "
            "cho từng bảng/queue; rủi ro được giảm thiểu bằng xác thực AWS_IAM trên HTTP API, chặn Function URL, "
            "validate input/config, conditional write và giới hạn concurrency."
        ),
        "liveThrottling429Test": "NOT_RUN",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    require(not findings, f"W3-09 SECURITY AUDIT FAIL — phát hiện {len(findings)} lỗi bảo mật/cấu hình")
    print("W3-09 SECURITY AUDIT PASS — chỉ đọc; kiểm tra cấu hình throttling PASS, live 429 test NOT_RUN")
    return report


def run_secret_scan(args):
    result = scan_repository_secrets(args.repo_root, args.artifacts, require_artifacts=bool(_opt(args, "require_artifacts")))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    require(result["status"] == "PASS", f"W3-09 SECRET SCAN {result['status']} — không được coi là PASS")
    print("W3-09 SECRET SCAN PASS")
    return result


def run_verify(args, ctx):
    inv = fetch_inventory(ctx, args.account, args.region)
    expected_state = "Enabled" if _opt(args, "expect_enabled") else "Disabled"
    findings, warnings, checks, total = evaluate_stack(args, ctx, inv, expected_mapping_state=expected_state)
    print(json.dumps({"checks": checks, "warnings": warnings, "findings": findings}, ensure_ascii=False))
    require(not findings, f"W3-09 VERIFY FAIL — {len(findings)} lỗi: {findings}")
    print("W3-09 VERIFY PASS — Improved stack đúng cấu hình đã nghiệm thu (live 429 test: NOT_RUN)")


# ---------------------------------------------------------------------------
# Migration log groups W2 -> ownership tags (chỉ adoption, không đổi retention, không xóa)
# ---------------------------------------------------------------------------
def plan_log_group_migration(args, ctx, inv):
    names = ctx["names"]
    entries = []
    for lg_name, fn_key, fn_name in ((names["api_log_group"], "api_fn", names["api_fn"]),
                                      (names["consumer_log_group"], "consumer_fn", names["consumer_fn"])):
        expected_arn = arn(args.region, args.account, "logs", f"log-group:{lg_name}")
        entry = {"logGroupName": lg_name, "expectedArn": expected_arn, "reasons": []}
        group = inv["log_groups"].get(lg_name)
        if group is None:
            entry["decision"] = "ABSENT"
            entries.append(entry)
            continue
        entry.update({
            "liveArn": log_group_arn_of(group), "creationTime": group.get("creationTime"),
            "storedBytes": group.get("storedBytes"), "retentionInDays": group.get("retentionInDays"),
        })
        if entry["liveArn"] != expected_arn:
            entry["reasons"].append("ARN log group không khớp account/region/tên")
        tags = call_aws("logs:ListTagsForResource", ctx["logs"].list_tags_for_resource,
                        resourceArn=expected_arn).get("tags", {})
        entry["currentTagKeys"] = sorted(tags)
        fn = inv[fn_key]
        if fn is None:
            entry["reasons"].append("Lambda liên kết không tồn tại")
        else:
            cfg = fn["Configuration"]
            if cfg.get("FunctionArn") != arn(args.region, args.account, "lambda", f"function:{fn_name}"):
                entry["reasons"].append("ARN Lambda liên kết không khớp account/region/tên")
            fn_tags = fn.get("Tags")
            if fn_tags is None:
                fn_tags = call_aws("lambda:ListTags", ctx["lam"].list_tags, Resource=cfg["FunctionArn"]).get("Tags", {})
            if not owned(fn_tags):
                entry["reasons"].append("Lambda liên kết không thuộc ownership project")
            if cfg.get("LoggingConfig", {}).get("LogGroup", lg_name) != lg_name:
                entry["reasons"].append("Lambda không ghi log vào log group này")
        if tags and not owned(tags):
            entry["reasons"].append("Log group đã có tags nhưng không thuộc ownership project")
        if entry["reasons"]:
            entry["decision"] = "BLOCKED"
        else:
            entry["decision"] = "ALREADY_OWNED" if owned(tags) else "ADOPTABLE"
        entries.append(entry)
    return entries


def _snapshot_identity(entry):
    return {k: entry.get(k) for k in ("logGroupName", "expectedArn", "liveArn", "creationTime")}


def run_migrate_logs(args, ctx):
    names = ctx["names"]
    try:
        inv = fetch_inventory(ctx, args.account, args.region)
        entries = plan_log_group_migration(args, ctx, inv)
    except ImprovedAwsAccessDeniedError:
        print("W3-09 MIGRATE-LOGS BLOCKED — giữ nguyên log groups, chưa thay đổi gì (AccessDenied).", flush=True)
        raise
    snapshot = {
        "task": "W3-09", "kind": "log-group-migration-snapshot", "account": args.account, "region": args.region,
        "prefix": names["prefix"], "createdAtUtc": datetime.now(timezone.utc).isoformat(), "entries": entries,
    }
    print("MIGRATION PLAN (không đổi retention, không xóa):", json.dumps(entries, indent=2))
    blocked = [e for e in entries if e["decision"] == "BLOCKED"]
    snapshot_path = _opt(args, "migration_snapshot")
    if not args.apply:
        if snapshot_path:
            save_manifest(snapshot_path, snapshot)
            print("Đã lưu snapshot (chưa thay đổi AWS):", snapshot_path)
        print("W3-09 MIGRATE-LOGS DRY-RUN — chưa thay đổi AWS" + (" (có mục BLOCKED, log groups được giữ nguyên)" if blocked else ""))
        return entries

    require(not blocked, f"BLOCKED — không xác minh được ownership, giữ nguyên log groups: {[e['logGroupName'] for e in blocked]}")
    require(_opt(args, "confirm_adopt_log_groups"), "Adoption yêu cầu --confirm-adopt-log-groups")
    require(bool((args.evidence_saved_ref or "").strip()),
            "Adoption yêu cầu --evidence-saved-ref (xác nhận đã bảo toàn evidence lịch sử trước khi adoption)")
    require(bool(snapshot_path) and Path(snapshot_path).is_file(),
            "Adoption yêu cầu --migration-snapshot là file snapshot đã được sinh viên duyệt từ lần chạy chỉ đọc")
    approved = load_manifest(snapshot_path)
    require(approved.get("kind") == "log-group-migration-snapshot" and approved.get("account") == args.account
            and approved.get("region") == args.region and approved.get("prefix") == names["prefix"],
            "Snapshot không khớp account/region/prefix")
    approved_identity = [_snapshot_identity(e) for e in approved.get("entries", [])]
    current_identity = [_snapshot_identity(e) for e in entries]
    require(approved_identity == current_identity, "Trạng thái log groups hiện tại khác snapshot đã duyệt; dừng, 0 mutation")

    adopted = []
    try:
        for entry in entries:
            if entry["decision"] != "ADOPTABLE":
                continue
            call_aws("logs:TagResource", ctx["logs"].tag_resource, resourceArn=entry["expectedArn"], tags=dict(ADOPTION_TAGS))
            adopted.append(entry["logGroupName"])
        for name in adopted:
            tags = call_aws("logs:ListTagsForResource", ctx["logs"].list_tags_for_resource,
                            resourceArn=arn(args.region, args.account, "logs", f"log-group:{name}")).get("tags", {})
            require(owned(tags), f"Adoption {name} chưa có ownership tags sau khi gắn")
    except Exception:
        save_manifest(_opt(args, "migration_record") or ".w3-09-log-migration.json", {
            **snapshot, "status": "PARTIAL", "adopted": adopted, "evidenceSavedRef": args.evidence_saved_ref})
        raise
    record_path = save_manifest(_opt(args, "migration_record") or ".w3-09-log-migration.json", {
        **snapshot, "status": "ADOPTED", "adopted": adopted, "evidenceSavedRef": args.evidence_saved_ref})
    print("Saved migration record:", record_path)
    print("W3-09 MIGRATE-LOGS PASS — chỉ gắn ownership tags; retention và dữ liệu log giữ nguyên")
    return entries


# ---------------------------------------------------------------------------
# Deploy
# ---------------------------------------------------------------------------
def run_deploy(args, ctx, sleep_fn=time.sleep):
    names = ctx["names"]
    inv = fetch_inventory(ctx, args.account, args.region)
    untagged_logs = validate_existing_ownership(ctx, inv, args.account, args.region, allow_untagged_logs=True)
    prev = load_previous_manifest(args.manifest, args, names)
    prev_dep = (prev or {}).get("deployedResources", {})
    artifacts_dir = Path(args.artifacts)
    api_pkg = compute_zip_info(artifacts_dir / "improved-api.zip", _opt(args, "api_zip_sha256_base64"))
    consumer_pkg = compute_zip_info(artifacts_dir / "improved-consumer.zip", _opt(args, "consumer_zip_sha256_base64"))
    artifacts_meta = {
        "api": {k: api_pkg[k] for k in ("bytes", "sha256Hex", "sha256Base64")},
        "consumer": {k: consumer_pkg[k] for k in ("bytes", "sha256Hex", "sha256Base64")},
    }
    dashboard_body, alarm_specs = build_monitoring_specs(names, args.region, args.account)
    dashboard_matches_specs(dashboard_body, names, args.region, args.account)

    mon = classify_monitoring(inv, prev_dep)
    if mon["externalDashboard"] or mon["externalAlarms"]:
        require(_opt(args, "monitoring_manifest"),
                "Phát hiện Dashboard/Alarms do W3-08 quản lý; cần --monitoring-manifest để đồng bộ phạm vi (W3-09 không nhận ownership)")
        validate_w308_monitoring_manifest(args.monitoring_manifest, args, names)
        if mon["externalDashboard"]:
            dashboard_matches_specs(inv["dashboard"], names, args.region, args.account)
        for spec in alarm_specs:
            if spec["AlarmName"] in mon["externalAlarms"]:
                tag_list = call_aws("cloudwatch:ListTagsForResource", ctx["cw"].list_tags_for_resource,
                                    ResourceARN=inv["alarms"][spec["AlarmName"]]["AlarmArn"]).get("Tags", [])
                monitoring.validate_alarm_config(inv["alarms"][spec["AlarmName"]], spec, {t["Key"]: t["Value"] for t in tag_list})

    guards = assert_pre_mutation_guards(args, ctx, inv, sleep_fn=sleep_fn, phase="deploy")
    existing_core = core_snapshot(inv)
    has_existing = any(existing_core.values())
    plan = {
        "core": {k: ("update/verify" if v else "create") for k, v in existing_core.items()},
        "logGroups": {lg: ("giữ nguyên (chưa adoption)" if lg in untagged_logs
                           else ("giữ nguyên retention" if lg in inv["log_groups"] else "create"))
                      for lg in (names["api_log_group"], names["consumer_log_group"])},
        "monitoring": {
            "dashboard": "W3-08 quản lý (giữ nguyên)" if mon["externalDashboard"]
            else ("update" if mon["ownedDashboard"] else "create"),
            "alarms": {spec["AlarmName"]: ("W3-08 quản lý (giữ nguyên)" if spec["AlarmName"] in mon["externalAlarms"]
                                           else ("update" if spec["AlarmName"] in mon["ownedAlarms"] else "create"))
                       for spec in alarm_specs},
        },
        "enableMapping": bool(_opt(args, "enable_mapping")),
        "allowExistingUpdate": bool(_opt(args, "allow_existing_update")),
        "hasExistingResources": has_existing,
        "unownedLogGroupsPreserved": sorted(untagged_logs),
        "guards": guards,
        "artifacts": artifacts_meta,
    }
    if not args.apply:
        print("DEPLOY DRY-RUN PLAN:", json.dumps(plan))
        print("W3-09 DEPLOY DRY-RUN — chưa thay đổi AWS (cần --apply)")
        return plan

    if has_existing and not _opt(args, "allow_existing_update"):
        raise RuntimeError(
            "Phát hiện tài nguyên W2/W3 đã tồn tại cùng tên; dừng deploy (0 mutation) để tránh ghi đè/xóa ngoài ý muốn: "
            f"{json.dumps(existing_core)}. Chọn 1 trong 2 phương án an toàn: "
            "(1) --allow-existing-update để cập nhật tại chỗ (giữ dữ liệu bảng DynamoDB và evidence lịch sử), hoặc "
            "(2) dùng --prefix mới (cần còn dung lượng concurrency Lab) / lưu evidence rồi chạy cleanup --apply "
            "--confirm-data-destruction --evidence-saved-ref <PATH> trước khi tái triển khai sạch."
        )

    owned_logs = sorted(lg for lg in inv["log_groups"] if lg not in untagged_logs)
    deployed = _merge_state(_empty_resource_state(), {
        **existing_core, "log_groups": owned_logs, "dashboard": mon["ownedDashboard"], "alarms": mon["ownedAlarms"],
        "esm_uuid": prev_dep.get("esm_uuid"),
    })
    created = _merge_state(_empty_resource_state(), (prev or {}).get("createdResources"))
    adopted = {**existing_core, "log_groups": owned_logs}
    extra = {
        "preservedUnownedLogGroups": sorted(untagged_logs),
        "externalMonitoring": {"dashboard": mon["externalDashboard"], "alarms": mon["externalAlarms"],
                               "managedBy": "W3-08" if (mon["externalDashboard"] or mon["externalAlarms"]) else None},
        "apiZipSha256Base64": api_pkg["sha256Base64"],
        "consumerZipSha256Base64": consumer_pkg["sha256Base64"],
    }
    state = {"step": "init"}
    ddb, sqs, lam, api, logs, cw = (ctx[k] for k in ("ddb", "sqs", "lam", "api", "logs", "cw"))
    lab_role_arn = f"arn:aws:iam::{args.account}:role/LabRole"
    tag_list = [{"Key": k, "Value": v} for k, v in IMPROVED_TAGS.items()]
    alarm_tags_payload = [{"Key": k, "Value": v} for k, v in ALARM_TAGS.items()]

    def checkpoint(status="IN_PROGRESS", **kwargs):
        save_manifest(args.manifest, build_manifest(
            args, names, status, deployed, artifacts_meta, created_resources=created,
            adopted_resources=adopted, extra=extra, **kwargs))

    def mark_created(key):
        deployed[key] = True
        created[key] = True
        checkpoint()

    try:
        pre_inventory = {
            **core_snapshot(inv),
            "log_groups": sorted(inv["log_groups"]),
            "dashboard": inv["dashboard"] is not None,
            "alarms": sorted(n for n, v in inv["alarms"].items() if v is not None),
            "accountConcurrency": guards.get("concurrency"),
        }
        print("Pre-deploy inventory:", json.dumps(pre_inventory), flush=True)
        checkpoint()  # manifest atomic trước mutation đầu tiên

        for key, table_name, pk in (("orders_table", names["orders_table"], "orderId"),
                                    ("idempotency_table", names["idempotency_table"], "id")):
            state["step"] = f"dynamodb:{table_name}"
            if not inv[key]:
                call_aws("dynamodb:CreateTable", ddb.create_table, TableName=table_name, BillingMode="PAY_PER_REQUEST",
                         AttributeDefinitions=[{"AttributeName": pk, "AttributeType": "S"}],
                         KeySchema=[{"AttributeName": pk, "KeyType": "HASH"}], Tags=tag_list)
                mark_created(key)  # checkpoint ngay sau API tạo, trước waiter
                call_aws("dynamodb:WaitTableExists", lambda: ddb.get_waiter("table_exists").wait(TableName=table_name))
        ttl_desc = call_aws("dynamodb:DescribeTimeToLive", ddb.describe_time_to_live,
                            TableName=names["idempotency_table"]).get("TimeToLiveDescription", {})
        if ttl_desc.get("TimeToLiveStatus") not in ("ENABLED", "ENABLING"):
            call_aws("dynamodb:UpdateTimeToLive", ddb.update_time_to_live, TableName=names["idempotency_table"],
                     TimeToLiveSpecification={"Enabled": True, "AttributeName": "expiration"})

        base_sqs_attrs = {"VisibilityTimeout": str(VISIBILITY_TIMEOUT_SECONDS), "DelaySeconds": "0",
                          "ReceiveMessageWaitTimeSeconds": "20", "SqsManagedSseEnabled": "true"}
        dlq_arn = arn(args.region, args.account, "sqs", names["dlq"])
        queue_arn = arn(args.region, args.account, "sqs", names["queue"])
        state["step"] = f"sqs:{names['dlq']}"
        dlq_url = inv["dlq_url"]
        if not dlq_url:
            dlq_url = call_aws("sqs:CreateQueue", sqs.create_queue, QueueName=names["dlq"],
                               Attributes={**base_sqs_attrs, "MessageRetentionPeriod": str(DLQ_RETENTION_SECONDS)},
                               tags=IMPROVED_TAGS)["QueueUrl"]
            mark_created("dlq")
        state["step"] = f"sqs:{names['queue']}"
        queue_url = inv["queue_url"]
        if not queue_url:
            queue_url = call_aws("sqs:CreateQueue", sqs.create_queue, QueueName=names["queue"],
                                 Attributes={**base_sqs_attrs, "MessageRetentionPeriod": str(QUEUE_RETENTION_SECONDS),
                                             "RedrivePolicy": json.dumps({"deadLetterTargetArn": dlq_arn,
                                                                          "maxReceiveCount": str(MAX_RECEIVE_COUNT)})},
                                 tags=IMPROVED_TAGS)["QueueUrl"]
            mark_created("queue")
        allow_policy = json.dumps({"redrivePermission": "byQueue", "sourceQueueArns": [queue_arn]})
        current_allow = call_aws("sqs:GetQueueAttributes", sqs.get_queue_attributes, QueueUrl=dlq_url,
                                 AttributeNames=["RedriveAllowPolicy"]).get("Attributes", {}).get("RedriveAllowPolicy")
        if not current_allow or json.loads(current_allow) != json.loads(allow_policy):
            call_aws("sqs:SetQueueAttributes", sqs.set_queue_attributes, QueueUrl=dlq_url,
                     Attributes={"RedriveAllowPolicy": allow_policy})

        # Log groups: chỉ tạo mới + đặt retention cho log group mới; không đổi retention/không chạm log group chưa adoption.
        for lg_name in (names["api_log_group"], names["consumer_log_group"]):
            state["step"] = f"log_group:{lg_name}"
            if lg_name not in inv["log_groups"]:
                call_aws("logs:CreateLogGroup", logs.create_log_group, logGroupName=lg_name, tags=IMPROVED_TAGS)
                deployed["log_groups"] = sorted(set(deployed["log_groups"]) | {lg_name})
                created["log_groups"] = sorted(set(created["log_groups"]) | {lg_name})
                checkpoint()
                call_aws("logs:PutRetentionPolicy", logs.put_retention_policy, logGroupName=lg_name,
                         retentionInDays=LOG_RETENTION_DAYS)

        existing_mappings = []
        if inv["consumer_fn"]:
            existing_mappings = list_pages("lambda:ListEventSourceMappings", lam, "list_event_source_mappings",
                                           "EventSourceMappings", FunctionName=names["consumer_fn"])
            if existing_mappings and existing_mappings[0]["State"] != "Disabled":
                uid = existing_mappings[0]["UUID"]
                call_aws("lambda:UpdateEventSourceMapping", lam.update_event_source_mapping, UUID=uid, Enabled=False)
                wait_until(lambda: call_aws("lambda:GetEventSourceMapping", lam.get_event_source_mapping, UUID=uid),
                           lambda m: m["State"] == "Disabled", "disable mapping", sleep_fn=sleep_fn)

        fn_specs = (
            ("api_fn", names["api_fn"], api_pkg, API_CONCURRENCY,
             {"ORDERS_TABLE_NAME": names["orders_table"], "ORDERS_QUEUE_URL": queue_url}),
            ("consumer_fn", names["consumer_fn"], consumer_pkg, CONSUMER_CONCURRENCY,
             {"ORDERS_TABLE_NAME": names["orders_table"], "IDEMPOTENCY_TABLE_NAME": names["idempotency_table"],
              "POWERTOOLS_LOG_LEVEL": "INFO", "POWERTOOLS_SERVICE_NAME": monitoring.METRICS_SERVICE_NAME,
              "ORDER_TEST_FAULT_MODE": "off"}),
        )
        for dep_key, fn_name, pkg, concurrency, env_vars in fn_specs:
            state["step"] = f"lambda:{fn_name}"
            if not inv[dep_key]:
                resp = call_aws("lambda:CreateFunction", lam.create_function, FunctionName=fn_name, Runtime=RUNTIME,
                                Role=lab_role_arn, Handler=HANDLER, Code={"ZipFile": pkg["data"]}, Timeout=TIMEOUT_SECONDS,
                                MemorySize=MEMORY_SIZE_MB, Architectures=["x86_64"],
                                Environment={"Variables": env_vars}, Tags=IMPROVED_TAGS)
                mark_created(dep_key)
                call_aws("lambda:WaitFunctionActive", lambda: lam.get_waiter("function_active_v2").wait(FunctionName=fn_name))
            else:
                resp = call_aws("lambda:UpdateFunctionCode", lam.update_function_code, FunctionName=fn_name, ZipFile=pkg["data"])
                call_aws("lambda:WaitFunctionUpdated", lambda: lam.get_waiter("function_updated_v2").wait(FunctionName=fn_name))
                merged_env = {**inv[dep_key]["Configuration"].get("Environment", {}).get("Variables", {}), **env_vars}
                merged_env.pop("ORDER_TEST_FAULT_ORDER_ID", None)
                call_aws("lambda:UpdateFunctionConfiguration", lam.update_function_configuration, FunctionName=fn_name,
                         Runtime=RUNTIME, Role=lab_role_arn, Handler=HANDLER, Timeout=TIMEOUT_SECONDS,
                         MemorySize=MEMORY_SIZE_MB, Environment={"Variables": merged_env})
                call_aws("lambda:WaitFunctionUpdated", lambda: lam.get_waiter("function_updated_v2").wait(FunctionName=fn_name))
            actual_sha = (resp or {}).get("CodeSha256") or call_aws(
                "lambda:GetFunction", lam.get_function, FunctionName=fn_name)["Configuration"].get("CodeSha256")
            require(actual_sha == pkg["sha256Base64"],
                    f"CodeSha256 live của {fn_name} không khớp artifact ZIP: {actual_sha} != {pkg['sha256Base64']}")
            call_aws("lambda:PutFunctionConcurrency", lam.put_function_concurrency, FunctionName=fn_name,
                     ReservedConcurrentExecutions=concurrency)

        state["step"] = f"esm:{names['consumer_fn']}"
        if not existing_mappings:
            mapping_uuid = call_aws(
                "lambda:CreateEventSourceMapping", lam.create_event_source_mapping, FunctionName=names["consumer_fn"],
                EventSourceArn=queue_arn, Enabled=False, BatchSize=BATCH_SIZE,
                MaximumBatchingWindowInSeconds=BATCH_WINDOW_SECONDS, ScalingConfig={"MaximumConcurrency": ESM_MAX_CONCURRENCY},
                FunctionResponseTypes=["ReportBatchItemFailures"])["UUID"]
            deployed["esm_uuid"] = created["esm_uuid"] = mapping_uuid
            checkpoint()
            wait_until(lambda: call_aws("lambda:GetEventSourceMapping", lam.get_event_source_mapping, UUID=mapping_uuid),
                       lambda m: m["State"] == "Disabled", "mapping disabled", sleep_fn=sleep_fn)
        else:
            mapping_uuid = existing_mappings[0]["UUID"]
            deployed["esm_uuid"] = mapping_uuid
            call_aws("lambda:UpdateEventSourceMapping", lam.update_event_source_mapping, UUID=mapping_uuid, Enabled=False,
                     BatchSize=BATCH_SIZE, MaximumBatchingWindowInSeconds=BATCH_WINDOW_SECONDS,
                     ScalingConfig={"MaximumConcurrency": ESM_MAX_CONCURRENCY}, FunctionResponseTypes=["ReportBatchItemFailures"])
            checkpoint()

        state["step"] = f"apigateway:{names['http_api']}"
        throttle_settings = {"ThrottlingBurstLimit": STAGE_THROTTLE_BURST, "ThrottlingRateLimit": STAGE_THROTTLE_RATE}
        api_fn_arn = arn(args.region, args.account, "lambda", f"function:{names['api_fn']}")
        if not inv["http_api"]:
            api_id = call_aws("apigatewayv2:CreateApi", api.create_api, Name=names["http_api"], ProtocolType="HTTP",
                              Tags=IMPROVED_TAGS)["ApiId"]
            mark_created("http_api")  # checkpoint ngay sau CreateApi, trước integration/routes/stage
        else:
            api_id = inv["http_api"]["ApiId"]

        # Reconcile AWS_PROXY 2.0 integration (hỗ trợ resume partial HTTP API an toàn).
        state["step"] = f"apigateway_integration:{api_id}"
        integrations = list_pages("apigatewayv2:GetIntegrations", api, "get_integrations", "Items", ApiId=api_id)
        if not integrations:
            integration_id = call_aws(
                "apigatewayv2:CreateIntegration", api.create_integration, ApiId=api_id, IntegrationType="AWS_PROXY",
                IntegrationUri=api_fn_arn, PayloadFormatVersion="2.0")["IntegrationId"]
        elif len(integrations) == 1:
            integ = integrations[0]
            require(
                integ.get("IntegrationType") == "AWS_PROXY"
                and integ.get("PayloadFormatVersion") == "2.0"
                and integ.get("IntegrationUri") == api_fn_arn,
                f"BLOCKED — HTTP API {api_id} có integration xung đột cấu hình hoặc trỏ ngoài project: {integ}",
            )
            integration_id = integ["IntegrationId"]
        else:
            raise RuntimeError(f"BLOCKED — HTTP API {api_id} có {len(integrations)} integrations (vượt thiết kế 1 integration)")

        # Reconcile toàn bộ routes AWS_IAM.
        state["step"] = f"apigateway_routes:{api_id}"
        expected_target = f"integrations/{integration_id}"
        existing_routes = list_pages("apigatewayv2:GetRoutes", api, "get_routes", "Items", ApiId=api_id)
        unexpected_routes = [r.get("RouteKey") for r in existing_routes if r.get("RouteKey") not in ROUTES]
        require(not unexpected_routes, f"BLOCKED — HTTP API {api_id} có route ngoài thiết kế project: {unexpected_routes}")
        routes_by_key = {r["RouteKey"]: r for r in existing_routes}
        for route in ROUTES:
            if route not in routes_by_key:
                call_aws("apigatewayv2:CreateRoute", api.create_route, ApiId=api_id, RouteKey=route,
                         AuthorizationType="AWS_IAM", Target=expected_target)
            else:
                existing_r = routes_by_key[route]
                require(
                    existing_r.get("AuthorizationType") == "AWS_IAM" and existing_r.get("Target") == expected_target,
                    f"BLOCKED — Route {route} xung đột cấu hình (auth={existing_r.get('AuthorizationType')}, "
                    f"target={existing_r.get('Target')})",
                )

        # Reconcile Lambda invoke permission đúng phạm vi.
        state["step"] = f"lambda_permission:{names['api_fn']}"
        expected_source_arn = arn(args.region, args.account, "execute-api", f"{api_id}/$default/*/*")
        pol_raw = call_optional("lambda:GetPolicy", lam.get_policy, FunctionName=names["api_fn"])
        if pol_raw is None:
            call_aws("lambda:AddPermission", lam.add_permission, FunctionName=names["api_fn"],
                     StatementId=f"{names['prefix']}-api-{api_id}", Action="lambda:InvokeFunction",
                     Principal="apigateway.amazonaws.com", SourceArn=expected_source_arn, SourceAccount=args.account)
        else:
            stmts = json.loads(pol_raw["Policy"]).get("Statement", [])
            ok_stmt = (
                len(stmts) == 1
                and stmts[0].get("Effect") == "Allow"
                and stmts[0].get("Principal") == {"Service": "apigateway.amazonaws.com"}
                and stmts[0].get("Action") == "lambda:InvokeFunction"
                and stmts[0].get("Condition", {}).get("ArnLike", {}).get("AWS:SourceArn") == expected_source_arn
                and stmts[0].get("Condition", {}).get("StringEquals", {}).get("AWS:SourceAccount") == args.account
            )
            require(ok_stmt, f"BLOCKED — API Lambda {names['api_fn']} có resource policy xung đột hoặc ngoài thiết kế")

        # Reconcile stage $default và throttling.
        state["step"] = f"apigateway_stage:{api_id}"
        existing_stage = call_optional("apigatewayv2:GetStage", api.get_stage, ApiId=api_id, StageName="$default")
        if existing_stage is None:
            call_aws("apigatewayv2:CreateStage", api.create_stage, ApiId=api_id, StageName="$default", AutoDeploy=True,
                     DefaultRouteSettings=throttle_settings, Tags=IMPROVED_TAGS)
        else:
            route_overrides = existing_stage.get("RouteSettings") or {}
            bad_overrides = [
                rk for rk, cfg in route_overrides.items()
                if (cfg.get("ThrottlingBurstLimit") is not None and cfg["ThrottlingBurstLimit"] > STAGE_THROTTLE_BURST)
                or (cfg.get("ThrottlingRateLimit") is not None and cfg["ThrottlingRateLimit"] > STAGE_THROTTLE_RATE)
            ]
            require(not bad_overrides, f"BLOCKED — Stage $default có RouteSettings override vượt mức: {bad_overrides}")
            call_aws("apigatewayv2:UpdateStage", api.update_stage, ApiId=api_id, StageName="$default",
                     AutoDeploy=True, DefaultRouteSettings=throttle_settings)

        # Monitoring: chỉ tạo/cập nhật tài nguyên do W3-09 sở hữu; tài nguyên W3-08 giữ nguyên.
        state["step"] = f"dashboard:{names['dashboard']}"
        if not mon["externalDashboard"]:
            put_resp = call_aws("cloudwatch:PutDashboard", cw.put_dashboard, DashboardName=names["dashboard"],
                                DashboardBody=json.dumps(dashboard_body))
            validation_msgs = put_resp.get("DashboardValidationMessages", [])
            live_dash = call_optional("cloudwatch:GetDashboard", cw.get_dashboard,
                                      not_found_codes=monitoring.DASHBOARD_NOT_FOUND_CODES, DashboardName=names["dashboard"])
            if live_dash is not None:
                deployed["dashboard"] = True
                if inv["dashboard"] is None:
                    created["dashboard"] = True
                checkpoint()
            require(not validation_msgs, f"Dashboard validation warning/error: {validation_msgs}")
        for spec in alarm_specs:
            alarm_name = spec["AlarmName"]
            state["step"] = f"alarm:{alarm_name}"
            if alarm_name in mon["externalAlarms"]:
                continue
            if inv["alarms"].get(alarm_name) is not None:
                call_aws("cloudwatch:PutMetricAlarm", cw.put_metric_alarm, **spec)
            else:
                call_aws("cloudwatch:PutMetricAlarm", cw.put_metric_alarm, **spec, Tags=alarm_tags_payload)
                created["alarms"] = sorted(set(created["alarms"]) | {alarm_name})
            deployed["alarms"] = sorted(set(deployed["alarms"]) | {alarm_name})
            checkpoint()

        if _opt(args, "enable_mapping"):
            state["step"] = f"esm_enable:{mapping_uuid}"
            call_aws("lambda:UpdateEventSourceMapping", lam.update_event_source_mapping, UUID=mapping_uuid, Enabled=True)
            wait_until(lambda: call_aws("lambda:GetEventSourceMapping", lam.get_event_source_mapping, UUID=mapping_uuid),
                       lambda m: m["State"] == "Enabled", "mapping enabled", sleep_fn=sleep_fn)

        # Chỉ ghi manifest COMPLETE sau khi verify thực tế toàn bộ cấu hình stack.
        state["step"] = "post_deploy_verify"
        live_inv = fetch_inventory(ctx, args.account, args.region)
        expected_state = "Enabled" if _opt(args, "enable_mapping") else "Disabled"
        verify_findings, _, verify_checks, _ = evaluate_stack(args, ctx, live_inv, expected_mapping_state=expected_state)
        require(not verify_findings, f"Post-deploy verify FAIL — không ghi COMPLETE: {verify_findings}")
        post_inventory = {
            **core_snapshot(live_inv),
            "log_groups": sorted(live_inv["log_groups"]),
            "dashboard": live_inv["dashboard"] is not None,
            "alarms": sorted(n for n, v in live_inv["alarms"].items() if v is not None),
            "accountConcurrency": verify_checks.get("concurrency"),
        }
        print("Post-deploy inventory:", json.dumps(post_inventory), flush=True)
    except Exception as exc:
        saved = save_manifest(args.manifest, build_manifest(
            args, names, "PARTIAL", deployed, artifacts_meta, failed_step=state["step"], error_type=type(exc).__name__,
            created_resources=created, adopted_resources=adopted, extra=extra))
        print(f"W3-09 PARTIAL DEPLOY — đã lưu manifest tại {saved} ở bước {state['step']}. "
              "Chạy lại --phase deploy --apply --allow-existing-update để resume, hoặc --phase cleanup (kèm xác nhận).", flush=True)
        raise

    saved = save_manifest(args.manifest, build_manifest(
        args, names, "COMPLETE", deployed, artifacts_meta, created_resources=created,
        adopted_resources=adopted, extra=extra))
    print("Saved manifest:", saved)
    suffix = f" (log groups chưa adoption được giữ nguyên: {sorted(untagged_logs)})" if untagged_logs else ""
    print("W3-09 DEPLOY PASS — đã triển khai/cập nhật idempotent Improved stack" + suffix)
    return deployed


# ---------------------------------------------------------------------------
# Cleanup
# ---------------------------------------------------------------------------
def validate_manifest_for_cleanup(manifest, args, names):
    require(isinstance(manifest, dict)
            and manifest.get("task") == "W3-09"
            and manifest.get("status") in ("COMPLETE", "PARTIAL", "IN_PROGRESS", "CLEANED")
            and manifest.get("account") == args.account
            and manifest.get("region") == args.region
            and manifest.get("prefix") == names["prefix"],
            "Manifest W3-09 không khớp task, status, account, region hoặc prefix")
    deployed = manifest.get("deployedResources")
    require(isinstance(deployed, dict), "Manifest W3-09 thiếu deployedResources")
    bool_keys = ("orders_table", "idempotency_table", "queue", "dlq", "api_fn", "consumer_fn", "http_api", "dashboard")
    for key in bool_keys:
        require(isinstance(deployed.get(key, False), bool), f"Manifest W3-09 sai kiểu deployedResources.{key}")
    allowed_alarms = {names["dlq_alarm"], names["lambda_alarm"]}
    manifest_alarms = deployed.get("alarms", [])
    require(isinstance(manifest_alarms, list) and all(isinstance(a, str) and a in allowed_alarms for a in manifest_alarms)
            and len(set(manifest_alarms)) == len(manifest_alarms),
            "Manifest W3-09 có deployedResources.alarms không hợp lệ hoặc ngoài phạm vi W3-09")
    allowed_logs = {names["api_log_group"], names["consumer_log_group"]}
    manifest_logs = deployed.get("log_groups", [])
    require(isinstance(manifest_logs, list) and all(isinstance(lg, str) and lg in allowed_logs for lg in manifest_logs)
            and len(set(manifest_logs)) == len(manifest_logs),
            "Manifest W3-09 có deployedResources.log_groups không hợp lệ hoặc ngoài phạm vi W3-09")
    if manifest.get("status") == "CLEANED":
        require(not any(deployed.get(k, False) for k in bool_keys) and not manifest_alarms and not manifest_logs,
                "Manifest W3-09 không nhất quán: status=CLEANED nhưng deployedResources chưa rỗng. "
                "Recovery: kiểm tra bằng --phase preflight rồi đồng bộ lại manifest trước khi cleanup.")
    return deployed


def validate_w308_monitoring_manifest(path_str, args, names):
    w308 = load_manifest(path_str)
    expected_alarms = [names["dlq_alarm"], names["lambda_alarm"]]
    require(
        isinstance(w308, dict) and w308.get("task") == "W3-08"
        and w308.get("status", "COMPLETE") in ("COMPLETE", "PARTIAL", "IN_PROGRESS", "CLEANED")
        and w308.get("ownershipMarker") == monitoring.OWNERSHIP_MARKER
        and w308.get("account") == args.account and w308.get("region") == args.region
        and w308.get("dashboardName") == names["dashboard"] and w308.get("alarms") == expected_alarms,
        "Manifest W3-08 không khớp ownership, account, region hoặc tên monitoring resources",
    )
    return w308


def _resources_still_present(post_inv, plan):
    present = []
    for plan_key, inv_check in (
        ("api", lambda i: i["http_api"] is not None), ("consumerFn", lambda i: i["consumer_fn"] is not None),
        ("apiFn", lambda i: i["api_fn"] is not None), ("dashboard", lambda i: i["dashboard"] is not None),
        ("queue", lambda i: i["queue_url"] is not None), ("dlq", lambda i: i["dlq_url"] is not None),
        ("ordersTable", lambda i: i["orders_table"] is not None),
        ("idempotencyTable", lambda i: i["idempotency_table"] is not None),
    ):
        if plan[plan_key] and inv_check(post_inv):
            present.append(plan[plan_key])
    present += sorted(set(plan["alarms"]) & {a for a, v in post_inv["alarms"].items() if v is not None})
    present += sorted(set(plan["logGroups"]) & set(post_inv["log_groups"]))
    return present


def run_cleanup(args, ctx, sleep_fn=time.sleep):
    names = ctx["names"]
    manifest = load_manifest(args.manifest)
    deployed = validate_manifest_for_cleanup(manifest, args, names)
    resumable = manifest["status"] in ("IN_PROGRESS", "PARTIAL")

    inv = fetch_inventory(ctx, args.account, args.region)
    untagged_logs = validate_existing_ownership(ctx, inv, args.account, args.region, allow_untagged_logs=True)
    blocked_logs = [lg for lg in untagged_logs if lg in deployed.get("log_groups", [])]
    require(not blocked_logs, f"Có log group trong manifest chưa xác minh ownership: {blocked_logs}")

    live = {**core_snapshot(inv), "log_groups": sorted(inv["log_groups"]), "dashboard": inv["dashboard"] is not None,
            "alarms": sorted(n for n, v in inv["alarms"].items() if v is not None)}
    core_keys = ("orders_table", "idempotency_table", "queue", "dlq", "api_fn", "consumer_fn", "http_api")
    untracked_core = [k for k in core_keys if not deployed.get(k, False) and live[k]]
    missing_core = [k for k in core_keys if deployed.get(k, False) and not live[k]]
    missing_logs = sorted(set(deployed.get("log_groups", [])) - set(live["log_groups"]))
    missing_dashboard = bool(deployed.get("dashboard", False) and not live["dashboard"])
    missing_alarms = sorted(set(deployed.get("alarms", [])) - set(live["alarms"]))
    missing_any = bool(missing_core or missing_logs or missing_dashboard or missing_alarms)
    if untracked_core or (missing_any and not resumable):
        raise RuntimeError(
            "Trạng thái manifest W3-09 không nhất quán với tài nguyên thực tế trên AWS; dừng cleanup (0 mutation): "
            + json.dumps({"missingCore": missing_core, "untrackedCore": untracked_core, "missingLogs": missing_logs,
                          "missingDashboard": missing_dashboard, "missingAlarms": missing_alarms})
            + ". Recovery: kiểm tra bằng --phase preflight rồi đồng bộ lại manifest trước khi cleanup."
        )
    if missing_any:
        print("LƯU Ý — Manifest IN_PROGRESS/PARTIAL: các tài nguyên đã biến mất sẽ được coi là đã xóa (resume).", flush=True)

    preserved = {
        "logGroups": sorted(set(live["log_groups"]) - set(deployed.get("log_groups", []))),
        "dashboard": names["dashboard"] if (live["dashboard"] and not deployed.get("dashboard", False)) else None,
        "alarms": sorted(set(live["alarms"]) - set(deployed.get("alarms", []))),
    }
    if any(preserved.values()):
        print("LƯU Ý — Giữ nguyên tài nguyên ngoài manifest W3-09:", json.dumps(preserved))

    guards = assert_pre_mutation_guards(args, ctx, inv, sleep_fn=sleep_fn, phase="cleanup")
    plan = {
        "api": names["http_api"] if deployed.get("http_api") and inv["http_api"] else None,
        "mappings": guards["mappings"] if (deployed.get("consumer_fn") or deployed.get("queue")) else [],
        "consumerFn": names["consumer_fn"] if deployed.get("consumer_fn") and inv["consumer_fn"] else None,
        "apiFn": names["api_fn"] if deployed.get("api_fn") and inv["api_fn"] else None,
        "dashboard": names["dashboard"] if deployed.get("dashboard") and inv["dashboard"] is not None else None,
        "alarms": [a for a in deployed.get("alarms", []) if inv["alarms"].get(a) is not None],
        "queue": names["queue"] if deployed.get("queue") and inv["queue_url"] else None,
        "dlq": names["dlq"] if deployed.get("dlq") and inv["dlq_url"] else None,
        "ordersTable": names["orders_table"] if deployed.get("orders_table") and inv["orders_table"] else None,
        "idempotencyTable": names["idempotency_table"] if deployed.get("idempotency_table") and inv["idempotency_table"] else None,
        "logGroups": [lg for lg in deployed.get("log_groups", []) if lg in inv["log_groups"]],
    }
    if (plan["dashboard"] or plan["alarms"]) and _opt(args, "monitoring_manifest"):
        validate_w308_monitoring_manifest(args.monitoring_manifest, args, names)

    print("CLEANUP PLAN (không purge queue, không redrive):", json.dumps({**plan, "guards": guards}, indent=2))
    if not args.apply:
        print("W3-09 CLEANUP DRY-RUN — chưa xóa tài nguyên (cần --apply)")
        return plan

    if plan["ordersTable"] or plan["idempotencyTable"] or plan["logGroups"]:
        require(args.confirm_data_destruction and bool((args.evidence_saved_ref or "").strip()),
                "Từ chối xóa dữ liệu (bảng DynamoDB Orders/Idempotency hoặc log groups): bắt buộc lưu evidence trước và "
                "truyền cả --confirm-data-destruction lẫn --evidence-saved-ref.")

    remaining = _merge_state(_empty_resource_state(), deployed)
    remaining["esm_uuid"] = deployed.get("esm_uuid")
    state = {"step": "init"}

    def checkpoint():
        save_manifest(args.manifest, build_manifest(args, names, "IN_PROGRESS", remaining))

    try:
        if plan["api"]:
            state["step"] = f"delete_api:{plan['api']}"
            call_aws("apigatewayv2:DeleteApi", ctx["api"].delete_api, ApiId=inv["http_api"]["ApiId"])
            remaining["http_api"] = False
            checkpoint()
        for uid in plan["mappings"]:
            state["step"] = f"delete_esm:{uid}"
            current = call_optional("lambda:GetEventSourceMapping", ctx["lam"].get_event_source_mapping, UUID=uid)
            if current is None:
                continue
            if current["State"] != "Disabled":
                call_aws("lambda:UpdateEventSourceMapping", ctx["lam"].update_event_source_mapping, UUID=uid, Enabled=False)
                wait_until(lambda: call_aws("lambda:GetEventSourceMapping", ctx["lam"].get_event_source_mapping, UUID=uid),
                           lambda m: m["State"] == "Disabled", "disable mapping", sleep_fn=sleep_fn)
            call_aws("lambda:DeleteEventSourceMapping", ctx["lam"].delete_event_source_mapping, UUID=uid)
            wait_until(lambda: call_optional("lambda:GetEventSourceMapping", ctx["lam"].get_event_source_mapping, UUID=uid),
                       lambda m: m is None, "delete mapping", sleep_fn=sleep_fn)
            remaining["esm_uuid"] = None
            checkpoint()
        for key, plan_key, label in (("consumer_fn", "consumerFn", "lambda"), ("api_fn", "apiFn", "lambda")):
            if plan[plan_key]:
                state["step"] = f"delete_{label}:{plan[plan_key]}"
                call_aws("lambda:DeleteFunction", ctx["lam"].delete_function, FunctionName=plan[plan_key])
                remaining[key] = False
                checkpoint()
        if plan["dashboard"]:
            state["step"] = f"delete_dashboard:{plan['dashboard']}"
            call_aws("cloudwatch:DeleteDashboards", ctx["cw"].delete_dashboards, DashboardNames=[plan["dashboard"]])
            remaining["dashboard"] = False
            checkpoint()
        if plan["alarms"]:
            state["step"] = f"delete_alarms:{','.join(plan['alarms'])}"
            call_aws("cloudwatch:DeleteAlarms", ctx["cw"].delete_alarms, AlarmNames=plan["alarms"])
            remaining["alarms"] = [a for a in remaining["alarms"] if a not in plan["alarms"]]
            checkpoint()
        for key, plan_key, url_key in (("queue", "queue", "queue_url"), ("dlq", "dlq", "dlq_url")):
            if plan[plan_key]:
                state["step"] = f"delete_{key}:{plan[plan_key]}"
                # Kiểm tra lại ngay trước khi xóa queue: visible/not-visible/delayed đều phải bằng 0 và ổn định.
                assert_queue_stably_empty(ctx["sqs"], inv[url_key], plan[plan_key], sleep_fn)
                call_aws("sqs:DeleteQueue", ctx["sqs"].delete_queue, QueueUrl=inv[url_key])
                remaining[key] = False
                checkpoint()
        for key, plan_key in (("orders_table", "ordersTable"), ("idempotency_table", "idempotencyTable")):
            if plan[plan_key]:
                state["step"] = f"delete_table:{plan[plan_key]}"
                call_aws("dynamodb:DeleteTable", ctx["ddb"].delete_table, TableName=plan[plan_key])
                call_aws("dynamodb:WaitTableNotExists", lambda: ctx["ddb"].get_waiter("table_not_exists").wait(TableName=plan[plan_key]))
                remaining[key] = False
                checkpoint()
        for lg_name in plan["logGroups"]:
            state["step"] = f"delete_log_group:{lg_name}"
            call_aws("logs:DeleteLogGroup", ctx["logs"].delete_log_group, logGroupName=lg_name)
            remaining["log_groups"] = [g for g in remaining["log_groups"] if g != lg_name]
            checkpoint()

        state["step"] = "verify_resources_gone"
        still_present = []
        for _ in range(10):
            still_present = _resources_still_present(fetch_inventory(ctx, args.account, args.region), plan)
            if not still_present:
                break
            sleep_fn(3)
        require(not still_present, f"Tài nguyên vẫn còn tồn tại sau cleanup (đã polling hữu hạn): {still_present}")
    except Exception as exc:
        saved = save_manifest(args.manifest, build_manifest(args, names, "PARTIAL", remaining,
                                                            failed_step=state["step"], error_type=type(exc).__name__))
        print(f"W3-09 PARTIAL CLEANUP — đã lưu manifest tại {saved} ở bước {state['step']}; KHÔNG phải CLEANUP PASS.", flush=True)
        raise

    save_manifest(args.manifest, build_manifest(args, names, "CLEANED", _empty_resource_state()))
    print("W3-09 CLEANUP PASS — chỉ xóa tài nguyên trong manifest đã xác minh ownership; queue đã rỗng trước khi xóa")
    return _empty_resource_state()


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--account", default=None)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--phase", choices=ALL_PHASES, required=True)
    parser.add_argument("--prefix", default=DEFAULT_PREFIX)
    parser.add_argument("--git-sha", default=None)
    parser.add_argument("--artifacts", default="artifacts/improved")
    parser.add_argument("--api-zip-sha256-base64", default=None)
    parser.add_argument("--consumer-zip-sha256-base64", default=None)
    parser.add_argument("--manifest", default=".w3-09-improved-manifest.json")
    parser.add_argument("--monitoring-manifest", default=None)
    parser.add_argument("--repo-root", default=".")
    parser.add_argument("--allow-existing-update", action="store_true")
    parser.add_argument("--enable-mapping", action="store_true")
    parser.add_argument("--expect-enabled", action="store_true")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm-data-destruction", action="store_true")
    parser.add_argument("--evidence-saved-ref", default=None)
    parser.add_argument("--migration-snapshot", default=None)
    parser.add_argument("--migration-record", default=".w3-09-log-migration.json")
    parser.add_argument("--confirm-adopt-log-groups", action="store_true")
    parser.add_argument("--require-artifacts", action="store_true")
    return parser


def main():
    args = build_parser().parse_args()
    try:
        validate_cli_args(args)
        if args.phase == "secret-scan":
            run_secret_scan(args)
            return
        ctx = create_clients(args)
        if args.phase == "preflight":
            run_preflight(args, ctx)
        elif args.phase == "security-audit":
            run_security_audit(args, ctx)
        elif args.phase == "deploy":
            run_deploy(args, ctx)
        elif args.phase == "verify":
            run_verify(args, ctx)
        elif args.phase == "migrate-logs":
            run_migrate_logs(args, ctx)
        else:
            run_cleanup(args, ctx)
    except ImprovedAwsAccessDeniedError:
        sys.exit(2)


if __name__ == "__main__":
    main()
