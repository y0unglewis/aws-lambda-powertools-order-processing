import json, os, time
from urllib.request import Request, urlopen
import boto3
from botocore.auth import SigV4Auth
from botocore.awsrequest import AWSRequest

region = os.environ["REGION"]
base_url = os.environ["API_URL"].rstrip("/")
oid = os.environ["DEMO1_ID"]

sess = boto3.Session(region_name=region)
creds = sess.get_credentials().get_frozen_credentials()
ddb = sess.resource("dynamodb").Table(
    os.environ["PREFIX"] + "-orders"
)

def call(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = AWSRequest(
        method=method,
        url=base_url + path,
        data=data,
        headers={"Content-Type": "application/json"}
    )
    SigV4Auth(creds, "execute-api", region).add_auth(req)
    with urlopen(Request(
        req.url, data=data,
        headers=dict(req.headers),
        method=method
    ), timeout=20) as r:
        return r.status, json.loads(r.read().decode())

print("=== NORMAL ORDER DEMO ===")
print("Account:", os.environ["ACCOUNT_ID"])
print("Region:", region)
print("Order ID:", oid)

payload = {
    "orderId": oid,
    "productId": "PROD-001",
    "quantity": 2,
    "unitPrice": 150000
}

code, body = call("GET", "/health")
print("\nGET /health ->", code)
assert code == 200

print("\nRequest payload:")
print(json.dumps(payload, indent=2))

code, body = call("POST", "/orders", payload)
print("\nPOST /orders ->", code)
print(json.dumps(body, indent=2))
assert code == 202

print("\nWaiting for Consumer Lambda...")

for _ in range(30):
    item = ddb.get_item(
        Key={"orderId": oid},
        ConsistentRead=True
    ).get("Item")
    if item:
        break
    time.sleep(2)
else:
    raise RuntimeError("Order processing timeout")

code, body = call("GET", f"/orders/{oid}")
print("\nGET /orders/{id} ->", code)
print(json.dumps(body, indent=2))

assert code == 200
assert item["status"] == "PROCESSED"
assert int(item["processingCount"]) == 1
assert int(item["totalAmount"]) == 300000

print("\nDynamoDB processingCount:", item["processingCount"])
print("=== DEMO 1 PASS ===")
