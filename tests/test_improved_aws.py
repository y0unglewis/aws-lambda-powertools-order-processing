import argparse
import base64
import hashlib
import io
import json
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path

from scripts import improved_aws as mod

REPO_ROOT = Path(__file__).resolve().parent.parent
ACCOUNT = "507796976785"
REGION = "us-east-1"
GIT_SHA = "51bd6381234567890abcdef1234567890abcdef1"
PREFIX = mod.DEFAULT_PREFIX
NAMES = mod.resource_names(PREFIX)
DEFAULT_CODE_SHA = "E5vAYjy521dB+85th5pxgB0tswSX4xJ9ujPXIuuD14I="


def make_zip_bytes(label, extra_files=None):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("index.js", f"exports.handler = async () => ({{ ok: '{label}' }});\n")
        for rel, content in (extra_files or {}).items():
            zf.writestr(rel, content)
    return buf.getvalue()


def b64_sha256(data):
    return base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")


def make_fake_aws_key():
    # Ghép chuỗi tại runtime để không hardcode mẫu credential trong source.
    return "".join(["AK", "IA", "0123456789", "ABCDEF"])


def seed_fake_repo(root_path, include_artifacts=True):
    root = Path(root_path)
    for rel in mod.SECRET_SCAN_REQUIRED_DIRS:
        folder = root / rel
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "clean.txt").write_text("clean content\n", encoding="utf-8")
    (root / "package.json").write_text('{"name":"mock-repo"}\n', encoding="utf-8")
    art = root / "artifacts" / "improved"
    api_sha = DEFAULT_CODE_SHA
    con_sha = DEFAULT_CODE_SHA
    if include_artifacts:
        art.mkdir(parents=True, exist_ok=True)
        api_zip = make_zip_bytes("api")
        con_zip = make_zip_bytes("consumer")
        (art / "improved-api.zip").write_bytes(api_zip)
        (art / "improved-consumer.zip").write_bytes(con_zip)
        api_sha = b64_sha256(api_zip)
        con_sha = b64_sha256(con_zip)
    return root, art, api_sha, con_sha


