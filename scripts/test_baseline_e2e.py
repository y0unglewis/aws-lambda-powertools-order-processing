import os
import json
import time
import boto3

from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

region = os.environ["AWS_DEFAULT_REGION"]
account = os.environ["LAB_ACCOUNT"]
base_url = os.environ["API_URL"].rstrip("/")
prefix = "lambda-powertools-baseline"
run_id = os.environ["RUN_ID"]

session = boto3.Session(region_name=region)
actual = session.client("sts").get_caller_identity()["Account"]

assert actual == account, "Sai AWS Account"
assert base_url.endswith(f".execute-api.{region}.amazonaws.com")

credentials = session.get_credentials().get_frozen_credentials()
table = session.resource("dynamodb").Table(prefix + "-orders")

mapping = session.client("lambda").get_event_source_mapping(
    UUID=os.environ["MAPPING_UUID"]
)

assert mapping["State"] == "Enabled"
assert mapping["FunctionArn"].endswith(":" + prefix + "-consumer")
assert mapping["EventSourceArn"] == (
    f"arn:aws:sqs:{region}:{account}:{prefix}-queue"
)

print("=== W2-07 BASELINE E2E ===")
print("Time:", datetime.now(timezone.utc))
print("Account ID:", actual)
print("Region:", region)
print("Git SHA:", os.environ["GIT_SHA"])
print("Run ID:", run_id)
print("API URL:", base_url)

def request(method, path, payload=None):
    url = base_url + path
    body = json.dumps(payload).encode() if payload is not None else None

    signed = AWSRequest(
        method=method,
        url=url,
        data=body,
        headers={"Content-Type": "application/json"}
    )

    SigV4Auth(credentials, "execute-api", region).add_auth(signed)

    req = Request(
        url,
        data=body,
        headers=dict(signed.headers),
        method=method
    )

    try:
        with urlopen(req, timeout=20) as res:
            code = res.status
            content = res.read().decode()
    except HTTPError as err:
        code = err.code
        content = err.read().decode()

    print(method, path, code, content)
    return code, json.loads(content)

def read_order(order_id):
    return table.get_item(
        Key={"orderId": order_id},
        ConsistentRead=True
    ).get("Item")

def wait_order(order_id, expected_count):
    for _ in range(40):
        item = read_order(order_id)

        if item and int(item["processingCount"]) >= expected_count:
            print(json.dumps(item, default=str, indent=2))
            return item

        time.sleep(3)

    raise RuntimeError("Timeout: " + order_id)

def show_payload(payload):
    print("Payload:", json.dumps(payload))

# Dữ liệu giả lập theo fixtures tuần 1
order = {
    "orderId": run_id + "-NORMAL",
    "productId": "PROD-001",
    "quantity": 2,
    "unitPrice": 150000
}

invalid = {
    **order,
    "orderId": run_id + "-INVALID",
    "quantity": 0
}

duplicate = {
    **order,
    "orderId": run_id + "-DUP"
}

missing_id = run_id + "-MISSING"

# Không sử dụng lại ID đã tồn tại
for order_id in [
    order["orderId"],
    invalid["orderId"],
    duplicate["orderId"],
    missing_id
]:
    assert read_order(order_id) is None

print("\n=== HEALTH CHECK ===")
code, body = request("GET", "/health")
assert code == 200 and body["status"] == "OK"
print("HEALTH PASS")

print("\n=== TC01: VALID ORDER ===")
show_payload(order)

code, body = request("POST", "/orders", order)
assert code == 202
assert body["status"] == "ACCEPTED"

item = wait_order(order["orderId"], 1)
assert item["status"] == "PROCESSED"
assert int(item["totalAmount"]) == 300000

print("TC01 PASS")

print("\n=== TC02: INVALID ORDER ===")
show_payload(invalid)

code, _ = request("POST", "/orders", invalid)
assert code == 400
assert read_order(invalid["orderId"]) is None

print("TC02 PASS")

print("\n=== TC03: GET ORDER ===")
code, body = request(
    "GET", "/orders/" + order["orderId"]
)

assert code == 200
assert body["orderId"] == order["orderId"]
assert body["status"] == "PROCESSED"
assert body["totalAmount"] == 300000

code, _ = request("GET", "/orders/" + missing_id)
assert code == 404

print("TC03 PASS")

print("\n=== DUPLICATE TEST ===")
show_payload(duplicate)

for i in range(3):
    print("Submission:", i + 1)
    code, _ = request("POST", "/orders", duplicate)
    assert code == 202

item = wait_order(duplicate["orderId"], 3)

print("Duplicate submissions:", 3)
print("Observed processingCount:", item["processingCount"])
print("DUPLICATE OBSERVATION COMPLETED")

assert read_order(invalid["orderId"]) is None

print("\nFinished:", datetime.now(timezone.utc))
print("=== ALL TEST STEPS COMPLETED ===")
