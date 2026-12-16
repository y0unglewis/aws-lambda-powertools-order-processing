"""Kiểm thử E2E trên Learner Lab, dùng cùng dữ liệu cho hai phiên bản."""
import argparse
import base64
import json
import os
import re
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.error import HTTPError

import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

parser = argparse.ArgumentParser()
parser.add_argument("--variant", choices=["baseline", "improved"], default="baseline")
args = parser.parse_args()
region = os.environ["AWS_DEFAULT_REGION"]
account = os.environ["LAB_ACCOUNT"]
base_url = os.environ["API_URL"].rstrip("/")
run_id = os.environ["RUN_ID"]
git_sha = os.environ["GIT_SHA"]
prefix = "lambda-powertools-baseline"
start_ms = int(time.time() * 1000)
session = boto3.Session(region_name=region)
actual = session.client("sts").get_caller_identity()["Account"]
assert actual == account, "Sai AWS Account"
assert region in ("us-east-1", "us-west-2")
assert re.fullmatch(r"[0-9a-f]{40}", git_sha)
assert re.fullmatch(r"W\d{3}-\d{14}", run_id)

lambda_client = session.client("lambda")
api_client = session.client("apigatewayv2")
api_pages = api_client.get_paginator("get_apis").paginate()
assert any(api.get("ApiEndpoint") == base_url and api.get("ProtocolType") == "HTTP"
           for page in api_pages for api in page.get("Items", [])), "Sai HTTP API"
credentials = session.get_credentials().get_frozen_credentials()
table = session.resource("dynamodb").Table(prefix + "-orders")
logs_client = session.client("logs")
sqs = session.client("sqs")

mapping = lambda_client.get_event_source_mapping(UUID=os.environ["MAPPING_UUID"])
assert mapping["State"] == "Enabled"
assert mapping["FunctionArn"] == f"arn:aws:lambda:{region}:{account}:function:{prefix}-consumer"
assert mapping["EventSourceArn"] == f"arn:aws:sqs:{region}:{account}:{prefix}-queue"
consumer = lambda_client.get_function_configuration(FunctionName=prefix + "-consumer")
assert consumer["State"] == "Active" and consumer["LastUpdateStatus"] == "Successful"
if args.variant == "improved":
    assert consumer["CodeSha256"] == os.environ["ZIP_SHA256_BASE64"]
    assert consumer["Environment"]["Variables"]["IDEMPOTENCY_TABLE_NAME"] == "lambda-powertools-improved-idempotency"
else:
    assert "IDEMPOTENCY_TABLE_NAME" not in consumer.get("Environment", {}).get("Variables", {})

print(f"=== {args.variant.upper()} E2E ===")
print("Time:", datetime.now(timezone.utc))
print("Account ID:", actual)
print("Region:", region)
print("Git SHA:", git_sha)
print("CodeSHA256:", consumer["CodeSha256"])
print("Run ID:", run_id)
print("API URL:", base_url)


def request(method, path, payload=None):
    url = base_url + path
    body = json.dumps(payload).encode() if payload is not None else None
    signed = AWSRequest(method=method, url=url, data=body,
                        headers={"Content-Type": "application/json"})
    SigV4Auth(credentials, "execute-api", region).add_auth(signed)
    req = Request(url, data=body, headers=dict(signed.headers), method=method)
    try:
        with urlopen(req, timeout=20) as res:
            code, content = res.status, res.read().decode()
    except HTTPError as err:
        code, content = err.code, err.read().decode()
    print(method, path, code, content)
    return code, json.loads(content)


def read_order(order_id):
    return table.get_item(Key={"orderId": order_id}, ConsistentRead=True).get("Item")


def wait_order(order_id, expected_count):
    for _ in range(40):
        item = read_order(order_id)
        if item and int(item["processingCount"]) >= expected_count:
            print(json.dumps(item, default=str, indent=2))
            return item
        time.sleep(3)
    raise RuntimeError("Timeout: " + order_id)


def parse_log(raw):
    # Hỗ trợ cả JSON thuần và dòng log có tiền tố của Lambda.
    for candidate in (raw.strip(), raw.split("\t", 3)[-1].strip()):
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict):
            continue
        if "outcome" in obj:
            return obj
        inner = obj.get("message")
        if isinstance(inner, dict) and "outcome" in inner:
            return inner
        if isinstance(inner, str):
            try:
                inner = json.loads(inner)
            except json.JSONDecodeError:
                continue
            if isinstance(inner, dict) and "outcome" in inner:
                return inner
    return None


def run_logs():
    rows = []
    for page in logs_client.get_paginator("filter_log_events").paginate(
        logGroupName=f"/aws/lambda/{prefix}-consumer", startTime=start_ms
    ):
        for event in page.get("events", []):
            obj = parse_log(event["message"])
            if obj and obj.get("runId") == run_id:
                rows.append(obj)
    return rows


def wait_success(order_id, expected_messages):
    for _ in range(40):
        rows = run_logs()
        success = [row for row in rows if row.get("orderId") == order_id
                   and row.get("outcome") == "SUCCESS"]
        ids = {row.get("messageId") for row in success if row.get("messageId")}
        if len(ids) >= expected_messages:
            assert len(ids) == expected_messages
            assert all(row.get("processingCount") == 1 and
                       isinstance(row.get("attempt"), int) and row["attempt"] >= 1 and
                       row.get("service") == "order-processing" and row.get("level") == "INFO"
                       for row in success)
            print("Distinct successful SQS messages:", len(ids), sorted(ids))
            return rows
        time.sleep(4)
    raise RuntimeError("CloudWatch SUCCESS logs not ready: " + order_id)


