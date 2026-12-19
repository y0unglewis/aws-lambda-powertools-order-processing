"""TC09 trên Learner Lab: chỉ gửi một SQS message khi có --apply.

Không deploy, không cập nhật cấu hình, không receive/purge/redrive.
"""
import argparse
from datetime import datetime, timezone
import json
import re
import time

import boto3
from botocore.config import Config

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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--zip-sha256-base64", required=True)
    parser.add_argument("--apply", action="store_true",
                        help="Cho phép gửi đúng một message; mặc định chỉ đọc.")
    args = parser.parse_args()
    require(re.fullmatch(r"\d{12}", args.account), "Account ID không hợp lệ")
    require(re.fullmatch(r"W303-\d{14}", args.run_id), "Run ID không hợp lệ")
    require(re.fullmatch(r"[0-9a-f]{40}", args.git_sha), "Git SHA không hợp lệ")
    require(re.fullmatch(r"[A-Za-z0-9+/]{43}=", args.zip_sha256_base64),
            "Code SHA256 base64 không hợp lệ")

    order_id = args.run_id + "-FAULT"
    session = boto3.Session(region_name=args.region)
    # Không tự retry SendMessage nếu phản hồi bị mất.
    config = Config(retries={"total_max_attempts": 1})
    sts = session.client("sts", config=config)
    require(sts.get_caller_identity()["Account"] == args.account, "Sai AWS Account")

    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Git SHA:", args.git_sha)
    print("Run ID:", args.run_id)
    print("Mode:", "APPLY: một message" if args.apply else "PREFLIGHT: chỉ đọc", flush=True)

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
    require(env.get("ORDER_TEST_FAULT_MODE") == "transient"
            and env.get("ORDER_TEST_FAULT_ORDER_ID") == order_id
            and env.get("POWERTOOLS_LOG_LEVEL", "INFO") == "INFO", "Sai cấu hình test fault/logger")
    print("CodeSHA256:", fn["CodeSha256"])
    print("Fault mode: transient; target:", order_id)

    for name in (TABLE, IDEMPOTENCY_TABLE):
        table = ddb.describe_table(TableName=name)["Table"]
        require(table["TableStatus"] == "ACTIVE", "Bảng chưa sẵn sàng")
        tags = ddb.list_tags_of_resource(ResourceArn=table["TableArn"])["Tags"]
        require(owned({tag["Key"]: tag["Value"] for tag in tags}), "Sai tags bảng " + name)

    queue_url = sqs.get_queue_url(QueueName=PREFIX + "-queue")["QueueUrl"]
    dlq_url = sqs.get_queue_url(QueueName=PREFIX + "-dlq")["QueueUrl"]
    queue_arn = f"arn:aws:sqs:{args.region}:{args.account}:{PREFIX}-queue"
    dlq_arn = f"arn:aws:sqs:{args.region}:{args.account}:{PREFIX}-dlq"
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
            and mapping["MaximumBatchingWindowInSeconds"] == 0, "Sai mapping TC09")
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

    def read_order():
        return ddb.get_item(TableName=TABLE, Key={"orderId": {"S": order_id}},
                            ConsistentRead=True).get("Item")

    require(read_order() is None, "Order ID đã tồn tại; không thử lại bằng ID cũ")
    for label, url in (("Orders", queue_url), ("DLQ", dlq_url)):
        counts = queue_counts(sqs, url)
        print(label, "initial", counts, flush=True)
        require(not any(counts.values()), "Queue chưa rỗng; dừng để kiểm tra")
    if not args.apply:
        print("PREFLIGHT PASS — chưa gửi message, chưa nghiệm thu TC09")
        return

    require(mapping["State"] == "Enabled", "Phải bật đúng mapping mới được gửi")
    start_ms = int(time.time() * 1000)
    event = {"orderId": order_id, "productId": "PROD-001", "quantity": 2,
             "unitPrice": 150000, "schemaVersion": 1,
             "submittedAt": datetime.now(timezone.utc).isoformat()}
    message_id = sqs.send_message(QueueUrl=queue_url, MessageBody=json.dumps(event))["MessageId"]
    print("Sent one message:", message_id, flush=True)

    deadline = time.monotonic() + 720
    seen = {}
    empty_checks = 0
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

        failures = {row["attempt"] for _, row in seen.values()
                    if row["outcome"] == "FAILED" and row["errorType"] == "SimulatedTransientError"}
        success = [(ts, row) for ts, row in seen.values()
                   if row["outcome"] == "SUCCESS" and isinstance(row["attempt"], int)
                   and row["attempt"] >= 3 and row["processingCount"] == 1]
        item = read_order()
        if {1, 2}.issubset(failures) and success and item:
            require(item["processingCount"]["N"] == "1" and item["totalAmount"]["N"] == "300000"
                    and item["status"]["S"] == "PROCESSED", "Sai kết quả nghiệp vụ")
            if time.monotonic() >= next_check:
                counts = [queue_counts(sqs, queue_url), queue_counts(sqs, dlq_url)]
                print("Queue counts after processing:", counts, flush=True)
                empty_checks = empty_checks + 1 if all(not any(c.values()) for c in counts) else 0
                next_check = time.monotonic() + 10
            if empty_checks >= 2:
                times = {}
                for ts, row in sorted(seen.values(), key=lambda pair: pair[0]):
                    if row["outcome"] in ("FAILED", "SUCCESS") and isinstance(row["attempt"], int):
                        times.setdefault(row["attempt"], ts)
                attempts = sorted(times)
                print("Observed receives:", attempts)
                print("Observed intervals (seconds):",
                      [(a, b, (times[b] - times[a]) / 1000) for a, b in zip(attempts, attempts[1:])])
                print("Orders:", json.dumps({key: item[key] for key in
                      ("orderId", "processingCount", "totalAmount", "status")}))
                print("TC09 PASS — xác minh lỗi tạm thời, phục hồi và processingCount=1", flush=True)
                return
        time.sleep(8)
    raise RuntimeError("TC09 chưa đủ minh chứng sau 720s; không tự gửi thêm. Kiểm tra logs/DLQ.")


if __name__ == "__main__":
    main()
