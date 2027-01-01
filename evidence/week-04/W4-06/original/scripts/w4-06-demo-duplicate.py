import json, os, time
from urllib.request import Request, urlopen
import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

region = os.environ["REGION"]
base_url = os.environ["API_URL"].rstrip("/")
oid = os.environ["DEMO2_ID"]

sess = boto3.Session(region_name=region)
creds = sess.get_credentials().get_frozen_credentials()
ddb = sess.resource("dynamodb").Table(
    os.environ["PREFIX"] + "-orders"
)
logs = sess.client("logs")

def submit(payload):
    data = json.dumps(payload).encode()
    req = AWSRequest(
        method="POST",
        url=base_url + "/orders",
        data=data,
        headers={"Content-Type": "application/json"}
    )
    SigV4Auth(creds, "execute-api", region).add_auth(req)
    with urlopen(Request(
        req.url, data=data,
        headers=dict(req.headers),
        method="POST"
    ), timeout=20) as r:
        return r.status, json.loads(r.read().decode())

def get_order():
    return ddb.get_item(
        Key={"orderId": oid},
        ConsistentRead=True
    ).get("Item")

print("=== IDEMPOTENCY DEMO ===")
print("Account:", os.environ["ACCOUNT_ID"])
print("Region:", region)
print("Order ID:", oid)

payload = {
    "orderId": oid,
    "productId": "PROD-002",
    "quantity": 3,
    "unitPrice": 100000
}

print("\nSending the same order 3 times...\n")

start_ms = int(time.time() * 1000)

code, body = submit(payload)
print("Request 1 -> HTTP", code, body)
assert code == 202

for _ in range(30):
    original = get_order()
    if original:
        break
    time.sleep(2)
else:
    raise RuntimeError("Initial order processing timeout")

assert int(original["processingCount"]) == 1

print("\nOriginal processingCount:", original["processingCount"])
print("Original processedAt:", original["processedAt"])

for i in (2, 3):
    code, body = submit(payload)
    print(f"Request {i} -> HTTP", code, body)
    assert code == 202
    time.sleep(1)

print("\nWaiting for duplicate messages to be consumed...")

group = "/aws/lambda/" + os.environ["PREFIX"] + "-consumer"
duplicates = {}

for _ in range(60):
    for page in logs.get_paginator("filter_log_events").paginate(
        logGroupName=group,
        startTime=start_ms,
        filterPattern='"' + oid + '"'
    ):
        for event in page.get("events", []):
            try:
                msg = json.loads(event["message"])
            except (ValueError, TypeError):
                continue

            if msg.get("orderId") != oid:
                continue

            if msg.get("duplicate") is True or msg.get("created") is False:
                key = msg.get("messageId") or msg.get("message_id")
                if key:
                    duplicates[key] = msg

    if len(duplicates) >= 2:
        break
    time.sleep(3)

final = get_order()

print("\n=== DYNAMODB RESULT ===")
print("Status:", final["status"])
print("processingCount:", final["processingCount"])
print("totalAmount:", final["totalAmount"])
print("processedAt:", final["processedAt"])
print("Original timestamp preserved:",
      final["processedAt"] == original["processedAt"])
print("Duplicate messages confirmed:", len(duplicates))

assert final["status"] == "PROCESSED"
assert int(final["processingCount"]) == 1
assert final["processedAt"] == original["processedAt"]
assert int(final["totalAmount"]) == 300000

if len(duplicates) < 2:
    print("INCONCLUSIVE: duplicate consumption not yet confirmed by log parser")
else:
    print("=== DEMO 2 PASS ===")