order = {"orderId": run_id + "-NORMAL", "productId": "PROD-001",
         "quantity": 2, "unitPrice": 150000}
invalid = {**order, "orderId": run_id + "-INVALID", "quantity": 0}
duplicate = {**order, "orderId": run_id + "-DUP"}
missing_id = run_id + "-MISSING"
for order_id in (order["orderId"], invalid["orderId"], duplicate["orderId"], missing_id):
    assert read_order(order_id) is None, "ID đã tồn tại"

print("\n=== HEALTH CHECK ===")
code, body = request("GET", "/health")
assert code == 200 and body["status"] == "OK"
print("HEALTH PASS")

print("\n=== TC01 VALID ORDER ===")
code, body = request("POST", "/orders", order)
assert code == 202 and body["status"] == "ACCEPTED" and body["orderId"] == order["orderId"]
item = wait_order(order["orderId"], 1)
assert item["status"] == "PROCESSED" and int(item["totalAmount"]) == 300000
assert int(item["processingCount"]) == 1
print("TC01 PASS")

print("\n=== TC02 INVALID ORDER ===")
code, _ = request("POST", "/orders", invalid)
assert code == 400 and read_order(invalid["orderId"]) is None
print("TC02 PASS")

print("\n=== TC03 GET ORDER ===")
code, body = request("GET", "/orders/" + order["orderId"])
assert code == 200 and body["orderId"] == order["orderId"]
assert body["status"] == "PROCESSED" and body["totalAmount"] == 300000
code, _ = request("GET", "/orders/" + missing_id)
assert code == 404
print("TC03 PASS")

print("\n=== DUPLICATE TEST ===")
for i in range(3):
    print("Submission:", i + 1)
    code, body = request("POST", "/orders", duplicate)
    assert code == 202 and body["status"] == "ACCEPTED" and body["orderId"] == duplicate["orderId"]
    if args.variant == "improved" and i == 0:
        wait_order(duplicate["orderId"], 1)
        wait_success(duplicate["orderId"], 1)

item = wait_order(duplicate["orderId"], 1 if args.variant == "improved" else 3)
print("Duplicate submissions:", 3)
if args.variant == "improved":
    wait_success(order["orderId"], 1)
    rows = wait_success(duplicate["orderId"], 3)
    for order_id in (order["orderId"], duplicate["orderId"]):
        executed = [row for row in rows if row.get("orderId") == order_id
                    and row.get("outcome") == "EXECUTED"]
        assert len(executed) == 1, "Số lần gọi nghiệp vụ không đúng"
    item = read_order(duplicate["orderId"])
    assert int(item["processingCount"]) == 1 and int(item["totalAmount"]) == 300000
    print("TC04 E2E PASS; structured SUCCESS/EXECUTED PASS")

    # Kiểm tra log lỗi bằng invoke trực tiếp, không đưa message lỗi vào SQS.
    print("\n=== TC13 SAFE ERROR LOGGING ===")
    before = dict(item)
    conflict = {**duplicate, "quantity": 3, "schemaVersion": 1,
                "submittedAt": datetime.now(timezone.utc).isoformat()}
    event = {"Records": [{"messageId": run_id + "-DIRECT-CONFLICT",
                          "body": json.dumps(conflict)}]}
    res = lambda_client.invoke(FunctionName=prefix + "-consumer", InvocationType="RequestResponse",
                               LogType="Tail", Payload=json.dumps(event).encode())
    result = json.loads(res["Payload"].read())
    assert res["StatusCode"] == 200 and res.get("FunctionError")
    assert result["errorMessage"] == "Order processing failed."
    tail = base64.b64decode(res["LogResult"]).decode(errors="replace")
    assert all(key not in tail and key not in json.dumps(result)
               for key in ("existingRecord", "responseData", "payloadFingerprint"))
    assert any(row and row.get("outcome") == "FAILED" and
               row.get("errorType") == "IdempotencyValidationError" and
               row.get("messageId") == run_id + "-DIRECT-CONFLICT" and
               row.get("orderId") == duplicate["orderId"] and row.get("runId") == run_id
               for row in (parse_log(line) for line in tail.splitlines()))
    assert read_order(duplicate["orderId"]) == before
    print("Expected sanitized FunctionError:", result["errorMessage"])
    print(tail)
    print("TC13 SAFE ERROR LOGGING PASS")

print("Observed processingCount:", item["processingCount"])
assert read_order(invalid["orderId"]) is None and read_order(missing_id) is None
code, body = request("GET", "/orders/" + duplicate["orderId"])
assert code == 200 and body["orderId"] == duplicate["orderId"] and body["totalAmount"] == 300000

print("\n=== FINAL QUEUE STATUS ===")
attrs = ["ApproximateNumberOfMessages", "ApproximateNumberOfMessagesNotVisible",
         "ApproximateNumberOfMessagesDelayed"]
stable = 0
for _ in range(30):
    all_empty = True
    for name in (prefix + "-queue", prefix + "-dlq"):
        url = sqs.get_queue_url(QueueName=name)["QueueUrl"]
        counts = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=attrs)["Attributes"]
        print(name, counts)
        all_empty = all_empty and all(counts[k] == "0" for k in attrs)
    stable = stable + 1 if all_empty else 0
    if stable >= 2:
        break
    time.sleep(5)
assert stable >= 2, "Queue hoặc DLQ chưa trống"
if args.variant == "improved":
    assert int(read_order(duplicate["orderId"])["processingCount"]) == 1
    assert int(read_order(order["orderId"])["processingCount"]) == 1
print("Finished:", datetime.now(timezone.utc))
print("=== ALL TEST STEPS COMPLETED ===")