def make_args(phase="preflight", apply=False, **overrides):
    need_hashes = phase in ("verify", "security-audit")
    defaults = {
        "account": ACCOUNT,
        "region": REGION,
        "phase": phase,
        "prefix": PREFIX,
        "git_sha": GIT_SHA if phase == "deploy" else None,
        "artifacts": "artifacts/improved",
        "api_zip_sha256_base64": DEFAULT_CODE_SHA if need_hashes else None,
        "consumer_zip_sha256_base64": DEFAULT_CODE_SHA if need_hashes else None,
        "manifest": ".w3-09-improved-manifest.json",
        "monitoring_manifest": None,
        "migration_snapshot": None,
        "repo_root": ".",
        "allow_existing_update": False,
        "enable_mapping": False,
        "expect_enabled": False,
        "apply": apply,
        "confirm_data_destruction": False,
        "confirm_adopt_log_groups": False,
        "evidence_saved_ref": None,
        "require_artifacts": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def make_error(code, message="err"):
    return mod.ClientError({"Error": {"Code": code, "Message": message}}, "TestOp")


class FakePaginator:
    def __init__(self, pages):
        self._pages = pages

    def paginate(self, **kwargs):
        return list(self._pages)


class FakeWaiter:
    def wait(self, **kwargs):
        return None


class FakeImprovedAWS:
    def __init__(self, error_on=None, error_code="AccessDeniedException"):
        self.tables = {}
        self.table_tags = {}
        self.ttls = {}
        self.queues = {}
        self.queue_tags = {}
        self.queue_attrs = {}
        self.dlq_sources = None
        self.functions = {}
        self.function_tags = {}
        self.concurrency = {}
        self.account_concurrent_limit = 1000
        self.account_settings_override = None
        self.concurrency_queries = []
        self.function_urls = {}
        self.policies = {}
        self.mappings = {}
        self.apis = {}
        self.integrations = {}
        self.routes = {}
        self.stages = {}
        self.log_groups = {}
        self.log_tags = {}
        self.dashboards = {}
        self.alarms = {}
        self.alarm_tags = {}
        self.mutations = []
        self.error_on = error_on
        self.error_code = error_code

    def _maybe_error(self, op):
        if self.error_on == op:
            raise make_error(self.error_code, f"{op} failed")

    def seed_full_stack(self, region=REGION, account=ACCOUNT, api_sha=DEFAULT_CODE_SHA, con_sha=DEFAULT_CODE_SHA,
                        tagged_logs=True):
        names = NAMES
        for tname, pk in ((names["orders_table"], "orderId"), (names["idempotency_table"], "id")):
            tarn = f"arn:aws:dynamodb:{region}:{account}:table/{tname}"
            self.tables[tname] = {
                "TableName": tname,
                "TableArn": tarn,
                "TableStatus": "ACTIVE",
                "KeySchema": [{"AttributeName": pk, "KeyType": "HASH"}],
                "BillingModeSummary": {"BillingMode": "PAY_PER_REQUEST"},
            }
            self.table_tags[tarn] = [{"Key": k, "Value": v} for k, v in mod.IMPROVED_TAGS.items()]
        self.ttls[names["idempotency_table"]] = {"TimeToLiveStatus": "ENABLED", "AttributeName": "expiration"}

        q_url = f"https://sqs.{region}.amazonaws.com/{account}/{names['queue']}"
        dlq_url = f"https://sqs.{region}.amazonaws.com/{account}/{names['dlq']}"
        q_arn = f"arn:aws:sqs:{region}:{account}:{names['queue']}"
        dlq_arn = f"arn:aws:sqs:{region}:{account}:{names['dlq']}"
        self.queues[names["queue"]] = q_url
        self.queues[names["dlq"]] = dlq_url
        self.queue_tags[q_url] = dict(mod.IMPROVED_TAGS)
        self.queue_tags[dlq_url] = dict(mod.IMPROVED_TAGS)
        zero_counts = {k: "0" for k in mod.QUEUE_COUNT_ATTRS}
        self.queue_attrs[q_url] = {
            **zero_counts,
            "QueueArn": q_arn,
            "VisibilityTimeout": "60",
            "MessageRetentionPeriod": "345600",
            "SqsManagedSseEnabled": "true",
            "FifoQueue": "false",
            "RedrivePolicy": json.dumps({"deadLetterTargetArn": dlq_arn, "maxReceiveCount": "5"}),
        }
        self.queue_attrs[dlq_url] = {
            **zero_counts,
            "QueueArn": dlq_arn,
            "VisibilityTimeout": "60",
            "MessageRetentionPeriod": "1209600",
            "SqsManagedSseEnabled": "true",
            "FifoQueue": "false",
            "RedriveAllowPolicy": json.dumps({"redrivePermission": "byQueue", "sourceQueueArns": [q_arn]}),
        }

        role = f"arn:aws:iam::{account}:role/LabRole"
        for fn_name, conc, sha, env in (
            (names["api_fn"], 2, api_sha, {"ORDERS_TABLE_NAME": names["orders_table"], "ORDERS_QUEUE_URL": q_url}),
            (
                names["consumer_fn"],
                5,
                con_sha,
                {
                    "ORDERS_TABLE_NAME": names["orders_table"],
                    "IDEMPOTENCY_TABLE_NAME": names["idempotency_table"],
                    "POWERTOOLS_LOG_LEVEL": "INFO",
                    "ORDER_TEST_FAULT_MODE": "off",
                },
            ),
        ):
            farn = f"arn:aws:lambda:{region}:{account}:function:{fn_name}"
            self.functions[fn_name] = {
                "Configuration": {
                    "FunctionName": fn_name,
                    "FunctionArn": farn,
                    "Runtime": "nodejs22.x",
                    "Handler": "index.handler",
                    "Role": role,
                    "Timeout": 10,
                    "MemorySize": 256,
                    "State": "Active",
                    "LastUpdateStatus": "Successful",
                    "CodeSha256": sha,
                    "Environment": {"Variables": env},
                },
                "Tags": dict(mod.IMPROVED_TAGS),
            }
            self.function_tags[farn] = dict(mod.IMPROVED_TAGS)
            self.concurrency[fn_name] = conc

        self.mappings["uuid-1"] = {
            "UUID": "uuid-1",
            "FunctionArn": f"arn:aws:lambda:{region}:{account}:function:{names['consumer_fn']}",
            "EventSourceArn": q_arn,
            "State": "Disabled",
            "BatchSize": 5,
            "MaximumBatchingWindowInSeconds": 0,
            "ScalingConfig": {"MaximumConcurrency": 5},
            "FunctionResponseTypes": ["ReportBatchItemFailures"],
        }

        api_id = "api123"
        api_fn_arn = f"arn:aws:lambda:{region}:{account}:function:{names['api_fn']}"
        self.apis[api_id] = {
            "ApiId": api_id,
            "Name": names["http_api"],
            "ProtocolType": "HTTP",
            "ApiEndpoint": f"https://{api_id}.execute-api.{region}.amazonaws.com",
            "Tags": dict(mod.IMPROVED_TAGS),
        }
        self.integrations[api_id] = [{
            "IntegrationId": "int-1",
            "IntegrationType": "AWS_PROXY",
            "PayloadFormatVersion": "2.0",
            "IntegrationUri": api_fn_arn,
        }]
        self.routes[api_id] = [
            {"RouteKey": rk, "AuthorizationType": "AWS_IAM", "Target": "integrations/int-1"}
            for rk in mod.ROUTES
        ]
        self.stages[api_id] = {
            "StageName": "$default",
            "AutoDeploy": True,
            "DefaultRouteSettings": {"ThrottlingBurstLimit": 10, "ThrottlingRateLimit": 5.0},
            "RouteSettings": {},
        }
        self.policies[names["api_fn"]] = json.dumps({
            "Statement": [{
                "Effect": "Allow",
                "Principal": {"Service": "apigateway.amazonaws.com"},
                "Action": "lambda:InvokeFunction",
                "Condition": {
                    "ArnLike": {"AWS:SourceArn": f"arn:aws:execute-api:{region}:{account}:{api_id}/$default/*/*"},
                    "StringEquals": {"AWS:SourceAccount": account},
                },
            }]
        })

        for idx, lg in enumerate((names["api_log_group"], names["consumer_log_group"])):
            lg_arn = f"arn:aws:logs:{region}:{account}:log-group:{lg}"
            self.log_groups[lg] = {
                "logGroupName": lg,
                "logGroupArn": lg_arn,
                "retentionInDays": 7,
                "creationTime": 1700000000000 + idx,
                "storedBytes": 1024,
            }
            self.log_tags[lg_arn] = dict(mod.IMPROVED_TAGS) if tagged_logs else {}

        body, specs = mod.build_monitoring_specs(names, region, account)
        self.dashboards[names["dashboard"]] = json.dumps(body)
        for spec in specs:
            aarn = f"arn:aws:cloudwatch:{region}:{account}:alarm:{spec['AlarmName']}"
            self.alarms[spec["AlarmName"]] = {**spec, "AlarmArn": aarn, "StateValue": "OK"}
            self.alarm_tags[aarn] = [{"Key": k, "Value": v} for k, v in mod.ALARM_TAGS.items()]

    def session(self):
        parent = self

        class FakeSTS:
            def get_caller_identity(self):
                return {"Account": ACCOUNT}

        class FakeDDB:
            def describe_table(self, TableName):
                if TableName not in parent.tables:
                    raise make_error("ResourceNotFoundException")
                return {"Table": parent.tables[TableName]}

            def list_tags_of_resource(self, ResourceArn):
                return {"Tags": parent.table_tags.get(ResourceArn, [])}

            def create_table(self, TableName, KeySchema, Tags=None, **kwargs):
                parent._maybe_error("create_table")
                parent.mutations.append(("create_table", TableName))
                tarn = f"arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/{TableName}"
                parent.tables[TableName] = {
                    "TableName": TableName,
                    "TableArn": tarn,
                    "TableStatus": "ACTIVE",
                    "KeySchema": KeySchema,
                    "BillingModeSummary": {"BillingMode": "PAY_PER_REQUEST"},
                }
                parent.table_tags[tarn] = list(Tags or [])

            def delete_table(self, TableName):
                parent._maybe_error("delete_table")
                parent.mutations.append(("delete_table", TableName))
                table = parent.tables.pop(TableName, None)
                if table:
                    parent.table_tags.pop(table["TableArn"], None)

            def get_waiter(self, name):
                return FakeWaiter()

            def describe_time_to_live(self, TableName):
                return {"TimeToLiveDescription": parent.ttls.get(TableName, {"TimeToLiveStatus": "DISABLED"})}

            def update_time_to_live(self, TableName, TimeToLiveSpecification):
                parent.mutations.append(("update_time_to_live", TableName))
                parent.ttls[TableName] = {
                    "TimeToLiveStatus": "ENABLED" if TimeToLiveSpecification["Enabled"] else "DISABLED",
                    "AttributeName": TimeToLiveSpecification["AttributeName"],
                }

        class FakeSQS:
            def get_queue_url(self, QueueName):
                if QueueName not in parent.queues:
                    raise make_error("AWS.SimpleQueueService.NonExistentQueue")
                return {"QueueUrl": parent.queues[QueueName]}

            def list_queue_tags(self, QueueUrl):
                return {"Tags": parent.queue_tags.get(QueueUrl, {})}

            def get_queue_attributes(self, QueueUrl, AttributeNames):
                return {"Attributes": parent.queue_attrs.get(QueueUrl, {})}

            def create_queue(self, QueueName, Attributes, tags=None):
                parent._maybe_error("create_queue")
                parent.mutations.append(("create_queue", QueueName))
                url = f"https://sqs.{REGION}.amazonaws.com/{ACCOUNT}/{QueueName}"
                parent.queues[QueueName] = url
                parent.queue_tags[url] = dict(tags or {})
                parent.queue_attrs[url] = {
                    **{k: "0" for k in mod.QUEUE_COUNT_ATTRS},
                    "QueueArn": f"arn:aws:sqs:{REGION}:{ACCOUNT}:{QueueName}",
                    "FifoQueue": "false",
                    **Attributes,
                }
                return {"QueueUrl": url}

            def set_queue_attributes(self, QueueUrl, Attributes):
                parent.mutations.append(("set_queue_attributes", QueueUrl))
                parent.queue_attrs.setdefault(QueueUrl, {}).update(Attributes)

            def get_paginator(self, name):
                if name == "list_dead_letter_source_queues":
                    if parent.dlq_sources is not None:
                        q = list(parent.dlq_sources)
                    else:
                        q = [parent.queues[NAMES["queue"]]] if NAMES["queue"] in parent.queues else []
                    return FakePaginator([{"queueUrls": q}])
                return FakePaginator([{}])

            def delete_queue(self, QueueUrl):
                parent._maybe_error("delete_queue")
                parent.mutations.append(("delete_queue", QueueUrl))
                for k, v in list(parent.queues.items()):
                    if v == QueueUrl:
                        parent.queues.pop(k, None)
                parent.queue_attrs.pop(QueueUrl, None)
                parent.queue_tags.pop(QueueUrl, None)

            def purge_queue(self, QueueUrl):
                raise AssertionError("purge_queue bị cấm tuyệt đối!")

        class FakeLambda:
            def get_function(self, FunctionName):
                if FunctionName not in parent.functions:
                    raise make_error("ResourceNotFoundException")
                return parent.functions[FunctionName]

            def list_tags(self, Resource):
                return {"Tags": parent.function_tags.get(Resource, {})}

            def get_function_url_config(self, FunctionName):
                if FunctionName not in parent.function_urls:
                    raise make_error("ResourceNotFoundException")
                return parent.function_urls[FunctionName]

            def get_account_settings(self):
                parent._maybe_error("get_account_settings")
                if parent.account_settings_override is not None:
                    return parent.account_settings_override
                total_res = sum(v for v in parent.concurrency.values() if type(v) is int)
                return {
                    "AccountLimit": {
                        "ConcurrentExecutions": parent.account_concurrent_limit,
                        "UnreservedConcurrentExecutions": parent.account_concurrent_limit - total_res,
                    }
                }

            def get_function_concurrency(self, FunctionName):
                parent.concurrency_queries.append(FunctionName)
                if FunctionName == "RoleCreationFunction":
                    raise make_error("AccessDeniedException", "Explicit deny by Pvoclabs1 on RoleCreationFunction")
                val = parent.concurrency.get(FunctionName)
                return {"ReservedConcurrentExecutions": val} if val is not None else {}

            def put_function_concurrency(self, FunctionName, ReservedConcurrentExecutions):
                parent.mutations.append(("put_function_concurrency", FunctionName))
                parent.concurrency[FunctionName] = ReservedConcurrentExecutions

            def get_policy(self, FunctionName):
                if FunctionName not in parent.policies:
                    raise make_error("ResourceNotFoundException")
                return {"Policy": parent.policies[FunctionName]}

            def add_permission(self, FunctionName, StatementId, Action, Principal, SourceArn, SourceAccount):
                parent.mutations.append(("add_permission", FunctionName))
                parent.policies[FunctionName] = json.dumps({
                    "Statement": [{
                        "Sid": StatementId,
                        "Effect": "Allow",
                        "Principal": {"Service": Principal},
                        "Action": Action,
                        "Condition": {
                            "ArnLike": {"AWS:SourceArn": SourceArn},
                            "StringEquals": {"AWS:SourceAccount": SourceAccount},
                        },
                    }]
                })

            def create_function(self, FunctionName, Runtime, Role, Handler, Code, Timeout, MemorySize, Architectures, Environment, Tags):
                parent._maybe_error("create_function")
                parent.mutations.append(("create_function", FunctionName))
                farn = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{FunctionName}"
                code_sha = b64_sha256(Code["ZipFile"])
                parent.functions[FunctionName] = {
                    "Configuration": {
                        "FunctionName": FunctionName,
                        "FunctionArn": farn,
                        "Runtime": Runtime,
                        "Role": Role,
                        "Handler": Handler,
                        "Timeout": Timeout,
                        "MemorySize": MemorySize,
                        "State": "Active",
                        "LastUpdateStatus": "Successful",
                        "CodeSha256": code_sha,
                        "Environment": Environment,
                    },
                    "Tags": dict(Tags),
                }
                parent.function_tags[farn] = dict(Tags)
                return {"CodeSha256": code_sha}

            def update_function_code(self, FunctionName, ZipFile):
                parent.mutations.append(("update_function_code", FunctionName))
                code_sha = b64_sha256(ZipFile)
                parent.functions[FunctionName]["Configuration"]["CodeSha256"] = code_sha
                return {"CodeSha256": code_sha}

            def update_function_configuration(self, FunctionName, **kwargs):
                parent.mutations.append(("update_function_configuration", FunctionName))
                cfg = parent.functions[FunctionName]["Configuration"]
                cfg.update({k: v for k, v in kwargs.items() if k != "Environment"})
                if "Environment" in kwargs:
                    cfg["Environment"] = kwargs["Environment"]

            def delete_function(self, FunctionName):
                parent.mutations.append(("delete_function", FunctionName))
                parent.functions.pop(FunctionName, None)

            def get_waiter(self, name):
                return FakeWaiter()

            def get_paginator(self, name):
                if name == "list_functions":
                    return FakePaginator([{"Functions": [f["Configuration"] for f in parent.functions.values()]}])

                class _MappingPaginator:
                    def paginate(self_p, FunctionName=None, EventSourceArn=None):
                        items = list(parent.mappings.values())
                        if FunctionName is not None:
                            f_arn = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{FunctionName}"
                            items = [m for m in items if m["FunctionArn"] == f_arn]
                        if EventSourceArn is not None:
                            items = [m for m in items if m["EventSourceArn"] == EventSourceArn]
                        return [{"EventSourceMappings": items}]

                return _MappingPaginator()

            def create_event_source_mapping(self, FunctionName, EventSourceArn, Enabled, BatchSize, MaximumBatchingWindowInSeconds, ScalingConfig, FunctionResponseTypes):
                uid = "uuid-created"
                parent.mutations.append(("create_event_source_mapping", FunctionName))
                parent.mappings[uid] = {
                    "UUID": uid,
                    "FunctionArn": f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{FunctionName}",
                    "EventSourceArn": EventSourceArn,
                    "State": "Enabled" if Enabled else "Disabled",
                    "BatchSize": BatchSize,
                    "MaximumBatchingWindowInSeconds": MaximumBatchingWindowInSeconds,
                    "ScalingConfig": ScalingConfig,
                    "FunctionResponseTypes": list(FunctionResponseTypes),
                }
                return {"UUID": uid}

            def get_event_source_mapping(self, UUID):
                if UUID not in parent.mappings:
                    raise make_error("ResourceNotFoundException")
                return parent.mappings[UUID]

            def update_event_source_mapping(self, UUID, **kwargs):
                parent.mutations.append(("update_event_source_mapping", UUID))
                m = parent.mappings[UUID]
                if "Enabled" in kwargs:
                    m["State"] = "Enabled" if kwargs["Enabled"] else "Disabled"
                for k in ("BatchSize", "MaximumBatchingWindowInSeconds", "ScalingConfig", "FunctionResponseTypes"):
                    if k in kwargs:
                        m[k] = kwargs[k]

            def delete_event_source_mapping(self, UUID):
                parent.mutations.append(("delete_event_source_mapping", UUID))
                parent.mappings.pop(UUID, None)

        class FakeAPI:
            def get_paginator(self, name):
                if name == "get_apis":
                    return FakePaginator([{"Items": list(parent.apis.values())}])
                if name == "get_routes":
                    return _RoutesPaginator(parent)
                if name == "get_integrations":
                    return _IntegrationsPaginator(parent)
                return FakePaginator([{"Items": []}])

            def create_api(self, Name, ProtocolType, Tags):
                parent._maybe_error("create_api")
                parent.mutations.append(("create_api", Name))
                api_id = "api-new"
                parent.apis[api_id] = {
                    "ApiId": api_id,
                    "Name": Name,
                    "ProtocolType": ProtocolType,
                    "ApiEndpoint": f"https://{api_id}.execute-api.{REGION}.amazonaws.com",
                    "Tags": dict(Tags),
                }
                parent.routes[api_id] = []
                parent.integrations[api_id] = []
                return {"ApiId": api_id}

            def create_integration(self, ApiId, **kwargs):
                parent._maybe_error("create_integration")
                item = {
                    "IntegrationId": "int-1",
                    "IntegrationType": kwargs.get("IntegrationType", "AWS_PROXY"),
                    "PayloadFormatVersion": kwargs.get("PayloadFormatVersion", "2.0"),
                    "IntegrationUri": kwargs.get("IntegrationUri"),
                }
                parent.integrations.setdefault(ApiId, []).append(item)
                return {"IntegrationId": "int-1"}

            def create_route(self, ApiId, RouteKey, AuthorizationType, Target):
                parent.routes.setdefault(ApiId, []).append({
                    "RouteKey": RouteKey, "AuthorizationType": AuthorizationType, "Target": Target
                })

            def create_stage(self, ApiId, StageName, AutoDeploy, DefaultRouteSettings, Tags=None):
                parent.stages[ApiId] = {
                    "StageName": StageName,
                    "AutoDeploy": AutoDeploy,
                    "DefaultRouteSettings": DefaultRouteSettings,
                    "RouteSettings": {},
                }

            def update_stage(self, ApiId, StageName, AutoDeploy, DefaultRouteSettings):
                if ApiId not in parent.stages or parent.stages[ApiId].get("StageName") != StageName:
                    raise make_error("NotFoundException", f"Stage {StageName} not found for API {ApiId}")
                parent.stages[ApiId] = {
                    "StageName": StageName,
                    "AutoDeploy": AutoDeploy,
                    "DefaultRouteSettings": DefaultRouteSettings,
                    "RouteSettings": parent.stages[ApiId].get("RouteSettings", {}),
                }

            def get_stage(self, ApiId, StageName):
                if ApiId not in parent.stages or parent.stages[ApiId].get("StageName") != StageName:
                    raise make_error("NotFoundException", f"Stage {StageName} not found for API {ApiId}")
                return parent.stages[ApiId]

            def delete_api(self, ApiId):
                parent.mutations.append(("delete_api", ApiId))
                parent.apis.pop(ApiId, None)

        class _RoutesPaginator:
            def __init__(self, p):
                self._p = p

            def paginate(self, ApiId):
                return [{"Items": list(self._p.routes.get(ApiId, []))}]

        class _IntegrationsPaginator:
            def __init__(self, p):
                self._p = p

            def paginate(self, ApiId):
                return [{"Items": list(self._p.integrations.get(ApiId, []))}]

        class FakeLogs:
            def get_paginator(self, name):
                return FakePaginator([{"logGroups": list(parent.log_groups.values())}])

            def list_tags_for_resource(self, resourceArn):
                return {"tags": dict(parent.log_tags.get(resourceArn, {}))}

            def tag_resource(self, resourceArn, tags):
                parent._maybe_error("tag_resource")
                parent.mutations.append(("tag_resource", resourceArn))
                parent.log_tags.setdefault(resourceArn, {}).update(tags)

            def create_log_group(self, logGroupName, tags=None):
                parent.mutations.append(("create_log_group", logGroupName))
                lg_arn = f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:{logGroupName}"
                parent.log_groups[logGroupName] = {
                    "logGroupName": logGroupName,
                    "logGroupArn": lg_arn,
                    "creationTime": 1700000000000,
                    "storedBytes": 0,
                }
                parent.log_tags[lg_arn] = dict(tags or {})

            def put_retention_policy(self, logGroupName, retentionInDays):
                parent.mutations.append(("put_retention_policy", logGroupName))
                parent.log_groups[logGroupName]["retentionInDays"] = retentionInDays

            def delete_log_group(self, logGroupName):
                parent.mutations.append(("delete_log_group", logGroupName))
                parent.log_groups.pop(logGroupName, None)

        class FakeCW:
            def get_dashboard(self, DashboardName):
                if DashboardName not in parent.dashboards:
                    raise make_error("ResourceNotFound")
                return {"DashboardBody": parent.dashboards[DashboardName]}

            def put_dashboard(self, DashboardName, DashboardBody):
                parent._maybe_error("put_dashboard")
                parent.mutations.append(("put_dashboard", DashboardName))
                parent.dashboards[DashboardName] = DashboardBody
                return {"DashboardValidationMessages": []}

            def delete_dashboards(self, DashboardNames):
                for name in DashboardNames:
                    parent.mutations.append(("delete_dashboards", name))
                    parent.dashboards.pop(name, None)

            def describe_alarms(self, AlarmNames, AlarmTypes):
                return {"MetricAlarms": [parent.alarms[n] for n in AlarmNames if n in parent.alarms]}

            def list_tags_for_resource(self, ResourceARN):
                return {"Tags": parent.alarm_tags.get(ResourceARN, [])}

            def put_metric_alarm(self, Tags=None, **kwargs):
                name = kwargs["AlarmName"]
                is_update = name in parent.alarms
                if is_update and Tags is not None:
                    raise make_error("ValidationError", "Tags not allowed on update")
                parent.mutations.append(("put_metric_alarm", name))
                aarn = f"arn:aws:cloudwatch:{REGION}:{ACCOUNT}:alarm:{name}"
                parent.alarms[name] = {**kwargs, "AlarmArn": aarn, "StateValue": "OK"}
                if not is_update:
                    parent.alarm_tags[aarn] = list(Tags or [])

            def delete_alarms(self, AlarmNames):
                for name in AlarmNames:
                    parent.mutations.append(("delete_alarms", name))
                    parent.alarms.pop(name, None)

        clients = {
            "sts": FakeSTS(),
            "dynamodb": FakeDDB(),
            "sqs": FakeSQS(),
            "lambda": FakeLambda(),
            "apigatewayv2": FakeAPI(),
            "logs": FakeLogs(),
            "cloudwatch": FakeCW(),
        }

        class FakeSession:
            def client(self, service, config=None):
                return clients[service]

        return FakeSession()


class ImprovedAwsTests(unittest.TestCase):
    def test_real_repository_secret_scan_passes(self):
        result = mod.scan_repository_secrets(str(REPO_ROOT), require_artifacts=False)
        self.assertEqual(result["status"], "PASS", f"Secret scan trên repository thật phải PASS: {result}")
        self.assertEqual(result["hits"], [])
        self.assertGreater(result["scannedFiles"], 50)

    def test_secret_scanner_detects_zip_secret_and_reports_incomplete_without_printing_value(self):
        fake_secret = make_fake_aws_key()
        with tempfile.TemporaryDirectory() as tmp:
            root, art, _, _ = seed_fake_repo(tmp)
            bad_zip = make_zip_bytes("consumer", {"lib/config.js": f"const key = '{fake_secret}';\n"})
            (art / "improved-consumer.zip").write_bytes(bad_zip)
            result = mod.scan_repository_secrets(str(root), str(art), require_artifacts=True)
            self.assertEqual(result["status"], "FAIL")
            self.assertTrue(any("improved-consumer.zip" in h["path"] and "lib/config.js" in h["path"] for h in result["hits"]))
            self.assertNotIn(fake_secret, json.dumps(result))

        with tempfile.TemporaryDirectory() as empty_tmp:
            incomplete = mod.scan_repository_secrets(empty_tmp, require_artifacts=True)
            self.assertEqual(incomplete["status"], "INCOMPLETE")
            self.assertTrue(incomplete["missingRequiredDirs"])

    def test_preflight_and_security_audit_are_read_only_and_reject_apply(self):
        aws = FakeImprovedAWS()
        with tempfile.TemporaryDirectory() as tmp:
            root, art, api_sha, con_sha = seed_fake_repo(tmp)
            aws.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "chỉ đọc"):
                    mod.create_clients(make_args("preflight", apply=True), session=aws.session())
                with self.assertRaisesRegex(RuntimeError, "chỉ đọc"):
                    mod.create_clients(make_args("security-audit", apply=True), session=aws.session())

            buf = io.StringIO()
            with redirect_stdout(buf):
                args_pre = make_args(
                    "preflight", apply=False, artifacts=str(art),
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                mod.run_preflight(args_pre, mod.create_clients(args_pre, session=aws.session()))
            self.assertIn("W3-09 PREFLIGHT PASS", buf.getvalue())

            buf_sec = io.StringIO()
            with redirect_stdout(buf_sec):
                args_sec = make_args(
                    "security-audit", apply=False, repo_root=str(root), artifacts=str(art),
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                report = mod.run_security_audit(args_sec, mod.create_clients(args_sec, session=aws.session()))
            self.assertIn("W3-09 SECURITY AUDIT PASS", buf_sec.getvalue())
            self.assertEqual(report["totalReservedConcurrency"], 7)
            self.assertEqual(report["checks"]["apiGateway"]["throttlingConfigStatus"], "EXPLICIT_CONFIGURED")
            self.assertEqual(report["checks"]["apiGateway"]["liveThrottling429Test"], "NOT_RUN")
            self.assertEqual(report["checks"]["secretScan"]["status"], "PASS")
            self.assertIn("iam:PassRole", report["iamPassRoleRequirement"])
            self.assertIn("LabRole", report["labRoleLeastPrivilegeLimitation"])
            self.assertEqual(aws.mutations, [])

    def test_security_audit_detects_route_override_wrong_integration_consumer_policy_and_secret(self):
        fake_secret = make_fake_aws_key()
        with tempfile.TemporaryDirectory() as tmp:
            root, art, api_sha, con_sha = seed_fake_repo(tmp)
            aws = FakeImprovedAWS()
            aws.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            aws.function_urls[NAMES["api_fn"]] = {"FunctionUrl": "https://bad.example/"}
            aws.routes["api123"][0]["AuthorizationType"] = "NONE"
            aws.stages["api123"]["RouteSettings"] = {"POST /orders": {"ThrottlingBurstLimit": 50, "ThrottlingRateLimit": 20.0}}
            aws.integrations["api123"][0]["IntegrationUri"] = "arn:aws:lambda:us-east-1:507796976785:function:other-fn"
            aws.policies[NAMES["consumer_fn"]] = json.dumps({"Statement": [{"Effect": "Allow", "Principal": "*"}]})
            aws.concurrency[NAMES["consumer_fn"]] = 9
            (root / "src" / "leak.ts").write_text(f"const k = '{fake_secret}';\n", encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                args = make_args(
                    "security-audit", apply=False, repo_root=str(root), artifacts=str(art),
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                with self.assertRaisesRegex(RuntimeError, "SECURITY AUDIT FAIL"):
                    mod.run_security_audit(args, mod.create_clients(args, session=aws.session()))
            out = buf.getvalue()
            self.assertNotIn(fake_secret, out)
            self.assertIn("Route override POST /orders", out)
            self.assertIn("AWS_PROXY 2.0", out)
            self.assertIn("Consumer có resource policy", out)

    def test_migrate_logs_read_only_snapshot_controlled_adoption_and_blocked_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            snap = str(Path(tmp) / "w2-logs-snapshot.json")
            aws = FakeImprovedAWS()
            aws.seed_full_stack(tagged_logs=False)

            # 1) Dry-run chỉ đọc và lưu snapshot, 0 mutation.
            buf_dry = io.StringIO()
            with redirect_stdout(buf_dry):
                m_dry = make_args("migrate-logs", apply=False, migration_snapshot=snap)
                entries = mod.run_migrate_logs(m_dry, mod.create_clients(m_dry, session=aws.session()))
            self.assertEqual([e["decision"] for e in entries], ["ADOPTABLE", "ADOPTABLE"])
            self.assertEqual(aws.mutations, [])
            self.assertTrue(Path(snap).is_file())

            # 2) --apply thiếu xác nhận -> dừng, 0 mutation.
            with redirect_stdout(io.StringIO()):
                m_no = make_args("migrate-logs", apply=True, migration_snapshot=snap)
                with self.assertRaisesRegex(RuntimeError, "--confirm-adopt-log-groups"):
                    mod.run_migrate_logs(m_no, mod.create_clients(m_no, session=aws.session()))
            self.assertEqual(aws.mutations, [])

            # 3) --apply đủ điều kiện -> chỉ gắn tags, KHÔNG đổi retention, KHÔNG xóa.
            mig_record = str(Path(tmp) / "mig-record.json")
            buf_ok = io.StringIO()
            with redirect_stdout(buf_ok):
                m_ok = make_args(
                    "migrate-logs", apply=True, migration_record=mig_record, migration_snapshot=snap,
                    confirm_adopt_log_groups=True, evidence_saved_ref="evidence/week-03/W3-08/",
                )
                mod.run_migrate_logs(m_ok, mod.create_clients(m_ok, session=aws.session()))
            self.assertIn("MIGRATE-LOGS PASS", buf_ok.getvalue())
            self.assertEqual([op for op, _ in aws.mutations], ["tag_resource", "tag_resource"])

            # 4) Snapshot drift -> dừng, 0 mutation.
            aws2 = FakeImprovedAWS()
            aws2.seed_full_stack(tagged_logs=False)
            aws2.log_groups[NAMES["api_log_group"]]["creationTime"] = 9999999999
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "khác snapshot đã duyệt"):
                    mod.run_migrate_logs(m_ok, mod.create_clients(m_ok, session=aws2.session()))
            self.assertEqual(aws2.mutations, [])

            # 5) Log group có foreign tags -> BLOCKED, 0 mutation.
            aws3 = FakeImprovedAWS()
            aws3.seed_full_stack(tagged_logs=False)
            api_lg_arn = f"arn:aws:logs:{REGION}:{ACCOUNT}:log-group:{NAMES['api_log_group']}"
            aws3.log_tags[api_lg_arn] = {"Owner": "someone-else"}
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "BLOCKED"):
                    mod.run_migrate_logs(m_ok, mod.create_clients(m_ok, session=aws3.session()))
            self.assertEqual(aws3.mutations, [])

            # 6) AccessDenied khi gắn tag -> báo BLOCKED rõ ràng.
            aws4 = FakeImprovedAWS(error_on="tag_resource", error_code="AccessDeniedException")
            aws4.seed_full_stack(tagged_logs=False)
            buf_denied = io.StringIO()
            with redirect_stdout(buf_denied):
                with self.assertRaises(mod.ImprovedAwsAccessDeniedError):
                    mod.run_migrate_logs(m_ok, mod.create_clients(m_ok, session=aws4.session()))
            self.assertIn("W3-09 BLOCKED (Learner Lab)", buf_denied.getvalue())
            self.assertIn("logs:TagResource", buf_denied.getvalue())

    def test_pre_mutation_guards_block_concurrency_external_esm_and_external_dlq(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, art, api_sha, con_sha = seed_fake_repo(tmp)
            manifest = str(Path(tmp) / "m.json")
            d_args = make_args(
                "deploy", apply=True, artifacts=str(art), manifest=manifest,
                api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                allow_existing_update=True,
            )

            # 1) Tổng reserved concurrency toàn account > 10 -> dừng 0 mutation.
            aws_conc = FakeImprovedAWS()
            aws_conc.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            aws_conc.dashboards.clear()
            aws_conc.alarms.clear()
            aws_conc.functions["other-lab-fn"] = {
                "Configuration": {"FunctionName": "other-lab-fn", "FunctionArn": "arn:aws:lambda:us-east-1:507796976785:function:other-lab-fn"},
                "Tags": {},
            }
            aws_conc.concurrency["other-lab-fn"] = 4
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "vượt giới hạn Learner Lab"):
                    mod.run_deploy(d_args, mod.create_clients(d_args, session=aws_conc.session()), sleep_fn=lambda _: None)
            self.assertEqual(aws_conc.mutations, [])

            # 2) External ESM gắn vào source queue -> dừng 0 mutation.
            aws_esm = FakeImprovedAWS()
            aws_esm.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            aws_esm.dashboards.clear()
            aws_esm.alarms.clear()
            aws_esm.mappings["uuid-foreign"] = {
                "UUID": "uuid-foreign",
                "FunctionArn": f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:foreign-consumer",
                "EventSourceArn": f"arn:aws:sqs:{REGION}:{ACCOUNT}:{NAMES['queue']}",
                "State": "Enabled",
            }
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "Event Source Mapping"):
                    mod.run_deploy(d_args, mod.create_clients(d_args, session=aws_esm.session()), sleep_fn=lambda _: None)
            self.assertEqual(aws_esm.mutations, [])

            # 3) External source queue trỏ vào DLQ -> dừng 0 mutation.
            aws_dlq = FakeImprovedAWS()
            aws_dlq.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            aws_dlq.dashboards.clear()
            aws_dlq.alarms.clear()
            aws_dlq.dlq_sources = [aws_dlq.queues[NAMES["queue"]], f"https://sqs.{REGION}.amazonaws.com/{ACCOUNT}/foreign-queue"]
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "source queue ngoài project"):
                    mod.run_deploy(d_args, mod.create_clients(d_args, session=aws_dlq.session()), sleep_fn=lambda _: None)
            self.assertEqual(aws_dlq.mutations, [])

    def test_deploy_dry_run_and_apply_full_stack_with_idempotent_update_and_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, art, api_sha, con_sha = seed_fake_repo(tmp)
            manifest = str(Path(tmp) / "manifest.json")

            aws = FakeImprovedAWS()
            dry_buf = io.StringIO()
            with redirect_stdout(dry_buf):
                d_dry = make_args(
                    "deploy", apply=False, artifacts=str(art), manifest=manifest,
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                mod.run_deploy(d_dry, mod.create_clients(d_dry, session=aws.session()), sleep_fn=lambda _: None)
            self.assertIn("W3-09 DEPLOY DRY-RUN", dry_buf.getvalue())
            self.assertEqual(aws.mutations, [])
            self.assertFalse(Path(manifest).exists())

            with redirect_stdout(io.StringIO()):
                d_apply = make_args(
                    "deploy", apply=True, artifacts=str(art), manifest=manifest,
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                mod.run_deploy(d_apply, mod.create_clients(d_apply, session=aws.session()), sleep_fn=lambda _: None)

            # Tài nguyên đã tồn tại -> deploy không có --allow-existing-update phải dừng (0 mutation).
            aws.mutations.clear()
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "--allow-existing-update"):
                    mod.run_deploy(d_apply, mod.create_clients(d_apply, session=aws.session()), sleep_fn=lambda _: None)
            self.assertEqual(aws.mutations, [])

            # Có --allow-existing-update -> cập nhật idempotent.
            with redirect_stdout(io.StringIO()):
                d_update = make_args(
                    "deploy", apply=True, artifacts=str(art), manifest=manifest,
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                    allow_existing_update=True,
                )
                mod.run_deploy(d_update, mod.create_clients(d_update, session=aws.session()), sleep_fn=lambda _: None)
            saved = json.loads(Path(manifest).read_text(encoding="utf-8"))
            self.assertEqual(saved["status"], "COMPLETE")
            self.assertEqual(saved["gitSha"], GIT_SHA)
            self.assertTrue(saved["deployedResources"]["dashboard"])
            self.assertEqual(len(saved["deployedResources"]["alarms"]), 2)
            self.assertTrue(saved["existingResourcesAdopted"]["orders_table"])
            self.assertTrue(saved["createdResources"]["orders_table"])

            v_buf = io.StringIO()
            with redirect_stdout(v_buf):
                v_args = make_args(
                    "verify", apply=False,
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                mod.run_verify(v_args, mod.create_clients(v_args, session=aws.session()))
            self.assertIn("W3-09 VERIFY PASS", v_buf.getvalue())

    def test_partial_deploy_checkpoints_before_child_resources_and_resumes_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, art, api_sha, con_sha = seed_fake_repo(tmp)
            manifest = str(Path(tmp) / "manifest.json")
            aws = FakeImprovedAWS(error_on="create_integration", error_code="ServiceUnavailable")
            d_args = make_args(
                "deploy", apply=True, artifacts=str(art), manifest=manifest,
                api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
            )
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(RuntimeError):
                    mod.run_deploy(d_args, mod.create_clients(d_args, session=aws.session()), sleep_fn=lambda _: None)
            partial = json.loads(Path(manifest).read_text(encoding="utf-8"))
            self.assertEqual(partial["status"], "PARTIAL")
            # HTTP API đã được checkpoint ngay sau create_api trước khi create_integration thất bại.
            self.assertTrue(partial["deployedResources"]["http_api"])
            self.assertTrue(partial["createdResources"]["http_api"])

            # Resume với --allow-existing-update -> reconcile đầy đủ integration, routes, permission, stage rồi mới COMPLETE.
            aws.error_on = None
            d_resume = make_args(
                "deploy", apply=True, artifacts=str(art), manifest=manifest,
                api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                allow_existing_update=True,
            )
            with redirect_stdout(io.StringIO()):
                mod.run_deploy(d_resume, mod.create_clients(d_resume, session=aws.session()), sleep_fn=lambda _: None)
            self.assertEqual(json.loads(Path(manifest).read_text(encoding="utf-8"))["status"], "COMPLETE")

            # Xác minh thực tế các tài nguyên con của HTTP API sau resume (không chỉ kiểm tra manifest.status).
            api_id = next(iter(aws.apis))
            api_fn_arn = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{NAMES['api_fn']}"
            self.assertEqual(len(aws.integrations[api_id]), 1)
            self.assertEqual(aws.integrations[api_id][0]["IntegrationType"], "AWS_PROXY")
            self.assertEqual(aws.integrations[api_id][0]["PayloadFormatVersion"], "2.0")
            self.assertEqual(aws.integrations[api_id][0]["IntegrationUri"], api_fn_arn)
            self.assertEqual(sorted(r["RouteKey"] for r in aws.routes[api_id]), sorted(mod.ROUTES))
            self.assertTrue(all(r["AuthorizationType"] == "AWS_IAM" and r["Target"] == "integrations/int-1"
                                for r in aws.routes[api_id]))
            self.assertIn(NAMES["api_fn"], aws.policies)
            pol_stmt = json.loads(aws.policies[NAMES["api_fn"]])["Statement"][0]
            self.assertEqual(pol_stmt["Condition"]["ArnLike"]["AWS:SourceArn"],
                             f"arn:aws:execute-api:{REGION}:{ACCOUNT}:{api_id}/$default/*/*")
            self.assertIn(api_id, aws.stages)
            self.assertEqual(aws.stages[api_id]["StageName"], "$default")
            self.assertEqual(aws.stages[api_id]["DefaultRouteSettings"],
                             {"ThrottlingBurstLimit": 10, "ThrottlingRateLimit": 5.0})

    def test_resume_http_api_blocks_on_foreign_route_or_conflicting_integration(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, art, api_sha, con_sha = seed_fake_repo(tmp)
            manifest = str(Path(tmp) / "manifest.json")
            aws = FakeImprovedAWS()
            aws.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            aws.dashboards.clear()
            aws.alarms.clear()
            aws.routes["api123"].append({"RouteKey": "GET /foreign", "AuthorizationType": "NONE", "Target": "integrations/int-1"})
            d_args = make_args(
                "deploy", apply=True, artifacts=str(art), manifest=manifest,
                api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                allow_existing_update=True,
            )
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "BLOCKED.*route ngoài thiết kế"):
                    mod.run_deploy(d_args, mod.create_clients(d_args, session=aws.session()), sleep_fn=lambda _: None)
            self.assertEqual(json.loads(Path(manifest).read_text(encoding="utf-8"))["status"], "PARTIAL")

    def test_cleanup_blocks_non_empty_queue_and_resumes_interrupted_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, art, api_sha, con_sha = seed_fake_repo(tmp)
            manifest = str(Path(tmp) / "manifest.json")
            aws = FakeImprovedAWS()
            with redirect_stdout(io.StringIO()):
                d_args = make_args(
                    "deploy", apply=True, artifacts=str(art), manifest=manifest,
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                mod.run_deploy(d_args, mod.create_clients(d_args, session=aws.session()), sleep_fn=lambda _: None)

            # 1) Queue không rỗng -> chặn cleanup trước mutation đầu tiên, KHÔNG in CLEANUP PASS, KHÔNG purge.
            aws.mutations.clear()
            q_url = aws.queues[NAMES["queue"]]
            aws.queue_attrs[q_url]["ApproximateNumberOfMessages"] = "1"
            buf_non_empty = io.StringIO()
            c_yes = make_args(
                "cleanup", apply=True, manifest=manifest,
                confirm_data_destruction=True, evidence_saved_ref="evidence/week-03/W3-09/",
            )
            with redirect_stdout(buf_non_empty):
                with self.assertRaisesRegex(RuntimeError, "chưa rỗng"):
                    mod.run_cleanup(c_yes, mod.create_clients(c_yes, session=aws.session()), sleep_fn=lambda _: None)
            self.assertNotIn("CLEANUP PASS", buf_non_empty.getvalue())
            self.assertEqual(aws.mutations, [])

            # 2) Queue rỗng trở lại nhưng lỗi giữa chừng ở delete_table -> lưu CLEANUP_IN_PROGRESS rồi resume thành CLEANED.
            aws.queue_attrs[q_url]["ApproximateNumberOfMessages"] = "0"
            aws.error_on = "delete_table"
            aws.error_code = "ServiceUnavailable"
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(RuntimeError):
                    mod.run_cleanup(c_yes, mod.create_clients(c_yes, session=aws.session()), sleep_fn=lambda _: None)
            self.assertEqual(json.loads(Path(manifest).read_text(encoding="utf-8"))["status"], "PARTIAL")

            aws.error_on = None
            buf_clean = io.StringIO()
            with redirect_stdout(buf_clean):
                mod.run_cleanup(c_yes, mod.create_clients(c_yes, session=aws.session()), sleep_fn=lambda _: None)
            self.assertIn("CLEANUP PASS", buf_clean.getvalue())
            self.assertEqual(json.loads(Path(manifest).read_text(encoding="utf-8"))["status"], "CLEANED")
            self.assertEqual(aws.tables, {})
            self.assertEqual(aws.queues, {})
            self.assertEqual(aws.functions, {})
            self.assertEqual(aws.dashboards, {})
            self.assertEqual(aws.alarms, {})

    def test_cleanup_reconciles_manifest_preserves_external_monitoring_and_checks_w308_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            aws = FakeImprovedAWS()
            aws.seed_full_stack()
            manifest = str(Path(tmp) / "w309.json")
            w308_manifest = str(Path(tmp) / "w308.json")
            deployed = {
                "orders_table": True,
                "idempotency_table": True,
                "queue": True,
                "dlq": True,
                "api_fn": True,
                "consumer_fn": True,
                "http_api": True,
                "log_groups": sorted(aws.log_groups),
                "dashboard": False,
                "alarms": [],
            }
            mod.save_manifest(manifest, mod.build_manifest(make_args("deploy", git_sha=GIT_SHA), NAMES, "COMPLETE", deployed))
            with redirect_stdout(io.StringIO()):
                c_args = make_args(
                    "cleanup", apply=True, manifest=manifest,
                    confirm_data_destruction=True, evidence_saved_ref="evidence/week-03/W3-09/",
                )
                mod.run_cleanup(c_args, mod.create_clients(c_args, session=aws.session()), sleep_fn=lambda _: None)
            self.assertIn(NAMES["dashboard"], aws.dashboards)
            self.assertEqual(len(aws.alarms), 2)

            aws2 = FakeImprovedAWS()
            aws2.seed_full_stack()
            deployed2 = {**deployed, "dashboard": True, "alarms": sorted(aws2.alarms)}
            mod.save_manifest(manifest, mod.build_manifest(make_args("deploy", git_sha=GIT_SHA), NAMES, "COMPLETE", deployed2))
            mod.save_manifest(w308_manifest, {"task": "W3-08", "ownershipMarker": "WRONG"})
            with redirect_stdout(io.StringIO()):
                c_bad = make_args(
                    "cleanup", apply=True, manifest=manifest, monitoring_manifest=w308_manifest,
                    confirm_data_destruction=True, evidence_saved_ref="evidence/week-03/W3-09/",
                )
                with self.assertRaisesRegex(RuntimeError, "Manifest W3-08 không khớp"):
                    mod.run_cleanup(c_bad, mod.create_clients(c_bad, session=aws2.session()), sleep_fn=lambda _: None)
            self.assertEqual(aws2.mutations, [])

            aws2.tables.pop(NAMES["orders_table"])
            with redirect_stdout(io.StringIO()):
                c_drift = make_args(
                    "cleanup", apply=True, manifest=manifest,
                    confirm_data_destruction=True, evidence_saved_ref="evidence/week-03/W3-09/",
                )
                with self.assertRaisesRegex(RuntimeError, "không nhất quán"):
                    mod.run_cleanup(c_drift, mod.create_clients(c_drift, session=aws2.session()), sleep_fn=lambda _: None)
            self.assertEqual(aws2.mutations, [])

    def test_concurrency_uses_get_account_settings_never_queries_role_creation_and_validates_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, art, api_sha, con_sha = seed_fake_repo(tmp)
            aws = FakeImprovedAWS()
            aws.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            # Giả lập RoleCreationFunction của AWS Learner Lab (bị Pvoclabs1 explicit deny GetFunctionConcurrency).
            aws.functions["RoleCreationFunction"] = {
                "Configuration": {
                    "FunctionName": "RoleCreationFunction",
                    "FunctionArn": f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:RoleCreationFunction",
                },
                "Tags": {},
            }
            aws.concurrency["RoleCreationFunction"] = 0

            # 1) preflight, verify và security-audit chỉ truy vấn API & Consumer, KHÔNG chạm RoleCreationFunction.
            for phase in ("preflight", "verify", "security-audit"):
                aws.concurrency_queries.clear()
                args = make_args(
                    phase, apply=False, repo_root=str(root), artifacts=str(art),
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                with redirect_stdout(io.StringIO()):
                    ctx = mod.create_clients(args, session=aws.session())
                    if phase == "preflight":
                        mod.run_preflight(args, ctx, sleep_fn=lambda _: None)
                    elif phase == "verify":
                        mod.run_verify(args, ctx)
                    else:
                        report = mod.run_security_audit(args, ctx)
                        self.assertEqual(report["checks"]["concurrency"]["otherFunctionsReserved"], 0)
                        self.assertEqual(report["checks"]["concurrency"]["projectedTotal"], 7)
                self.assertEqual(aws.concurrency_queries, [NAMES["api_fn"], NAMES["consumer_fn"]])
                self.assertNotIn("RoleCreationFunction", aws.concurrency_queries)

            # 2) otherReserved = 4 => projectedTotal = 4 + 2 + 5 = 11 > 10 -> FAIL cả preflight lẫn verify/security-audit.
            aws.concurrency["RoleCreationFunction"] = 4
            for phase in ("preflight", "verify", "security-audit"):
                args = make_args(
                    phase, apply=False, repo_root=str(root), artifacts=str(art),
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                with redirect_stdout(io.StringIO()):
                    ctx = mod.create_clients(args, session=aws.session())
                    with self.assertRaises(RuntimeError):
                        if phase == "preflight":
                            mod.run_preflight(args, ctx, sleep_fn=lambda _: None)
                        elif phase == "verify":
                            mod.run_verify(args, ctx)
                        else:
                            mod.run_security_audit(args, ctx)

            # 3) GetAccountSettings bị AccessDenied -> báo BLOCKED, KHÔNG giả định reserved = 0.
            aws_denied = FakeImprovedAWS(error_on="get_account_settings", error_code="AccessDeniedException")
            aws_denied.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            buf = io.StringIO()
            with redirect_stdout(buf):
                args = make_args("preflight", apply=False, artifacts=str(art),
                                 api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha)
                with self.assertRaises(mod.ImprovedAwsAccessDeniedError):
                    mod.run_preflight(args, mod.create_clients(args, session=aws_denied.session()), sleep_fn=lambda _: None)
            self.assertIn("W3-09 BLOCKED (Learner Lab)", buf.getvalue())
            self.assertIn("lambda:GetAccountSettings", buf.getvalue())

            # 4) Kiểu dữ liệu sai, giá trị âm, hoặc không nhất quán -> từ chối rõ ràng.
            aws_bad = FakeImprovedAWS()
            aws_bad.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            bad_payloads = [
                {"AccountLimit": {"ConcurrentExecutions": True, "UnreservedConcurrentExecutions": 0}},
                {"AccountLimit": {"ConcurrentExecutions": "1000", "UnreservedConcurrentExecutions": 993}},
                {"AccountLimit": {"ConcurrentExecutions": -1, "UnreservedConcurrentExecutions": 0}},
                {"AccountLimit": {"ConcurrentExecutions": 100, "UnreservedConcurrentExecutions": 101}},
                # totalReserved = 5 < projectReserved = 7 -> không nhất quán.
                {"AccountLimit": {"ConcurrentExecutions": 100, "UnreservedConcurrentExecutions": 95}},
            ]
            for payload in bad_payloads:
                aws_bad.account_settings_override = payload
                args = make_args("preflight", apply=False, artifacts=str(art),
                                 api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha)
                with redirect_stdout(io.StringIO()):
                    with self.assertRaises(RuntimeError):
                        mod.run_preflight(args, mod.create_clients(args, session=aws_bad.session()), sleep_fn=lambda _: None)

            # 5) ReservedConcurrentExecutions của project function âm hoặc sai kiểu -> từ chối.
            aws_bad.account_settings_override = None
            aws_bad.concurrency[NAMES["api_fn"]] = -1
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "ReservedConcurrentExecutions không hợp lệ"):
                    mod.run_preflight(args, mod.create_clients(args, session=aws_bad.session()), sleep_fn=lambda _: None)

    def test_distinguishes_access_denied_from_other_api_errors(self):
        aws_other = FakeImprovedAWS(error_on="create_table", error_code="ServiceUnavailable")
        with tempfile.TemporaryDirectory() as tmp:
            _, art, api_sha, con_sha = seed_fake_repo(tmp)
            with redirect_stdout(io.StringIO()):
                d_args = make_args(
                    "deploy", apply=True, artifacts=str(art), manifest=str(Path(tmp) / "m.json"),
                    api_zip_sha256_base64=api_sha, consumer_zip_sha256_base64=con_sha,
                )
                with self.assertRaises(RuntimeError) as cm:
                    mod.run_deploy(d_args, mod.create_clients(d_args, session=aws_other.session()), sleep_fn=lambda _: None)
            self.assertNotIsInstance(cm.exception, mod.ImprovedAwsAccessDeniedError)
            self.assertIn("Lỗi AWS API hoặc cấu hình", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
