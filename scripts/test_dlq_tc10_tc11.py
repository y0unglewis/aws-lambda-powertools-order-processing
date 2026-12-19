"""TC10 và TC11 trên Learner Lab: kiểm thử DLQ và native SQS redrive có kiểm soát.

Mặc định chỉ đọc (PREFLIGHT). Chỉ gửi đúng một message (tc10) hoặc gọi native
SQS StartMessageMoveTask (tc11) khi truyền cờ --apply. Không deploy, không tự
đổi cấu hình Lambda/mapping, không purge queue, không dùng SendMessage thay cho
native redrive nếu Learner Lab chặn quyền.
"""
import argparse
from datetime import datetime, timezone
import json
import re
import sys
import time

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

PREFIX = "lambda-powertools-baseline"
CONSUMER = PREFIX + "-consumer"
TABLE = PREFIX + "-orders"
IDEMPOTENCY_TABLE = "lambda-powertools-improved-idempotency"
TAGS = {"Project": "lambda-powertools-order-processing", "Owner": "y0unglewis"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def parse_log(raw):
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


def peek_single_dlq_message(sqs, dlq_url, expected_order_id, expected_message_id=None):
    # Dùng VisibilityTimeout=0 để kiểm tra phạm vi mà không giữ message ẩn hoặc xóa khỏi DLQ.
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
            time.sleep(2)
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


def check_common(args):
    require(re.fullmatch(r"\d{12}", args.account), "Account ID không hợp lệ")
    require(re.fullmatch(r"W304-\d{14}", args.run_id), "Run ID không hợp lệ (cần dạng W304-yyyyMMddHHmmss)")
    require(re.fullmatch(r"[0-9a-f]{40}", args.git_sha), "Git SHA không hợp lệ")
    require(re.fullmatch(r"[A-Za-z0-9+/]{43}=", args.zip_sha256_base64),
            "Code SHA256 base64 không hợp lệ")

    order_id = args.run_id + "-FAULT"
    session = boto3.Session(region_name=args.region)
    config = Config(retries={"total_max_attempts": 1})
    sts = session.client("sts", config=config)
    require(sts.get_caller_identity()["Account"] == args.account, "Sai AWS Account")

    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Git SHA:", args.git_sha)
    print("Run ID:", args.run_id)
    print("Phase:", args.phase.upper())
    print("Mode:", "APPLY" if args.apply else "PREFLIGHT: chỉ đọc", flush=True)

    lam = session.client("lambda", config=config)
    sqs = session.client("sqs", config=config)
    logs = session.client("logs", config=config)
    ddb = session.client("dynamodb", config=config)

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
    require(env.get("POWERTOOLS_LOG_LEVEL", "INFO") == "INFO", "Sai cấu hình logger")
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
    require(policy["deadLetterTargetArn"] == dlq_arn and int(policy["maxReceiveCount"]) == 5,
            "Sai redrive policy")
    mappings = [mapping for page in lam.get_paginator("list_event_source_mappings").paginate(
        FunctionName=CONSUMER) for mapping in page["EventSourceMappings"]]
    require(len(mappings) == 1, "Số mapping không đúng")
    mapping = mappings[0]
    require(mapping["EventSourceArn"] == queue_arn
            and mapping["FunctionArn"] == fn["FunctionArn"]
            and not mapping.get("FunctionResponseTypes")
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
    print("VisibilityTimeout:", source["VisibilityTimeout"], "maxReceiveCount:", policy["maxReceiveCount"])
    print("BatchSize:", mapping["BatchSize"], "FunctionResponseTypes:", mapping.get("FunctionResponseTypes", []))

    return {
        "order_id": order_id,
        "env": env,
        "mapping": mapping,
        "queue_url": queue_url,
        "dlq_url": dlq_url,
        "queue_arn": queue_arn,
        "dlq_arn": dlq_arn,
        "sqs": sqs,
        "logs": logs,
        "ddb": ddb,
    }


def read_order(ddb, order_id):
    return ddb.get_item(TableName=TABLE, Key={"orderId": {"S": order_id}},
                        ConsistentRead=True).get("Item")


def run_tc10(args, ctx):
    order_id = ctx["order_id"]
    env = ctx["env"]
    sqs = ctx["sqs"]
    logs = ctx["logs"]
    ddb = ctx["ddb"]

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
    start_ms = int(time.time() * 1000)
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

    deadline = time.monotonic() + 720
    seen = {}
    dlq_ready_checks = 0
    next_check = 0

    while time.monotonic() < deadline:
        for page in logs.get_paginator("filter_log_events").paginate(
                logGroupName=f"/aws/lambda/{CONSUMER}", startTime=start_ms):
            for entry in page.get("events", []):
                row = parse_log(entry["message"])
                if not row or row.get("orderId") != order_id or row.get("messageId") != message_id:
                    continue
                if entry["eventId"] in seen:
                    continue
                safe = {key: row.get(key) for key in (
                    "orderId", "messageId", "runId", "attempt", "outcome", "errorType", "processingCount")}
                seen[entry["eventId"]] = (entry["timestamp"], safe)
                print("CloudWatch", datetime.fromtimestamp(entry["timestamp"] / 1000, timezone.utc).isoformat(),
                      json.dumps(safe), flush=True)

        unexpected_success = [row for _, row in seen.values() if row["outcome"] in ("EXECUTED", "SUCCESS")]
        require(not unexpected_success, "Lỗi TC10: phát hiện ghi nghiệp vụ khi đang bật persistent fault")
        require(read_order(ddb, order_id) is None, "Lỗi TC10: bảng Orders đã có bản ghi khi persistent fault")

        failures = {row["attempt"] for _, row in seen.values()
                    if row["outcome"] == "FAILED" and row["errorType"] == "SimulatedPersistentError"
                    and isinstance(row["attempt"], int)}

        if len(failures) >= 5 and time.monotonic() >= next_check:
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
            next_check = time.monotonic() + 10

        if dlq_ready_checks >= 2:
            dlq_msg, _ = peek_single_dlq_message(sqs, ctx["dlq_url"], order_id, expected_message_id=message_id)
            require(read_order(ddb, order_id) is None, "Lỗi TC10: Orders không được tồn tại sau khi vào DLQ")
            times = {}
            for ts, row in sorted(seen.values(), key=lambda pair: pair[0]):
                if row["outcome"] == "FAILED" and isinstance(row["attempt"], int):
                    times.setdefault(row["attempt"], ts)
            attempts = sorted(times)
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

        time.sleep(8)

    raise RuntimeError("TC10 chưa đủ minh chứng sau 720s; không tự gửi thêm. Kiểm tra logs/SQS/DLQ.")


def run_tc11(args, ctx):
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

    dlq_msg, _ = peek_single_dlq_message(sqs, ctx["dlq_url"], order_id)
    print("DLQ scope verified:", json.dumps({"messageId": dlq_msg["MessageId"], "orderId": order_id}), flush=True)

    if not args.apply:
        print("TC11 PREFLIGHT PASS — đã xác minh phạm vi 1 message trong DLQ, chưa redrive")
        return

    require(ctx["mapping"]["State"] == "Enabled", "Phải bật đúng mapping mới được redrive TC11")
    start_ms = int(time.time() * 1000)

    try:
        redrive = sqs.start_message_move_task(
            SourceArn=ctx["dlq_arn"],
            DestinationArn=ctx["queue_arn"],
            MaxNumberOfMessagesPerSecond=1,
        )
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "Unknown")
        msg = exc.response.get("Error", {}).get("Message", str(exc))
        print(f"TC11 BLOCKED (Learner Lab) — sqs:StartMessageMoveTask bị từ chối: {code}: {msg}", flush=True)
        print("Không dùng SendMessage thay thế cho native redrive; dừng để ghi nhận blocker.", flush=True)
        sys.exit(2)

    task_handle = redrive["TaskHandle"]
    print("Started native SQS redrive task:", task_handle, flush=True)

    move_deadline = time.monotonic() + 180
    move_completed = False
    while time.monotonic() < move_deadline:
        try:
            tasks = sqs.list_message_move_tasks(SourceArn=ctx["dlq_arn"], MaxResults=1).get("Results", [])
        except ClientError as exc:
            code = exc.response.get("Error", {}).get("Code", "Unknown")
            msg = exc.response.get("Error", {}).get("Message", str(exc))
            print(f"TC11 BLOCKED (Learner Lab) — sqs:ListMessageMoveTasks bị từ chối: {code}: {msg}", flush=True)
            sys.exit(2)

        if tasks:
            status = tasks[0].get("Status")
            moved = tasks[0].get("ApproximateNumberOfMessagesMoved")
            to_move = tasks[0].get("ApproximateNumberOfMessagesToMove")
            print("Redrive task status:", json.dumps({
                "Status": status,
                "Moved": moved,
                "ToMove": to_move,
            }), flush=True)
            if status == "COMPLETED":
                move_completed = True
                break
            if status in ("FAILED", "CANCELLED", "CANCELLING"):
                raise RuntimeError(f"Native SQS redrive thất bại với trạng thái: {status}")
        time.sleep(5)

    require(move_completed, "Native SQS redrive chưa COMPLETED trong 180s")

    deadline = time.monotonic() + 300
    seen = {}
    empty_checks = 0
    next_check = 0

    while time.monotonic() < deadline:
        for page in logs.get_paginator("filter_log_events").paginate(
                logGroupName=f"/aws/lambda/{CONSUMER}", startTime=start_ms):
            for entry in page.get("events", []):
                row = parse_log(entry["message"])
                if not row or row.get("orderId") != order_id:
                    continue
                if entry["eventId"] in seen:
                    continue
                safe = {key: row.get(key) for key in (
                    "orderId", "messageId", "runId", "attempt", "outcome", "errorType", "processingCount")}
                seen[entry["eventId"]] = (entry["timestamp"], safe)
                print("CloudWatch", datetime.fromtimestamp(entry["timestamp"] / 1000, timezone.utc).isoformat(),
                      json.dumps(safe), flush=True)

        success = [row for _, row in seen.values()
                   if row["outcome"] == "SUCCESS" and row["processingCount"] == 1]
        executed = [row for _, row in seen.values()
                    if row["outcome"] == "EXECUTED" and row["processingCount"] == 1]
        item = read_order(ddb, order_id)

        if success and executed and item:
            require(item["processingCount"]["N"] == "1" and item["totalAmount"]["N"] == "300000"
                    and item["status"]["S"] == "PROCESSED", "Sai kết quả nghiệp vụ sau redrive")
            if time.monotonic() >= next_check:
                counts = [queue_counts(sqs, ctx["queue_url"]), queue_counts(sqs, ctx["dlq_url"])]
                print("Queue counts after redrive:", counts, flush=True)
                empty_checks = empty_checks + 1 if all(not any(c.values()) for c in counts) else 0
                next_check = time.monotonic() + 10
            if empty_checks >= 2:
                print("Orders:", json.dumps({key: item[key] for key in
                      ("orderId", "processingCount", "totalAmount", "status")}))
                print("TC11 PASS — xác minh native SQS redrive có kiểm soát và processingCount=1", flush=True)
                return

        time.sleep(5)

    raise RuntimeError("TC11 chưa đủ minh chứng sau 300s; kiểm tra CloudWatch Logs, Orders và SQS/DLQ.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phase", choices=["tc10", "tc11"], required=True)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--zip-sha256-base64", required=True)
    parser.add_argument("--apply", action="store_true",
                        help="Cho phép gửi 1 message (tc10) hoặc chạy native SQS redrive (tc11); mặc định chỉ đọc.")
    args = parser.parse_args()

    ctx = check_common(args)
    if args.phase == "tc10":
        run_tc10(args, ctx)
    else:
        run_tc11(args, ctx)


if __name__ == "__main__":
    main()
