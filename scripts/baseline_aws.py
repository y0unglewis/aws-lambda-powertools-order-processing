"""Triển khai, kiểm tra và dọn dẹp Baseline trên AWS Learner Lab.
Chạy trong CloudShell bằng quyền của phiên hiện tại; không tạo/sửa IAM role.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import time

from botocore.config import Config
from botocore.exceptions import ClientError
from botocore.session import get_session

PREFIX = "lambda-powertools-baseline"
TABLE = PREFIX + "-orders"
QUEUE = PREFIX + "-queue"
DLQ = PREFIX + "-dlq"
API_FN = PREFIX + "-api"
CONSUMER = PREFIX + "-consumer"
HTTP_API = PREFIX + "-http-api"
ROUTES = ("GET /health", "POST /orders", "GET /orders/{orderId}")
TAGS = {"Project": "lambda-powertools-order-processing", "Owner": "y0unglewis",
        "Environment": "lab", "Variant": "baseline"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def missing(call, codes):
    try:
        return call()
    except ClientError as error:
        if error.response["Error"]["Code"] in codes:
            return None
        raise


def pages(client, operation, field, **kwargs):
    return [item for page in client.get_paginator(operation).paginate(**kwargs)
            for item in page.get(field, [])]


def wait_until(call, predicate, label, attempts=60):
    for _ in range(attempts):
        result = call()
        if predicate(result):
            return result
        time.sleep(3)
    raise RuntimeError(f"Timeout: {label}")


class Baseline:
    def __init__(self, account, region):
        self.account = account
        self.region = region
        session = get_session()
        config = Config(retries={"total_max_attempts": 1})
        def client(service):
            return session.create_client(service, region_name=region, config=config)
        actual = client("sts").get_caller_identity()["Account"]
        require(actual == account, f"Sai account: {actual}")
        self.ddb = client("dynamodb")
        self.sqs = client("sqs")
        self.lam = client("lambda")
        self.api = client("apigatewayv2")
        self.logs = client("logs")
        print(f"Time: {datetime.now(timezone.utc).isoformat()}\nAccount ID: {account}\nRegion: {region}", flush=True)

    def arn(self, service, resource):
        return f"arn:aws:{service}:{self.region}:{self.account}:{resource}"

    def queue_url(self, name):
        result = missing(lambda: self.sqs.get_queue_url(QueueName=name),
                         {"AWS.SimpleQueueService.NonExistentQueue", "QueueDoesNotExist"})
        return result["QueueUrl"] if result else None

    def table(self):
        result = missing(lambda: self.ddb.describe_table(TableName=TABLE),
                         {"ResourceNotFoundException"})
        return result["Table"] if result else None

    def function(self, name):
        return missing(lambda: self.lam.get_function(FunctionName=name),
                       {"ResourceNotFoundException"})

    def inventory(self):
        apis = [a for a in pages(self.api, "get_apis", "Items") if a["Name"] == HTTP_API]
        require(len(apis) <= 1, "Có nhiều API cùng tên; dừng để kiểm tra thủ công.")
        groups = [g for g in pages(self.logs, "describe_log_groups", "logGroups",
                   logGroupNamePrefix="/aws/lambda/" + PREFIX)
                  if g["logGroupName"] in {"/aws/lambda/" + API_FN, "/aws/lambda/" + CONSUMER}]
        return {"table": self.table(), "queue": self.queue_url(QUEUE),
                "dlq": self.queue_url(DLQ), "api_fn": self.function(API_FN),
                "consumer": self.function(CONSUMER), "api": apis[0] if apis else None,
                "logs": groups}

    def owned(self, tags, label):
        require(all(tags.get(k) == v for k, v in TAGS.items()), f"Tags không khớp: {label}")

    def validate_owners(self, inv):
        if inv["table"]:
            tags = self.ddb.list_tags_of_resource(ResourceArn=inv["table"]["TableArn"])["Tags"]
            self.owned({t["Key"]: t["Value"] for t in tags}, TABLE)
        for key in ("queue", "dlq"):
            if inv[key]:
                self.owned(self.sqs.list_queue_tags(QueueUrl=inv[key]).get("Tags", {}), key)
        for key in ("api_fn", "consumer"):
            if inv[key]:
                self.owned(inv[key].get("Tags", {}), key)
        if inv["api"]:
            self.owned(inv["api"].get("Tags", {}), HTTP_API)

    def deploy(self, artifacts):
        inv = self.inventory()
        require(not any(inv.values()), "Tài nguyên đã tồn tại. Không ghi đè; dùng verify hoặc cleanup có kiểm soát.")
        packages = {name: (artifacts / f"baseline-{name}.zip").read_bytes()
                    for name in ("api", "consumer")}
        for name, data in packages.items():
            require(0 < len(data) < 50 * 1024 * 1024, f"ZIP không hợp lệ/kích thước quá lớn: {name}")
        print("Tạo DynamoDB", flush=True)
        self.ddb.create_table(TableName=TABLE, BillingMode="PAY_PER_REQUEST",
            AttributeDefinitions=[{"AttributeName": "orderId", "AttributeType": "S"}],
            KeySchema=[{"AttributeName": "orderId", "KeyType": "HASH"}],
            Tags=[{"Key": k, "Value": v} for k, v in TAGS.items()])
        self.ddb.get_waiter("table_exists").wait(TableName=TABLE)
        print("Tạo SQS Standard và DLQ", flush=True)
        attrs = {"VisibilityTimeout": "60", "DelaySeconds": "0",
                 "ReceiveMessageWaitTimeSeconds": "20", "SqsManagedSseEnabled": "true"}
        dlq_url = self.sqs.create_queue(QueueName=DLQ,
            Attributes={**attrs, "MessageRetentionPeriod": "1209600"}, tags=TAGS)["QueueUrl"]
        time.sleep(2)
        queue_url = self.sqs.create_queue(QueueName=QUEUE, Attributes={**attrs,
            "MessageRetentionPeriod": "345600", "RedrivePolicy": json.dumps({
                "deadLetterTargetArn": self.arn("sqs", DLQ), "maxReceiveCount": "5"})}, tags=TAGS)["QueueUrl"]
        time.sleep(2)
        self.sqs.set_queue_attributes(QueueUrl=dlq_url, Attributes={"RedriveAllowPolicy": json.dumps({
            "redrivePermission": "byQueue", "sourceQueueArns": [self.arn("sqs", QUEUE)]})})
        print("Tạo Lambda và CloudWatch Log Groups", flush=True)
        for name, package, concurrency in ((API_FN, "api", 2), (CONSUMER, "consumer", 5)):
            self.logs.create_log_group(logGroupName="/aws/lambda/" + name, tags=TAGS)
            env = {"ORDERS_TABLE_NAME": TABLE}
            if package == "api":
                env["ORDERS_QUEUE_URL"] = queue_url
            self.lam.create_function(FunctionName=name, Runtime="nodejs22.x",
                Role=f"arn:aws:iam::{self.account}:role/LabRole", Handler="index.handler",
                Code={"ZipFile": packages[package]}, Timeout=10, MemorySize=256,
                Architectures=["x86_64"], Environment={"Variables": env}, Tags=TAGS)
            self.lam.get_waiter("function_active_v2").wait(FunctionName=name)
            self.lam.put_function_concurrency(FunctionName=name, ReservedConcurrentExecutions=concurrency)
        print("Tạo Event Source Mapping (Disabled đến khi kiểm tra xong)", flush=True)
        mapping = self.lam.create_event_source_mapping(FunctionName=CONSUMER,
            EventSourceArn=self.arn("sqs", QUEUE), Enabled=False, BatchSize=5,
            MaximumBatchingWindowInSeconds=0, ScalingConfig={"MaximumConcurrency": 5})["UUID"]
        wait_until(lambda: self.lam.get_event_source_mapping(UUID=mapping),
                   lambda x: x["State"] == "Disabled", "mapping disabled")
        print("Tạo HTTP API, IAM routes và stage", flush=True)
        api_id = self.api.create_api(Name=HTTP_API, ProtocolType="HTTP", Tags=TAGS)["ApiId"]
        integration = self.api.create_integration(ApiId=api_id, IntegrationType="AWS_PROXY",
            IntegrationUri=self.arn("lambda", "function:" + API_FN), PayloadFormatVersion="2.0")["IntegrationId"]
        for route in ROUTES:
            self.api.create_route(ApiId=api_id, RouteKey=route, AuthorizationType="AWS_IAM",
                                  Target="integrations/" + integration)
        self.lam.add_permission(FunctionName=API_FN, StatementId="baseline-api-" + api_id,
            Action="lambda:InvokeFunction", Principal="apigateway.amazonaws.com",
            SourceArn=self.arn("execute-api", api_id + "/$default/*/*"), SourceAccount=self.account)
        self.api.create_stage(ApiId=api_id, StageName="$default", AutoDeploy=True, Tags=TAGS)
        self.verify(expect_disabled=True)
        self.lam.update_event_source_mapping(UUID=mapping, Enabled=True)
        wait_until(lambda: self.lam.get_event_source_mapping(UUID=mapping),
                   lambda x: x["State"] == "Enabled", "mapping enabled")
        self.verify()
        print("DEPLOY PASS — cần chạy kiểm thử HTTP/E2E riêng.")

    def verify(self, expect_disabled=False):
        inv = self.inventory()
        require(all(inv.values()) and len(inv["logs"]) == 2, "Thiếu tài nguyên Baseline")
        self.validate_owners(inv)
        table = inv["table"]
        require(table["TableStatus"] == "ACTIVE" and table["KeySchema"] == [{"AttributeName": "orderId", "KeyType": "HASH"}]
                and table.get("BillingModeSummary", {}).get("BillingMode") == "PAY_PER_REQUEST", "Sai cấu hình DynamoDB")
        require(table.get("SSEDescription", {}).get("SSEType", "AES256") == "AES256" or not table.get("SSEDescription"),
                "Kiểm tra encryption DynamoDB")
        print("DynamoDB: PASS (AWS-owned encryption mặc định nếu không có SSEDescription)")
        for key, retention in (("queue", "345600"), ("dlq", "1209600")):
            attrs = self.sqs.get_queue_attributes(QueueUrl=inv[key], AttributeNames=["All"])["Attributes"]
            require(all(attrs.get(k) == v for k, v in {"VisibilityTimeout": "60",
                "DelaySeconds": "0", "ReceiveMessageWaitTimeSeconds": "20", "SqsManagedSseEnabled": "true",
                "MessageRetentionPeriod": retention}.items()) and attrs.get("FifoQueue", "false") == "false", f"Sai cấu hình {key}")
            if key == "queue":
                policy = json.loads(attrs["RedrivePolicy"])
                require(policy["deadLetterTargetArn"] == self.arn("sqs", DLQ) and int(policy["maxReceiveCount"]) == 5, "Sai redrive policy")
            else:
                policy = json.loads(attrs["RedriveAllowPolicy"])
                require(policy["redrivePermission"] == "byQueue" and policy["sourceQueueArns"] == [self.arn("sqs", QUEUE)], "Sai DLQ allow policy")
            print(f"{key}: PASS")
        for key, name, concurrency in (("api_fn", API_FN, 2), ("consumer", CONSUMER, 5)):
            cfg = inv[key]["Configuration"]
            env = {"ORDERS_TABLE_NAME": TABLE}
            if key == "api_fn":
                env["ORDERS_QUEUE_URL"] = inv["queue"]
            require(cfg["Runtime"] == "nodejs22.x" and cfg["Handler"] == "index.handler"
                and cfg["Timeout"] == 10 and cfg["MemorySize"] == 256 and cfg["Architectures"] == ["x86_64"]
                and cfg["Role"] == f"arn:aws:iam::{self.account}:role/LabRole"
                and cfg.get("Environment", {}).get("Variables") == env
                and cfg["State"] == "Active" and cfg.get("LastUpdateStatus", "Successful") == "Successful"
                and self.lam.get_function_concurrency(FunctionName=name).get("ReservedConcurrentExecutions") == concurrency,
                f"Sai cấu hình {name}")
            require(missing(lambda: self.lam.get_function_url_config(FunctionName=name), {"ResourceNotFoundException"}) is None, "Function URL không được bật")
            print(f"{name}: PASS")
        mappings = pages(self.lam, "list_event_source_mappings", "EventSourceMappings", FunctionName=CONSUMER)
        require(len(mappings) == 1, "Sai số mapping")
        mapping = mappings[0]
        require(mapping["State"] == ("Disabled" if expect_disabled else "Enabled")
            and mapping["EventSourceArn"] == self.arn("sqs", QUEUE) and mapping["BatchSize"] == 5
            and mapping["MaximumBatchingWindowInSeconds"] == 0 and mapping["ScalingConfig"]["MaximumConcurrency"] == 5
            and not mapping.get("FunctionResponseTypes"), "Sai cấu hình mapping")
        print(f"Mapping: PASS ({mapping['State']})")
        api = inv["api"]
        api_id = api["ApiId"]
        integrations = pages(self.api, "get_integrations", "Items", ApiId=api_id)
        require(len(integrations) == 1, "Sai số integration")
        integration = integrations[0]
        require(api["ProtocolType"] == "HTTP" and not api.get("DisableExecuteApiEndpoint")
            and integration["IntegrationType"] == "AWS_PROXY" and integration["PayloadFormatVersion"] == "2.0"
            and integration["IntegrationUri"] == self.arn("lambda", "function:" + API_FN), "Sai integration")
        routes = pages(self.api, "get_routes", "Items", ApiId=api_id)
        require(len(routes) == len(ROUTES) and {r["RouteKey"] for r in routes} == set(ROUTES)
            and all(r["AuthorizationType"] == "AWS_IAM" and r["Target"] == "integrations/" + integration["IntegrationId"] for r in routes), "Sai routes")
        stage = self.api.get_stage(ApiId=api_id, StageName="$default")
        require(stage["AutoDeploy"], "Stage chưa bật auto-deploy")
        policy = json.loads(self.lam.get_policy(FunctionName=API_FN)["Policy"])
        require(any(st.get("Sid") == "baseline-api-" + api_id
            and st.get("Effect") == "Allow" and st.get("Principal", {}).get("Service") == "apigateway.amazonaws.com"
            and st.get("Action") == "lambda:InvokeFunction"
            and st.get("Condition", {}).get("ArnLike", {}).get("AWS:SourceArn") == self.arn("execute-api", api_id + "/$default/*/*")
            and st.get("Condition", {}).get("StringEquals", {}).get("AWS:SourceAccount") == self.account
            for st in policy.get("Statement", [])), "Sai Lambda invoke permission")
        print(f"HTTP API: PASS — {api['ApiEndpoint']}")
        print("CloudWatch: PASS (2 log groups tồn tại)")
        print("VERIFY PASS — kiểm tra cấu hình, không thay thế HTTP/E2E tests.")

    def cleanup(self, apply, include_legacy_logs):
        inv = self.inventory()
        self.validate_owners(inv)
        mappings = pages(self.lam, "list_event_source_mappings", "EventSourceMappings", EventSourceArn=self.arn("sqs", QUEUE))
        require(all(m["FunctionArn"] == self.arn("lambda", "function:" + CONSUMER) for m in mappings), "Queue có mapping ngoài project")
        if inv["consumer"]:
            all_mappings = pages(self.lam, "list_event_source_mappings", "EventSourceMappings", FunctionName=CONSUMER)
            require({m["UUID"] for m in all_mappings} == {m["UUID"] for m in mappings}, "Consumer có mapping ngoài project")
        if inv["api_fn"]:
            require(not pages(self.lam, "list_event_source_mappings", "EventSourceMappings", FunctionName=API_FN), "API Lambda có mapping ngoài thiết kế")
        if inv["dlq"]:
            sources = pages(self.sqs, "list_dead_letter_source_queues", "queueUrls", QueueUrl=inv["dlq"])
            require(all(url == inv["queue"] for url in sources), "DLQ có source queue ngoài project")
        groups = []
        skipped = []
        for group in inv["logs"]:
            name = group["logGroupName"]
            tags = self.logs.list_tags_for_resource(resourceArn=(group.get("logGroupArn") or group["arn"].removesuffix(":*"))).get("tags", {})
            if all(tags.get(k) == v for k, v in TAGS.items()):
                groups.append(name)
            elif not tags and include_legacy_logs and inv["api_fn" if name.endswith("-api") else "consumer"]:
                groups.append(name)
            else:
                skipped.append(name)
        print("CLEANUP PLAN (xóa dữ liệu thật của Baseline khi --apply):")
        print(json.dumps({"resources": [k for k in ("api", "api_fn", "consumer", "queue", "dlq", "table") if inv[k]],
                          "mappings": [m["UUID"] for m in mappings], "logGroups": groups, "skippedLogGroups": skipped}, indent=2))
        require(not skipped, "Log group chưa xác minh ownership; dừng cleanup. Xem README.")
        if not apply:
            print("Dry run — chưa thay đổi tài nguyên.")
            return
        # Chặn request mới trước, sau đó dừng poller và xóa đúng tài nguyên đã kiểm tra.
        if inv["api"]:
            self.api.delete_api(ApiId=inv["api"]["ApiId"])
        for mapping in mappings:
            uid = mapping["UUID"]
            if mapping["State"] != "Disabled":
                self.lam.update_event_source_mapping(UUID=uid, Enabled=False)
            wait_until(lambda: self.lam.get_event_source_mapping(UUID=uid), lambda x: x["State"] == "Disabled", "disable mapping")
            self.lam.delete_event_source_mapping(UUID=uid)
            wait_until(lambda: missing(lambda: self.lam.get_event_source_mapping(UUID=uid), {"ResourceNotFoundException"}), lambda x: x is None, "delete mapping")
        for key, name in (("consumer", CONSUMER), ("api_fn", API_FN)):
            if inv[key]:
                self.lam.delete_function(FunctionName=name)
        for key in ("queue", "dlq"):
            if inv[key]:
                self.sqs.delete_queue(QueueUrl=inv[key])
        if inv["table"]:
            self.ddb.delete_table(TableName=TABLE)
            self.ddb.get_waiter("table_not_exists").wait(TableName=TABLE)
        for group in groups:
            self.logs.delete_log_group(logGroupName=group)
        wait_until(self.inventory, lambda x: not any(x.values()), "verify cleanup")
        print("CLEANUP PASS — không còn tài nguyên Baseline theo tên đã kiểm tra.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["deploy", "verify", "cleanup"])
    parser.add_argument("--account", required=True, help="Account ID đã kiểm tra trong Learner Lab")
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--artifacts", type=Path, default=Path("artifacts/baseline"))
    parser.add_argument("--expect-disabled", action="store_true")
    parser.add_argument("--apply", action="store_true", help="Cho phép tạo/xóa thật, không dùng với verify")
    parser.add_argument("--include-legacy-logs", action="store_true", help="Chỉ dùng nếu log groups cũ không có tags và đã xác minh nguồn gốc")
    args = parser.parse_args()
    require(len(args.account) == 12 and args.account.isdigit(), "Account ID không hợp lệ")
    require(args.action != "deploy" or args.apply, "Deploy cần --apply và account/region đã xác minh")
    lab = Baseline(args.account, args.region)
    if args.action == "deploy":
        lab.deploy(args.artifacts)
    elif args.action == "verify":
        lab.verify(args.expect_disabled)
    else:
        lab.cleanup(args.apply, args.include_legacy_logs)


if __name__ == "__main__":
    main()
