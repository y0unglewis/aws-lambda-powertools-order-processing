import argparse
import base64
import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import test_metrics_tc14 as mod

ACCOUNT = "507796976785"
REGION = "us-east-1"
RUN_ID = "W307-20261220130000"
GIT_SHA = "089d4551234567890abcdef1234567890abcdef1"
QUEUE_URL = "https://sqs.us-east-1.amazonaws.com/507796976785/lambda-powertools-baseline-queue"
DLQ_URL = "https://sqs.us-east-1.amazonaws.com/507796976785/lambda-powertools-baseline-dlq"
QUEUE_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:lambda-powertools-baseline-queue"
DLQ_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:lambda-powertools-baseline-dlq"
FN_ARN = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{mod.CONSUMER}"
ZIP_BYTES = b"synthetic-consumer-zip-payload"
ZIP_SHA = base64.b64encode(hashlib.sha256(ZIP_BYTES).digest()).decode("ascii")


def make_args(phase="preflight", apply=False, zip_path=None, state_dir=None):
    return argparse.Namespace(
        account=ACCOUNT,
        region=REGION,
        run_id=RUN_ID,
        git_sha=GIT_SHA,
        zip=zip_path,
        zip_sha256_base64=ZIP_SHA,
        phase=phase,
        state_dir=state_dir or ".tc14-state",
        apply=apply,
    )


def make_clock(start_s=1_797_771_600.0, step_s=5.0):
    now = [start_s]

    def tick():
        val = now[0]
        now[0] += step_s
        return val

    return tick


def make_order_item(order_id, processing_count="1", total_amount="300000", status="PROCESSED"):
    return {
        "orderId": {"S": order_id},
        "processingCount": {"N": processing_count},
        "totalAmount": {"N": total_amount},
        "status": {"S": status},
    }


def make_client_error(code, message="err"):
    return mod.ClientError({"Error": {"Code": code, "Message": message}}, "TestOp")


class FakePaginator:
    def __init__(self, pages):
        self._pages = pages

    def paginate(self, **kwargs):
        return list(self._pages)


class FakeAWS:
    def __init__(
        self,
        code_sha=ZIP_SHA,
        mapping_state="Disabled",
        fault_mode="off",
        fault_target=None,
        log_events=None,
        cw_series=None,
        cw_error=None,
        existing_orders=None,
        queue_counts_seq=None,
        dlq_counts_seq=None,
    ):
        self.code_sha = code_sha
        self.mapping_state = mapping_state
        self.env = {
            "ORDERS_TABLE_NAME": mod.TABLE,
            "IDEMPOTENCY_TABLE_NAME": mod.IDEMPOTENCY_TABLE,
            "POWERTOOLS_LOG_LEVEL": "INFO",
            "ORDER_TEST_FAULT_MODE": fault_mode,
        }
        if fault_target:
            self.env["ORDER_TEST_FAULT_ORDER_ID"] = fault_target
        self.log_events = list(log_events or [])
        self.cw_series = list(cw_series or [])
        self.cw_error = cw_error
        self.orders = dict(existing_orders or {})
        self.queue_counts_seq = list(queue_counts_seq or [{"avail": 0}])
        self.dlq_counts_seq = list(dlq_counts_seq or [{"avail": 0}])
        self.sent_messages = []
        self.update_code_calls = 0
        self.update_env_calls = []
        self.update_mapping_calls = []
        self.purge_called = False
        self.cw_calls = 0

    def session(self):
        parent = self

        class FakeSTS:
            def get_caller_identity(self):
                return {"Account": ACCOUNT}

        class FakeLambda:
            def get_function_configuration(self, FunctionName):
                return {
                    "FunctionArn": FN_ARN,
                    "CodeSha256": parent.code_sha,
                    "State": "Active",
                    "LastUpdateStatus": "Successful",
                    "Role": f"arn:aws:iam::{ACCOUNT}:role/LabRole",
                    "Runtime": "nodejs22.x",
                    "Timeout": 10,
                    "Environment": {"Variables": dict(parent.env)},
                }

            def list_tags(self, Resource):
                return {"Tags": dict(mod.TAGS)}

            def get_paginator(self, name):
                assert name == "list_event_source_mappings"
                return FakePaginator([{
                    "EventSourceMappings": [{
                        "UUID": "102e1ffb-a393-4298-a876-27c6c3d2f155",
                        "EventSourceArn": QUEUE_ARN,
                        "FunctionArn": FN_ARN,
                        "FunctionResponseTypes": ["ReportBatchItemFailures"],
                        "BatchSize": 5,
                        "MaximumBatchingWindowInSeconds": 0,
                        "ScalingConfig": {"MaximumConcurrency": 5},
                        "State": parent.mapping_state,
                    }]
                }])

            def get_event_source_mapping(self, UUID):
                return {"UUID": UUID, "State": parent.mapping_state}

            def get_function_concurrency(self, FunctionName):
                return {"ReservedConcurrentExecutions": 5 if FunctionName == mod.CONSUMER else 2}

            def update_function_code(self, FunctionName, ZipFile):
                parent.update_code_calls += 1
                parent.code_sha = base64.b64encode(hashlib.sha256(ZipFile).digest()).decode("ascii")
                return {"CodeSha256": parent.code_sha}

            def update_function_configuration(self, FunctionName, Environment):
                parent.env = dict(Environment["Variables"])
                parent.update_env_calls.append(dict(parent.env))
                return {"Environment": {"Variables": dict(parent.env)}}

            def update_event_source_mapping(self, UUID, Enabled):
                parent.mapping_state = "Enabled" if Enabled else "Disabled"
                parent.update_mapping_calls.append(Enabled)
                return {"UUID": UUID, "State": parent.mapping_state}

        class FakeDDB:
            def describe_table(self, TableName):
                return {
                    "Table": {
                        "TableStatus": "ACTIVE",
                        "TableArn": f"arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/{TableName}",
                    }
                }

            def list_tags_of_resource(self, ResourceArn):
                return {"Tags": [{"Key": k, "Value": v} for k, v in mod.TAGS.items()]}

            def get_item(self, TableName, Key, ConsistentRead=True):
                item = parent.orders.get(Key["orderId"]["S"])
                return {"Item": item} if item is not None else {}

        class FakeSQS:
            def get_queue_url(self, QueueName):
                return {"QueueUrl": QUEUE_URL if QueueName.endswith("-queue") else DLQ_URL}

            def list_queue_tags(self, QueueUrl):
                return {"Tags": dict(mod.TAGS)}

            def _next_counts(self, seq):
                raw = seq.pop(0) if len(seq) > 1 else seq[0]
                return {
                    "ApproximateNumberOfMessages": str(raw.get("avail", 0)),
                    "ApproximateNumberOfMessagesNotVisible": str(raw.get("not_vis", 0)),
                    "ApproximateNumberOfMessagesDelayed": str(raw.get("delayed", 0)),
                }

            def get_queue_attributes(self, QueueUrl, AttributeNames):
                counts = parent._next_counts_for(QueueUrl)
                if QueueUrl == QUEUE_URL:
                    return {
                        "Attributes": {
                            "QueueArn": QUEUE_ARN,
                            "FifoQueue": "false",
                            "SqsManagedSseEnabled": "true",
                            "VisibilityTimeout": "60",
                            "RedrivePolicy": json.dumps({
                                "deadLetterTargetArn": DLQ_ARN,
                                "maxReceiveCount": 5,
                            }),
                            **counts,
                        }
                    }
                return {
                    "Attributes": {
                        "QueueArn": DLQ_ARN,
                        "FifoQueue": "false",
                        "SqsManagedSseEnabled": "true",
                        **counts,
                    }
                }

            def send_message(self, QueueUrl, MessageBody):
                body = json.loads(MessageBody)
                msg_id = f"msg-{len(parent.sent_messages) + 1:02d}"
                parent.sent_messages.append((msg_id, body))
                # Tự mô phỏng hoàn tất đơn hàng và log tương ứng trong test pha run.
                oid = body["orderId"]
                if oid.endswith("-FAULT") and oid not in parent.orders:
                    parent.log_events.extend([
                        {
                            "eventId": f"f-{msg_id}-1",
                            "timestamp": 1_797_771_601_000,
                            "message": json.dumps({
                                "orderId": oid, "messageId": msg_id, "runId": RUN_ID,
                                "attempt": 1, "outcome": "FAILED", "errorType": "SimulatedTransientError",
                            }),
                        },
                        {
                            "eventId": f"f-{msg_id}-2",
                            "timestamp": 1_797_771_661_000,
                            "message": json.dumps({
                                "orderId": oid, "messageId": msg_id, "runId": RUN_ID,
                                "attempt": 2, "outcome": "FAILED", "errorType": "SimulatedTransientError",
                            }),
                        },
                        {
                            "eventId": f"f-{msg_id}-3",
                            "timestamp": 1_797_771_721_000,
                            "message": json.dumps({
                                "orderId": oid, "messageId": msg_id, "runId": RUN_ID,
                                "attempt": 3, "outcome": "SUCCESS", "created": True,
                            }),
                        },
                    ])
                    parent.orders[oid] = make_order_item(oid)
                else:
                    is_new = oid not in parent.orders
                    if is_new:
                        parent.orders[oid] = make_order_item(oid)
                    parent.log_events.append({
                        "eventId": f"ok-{msg_id}",
                        "timestamp": 1_797_771_602_000 + len(parent.sent_messages),
                        "message": json.dumps({
                            "orderId": oid, "messageId": msg_id, "runId": RUN_ID,
                            "attempt": 1, "outcome": "SUCCESS", "created": is_new,
                        }),
                    })
                return {"MessageId": msg_id}

            def purge_queue(self, **kwargs):
                parent.purge_called = True
                raise AssertionError("Không bao giờ được gọi purge_queue")

        class FakeLogs:
            def get_paginator(self, name):
                assert name == "filter_log_events"
                return FakePaginator([{"events": list(parent.log_events)}])

        class FakeCW:
            def get_metric_statistics(self, MetricName, Namespace, Dimensions, StartTime, EndTime, Period, Statistics):
                assert Namespace == mod.METRICS_NAMESPACE
                assert Dimensions == [{"Name": "service", "Value": mod.METRICS_SERVICE_NAME}]
                parent.cw_calls += 1
                if parent.cw_error is not None:
                    raise parent.cw_error
                if not parent.cw_series:
                    return {"Datapoints": []}
                # Cho phép kịch bản polling trả series theo lượt gọi.
                batch_idx = min(parent.cw_calls // 8, len(parent.cw_series) - 1)
                data = parent.cw_series[batch_idx]
                return {"Datapoints": data.get(MetricName, [])}

        clients = {
            "sts": FakeSTS(),
            "lambda": FakeLambda(),
            "dynamodb": FakeDDB(),
            "sqs": FakeSQS(),
            "logs": FakeLogs(),
            "cloudwatch": FakeCW(),
        }

        class FakeSession:
            def client(self, service, config=None):
                return clients[service]

        return FakeSession()

    def _next_counts_for(self, url):
        seq = self.queue_counts_seq if url == QUEUE_URL else self.dlq_counts_seq
        raw = seq.pop(0) if len(seq) > 1 else seq[0]
        return {
            "ApproximateNumberOfMessages": str(raw.get("avail", 0)),
            "ApproximateNumberOfMessagesNotVisible": str(raw.get("not_vis", 0)),
            "ApproximateNumberOfMessagesDelayed": str(raw.get("delayed", 0)),
        }


def build_valid_tc14_logs(extra_order_id=None, forbidden_dim=None):
    orders = mod.target_order_ids(RUN_ID)
    events = []
    base_ms = 1_797_771_601_000
    for idx, oid in enumerate(orders["valid"], start=1):
        events.append({
            "eventId": f"ok-{idx}",
            "timestamp": base_ms + idx * 100,
            "message": json.dumps({
                "orderId": oid, "messageId": f"m-ok-{idx}", "runId": RUN_ID,
                "attempt": 1, "outcome": "SUCCESS", "created": True, "processingCount": 1,
            }),
        })
    for att in (1, 2):
        events.append({
            "eventId": f"fault-{att}",
            "timestamp": base_ms + att * 60_000,
            "message": json.dumps({
                "orderId": orders["fault"], "messageId": "m-fault", "runId": RUN_ID,
                "attempt": att, "outcome": "FAILED", "errorType": "SimulatedTransientError",
            }),
        })
    events.append({
        "eventId": "fault-3",
        "timestamp": base_ms + 180_000,
        "message": json.dumps({
            "orderId": orders["fault"], "messageId": "m-fault", "runId": RUN_ID,
            "attempt": 3, "outcome": "SUCCESS", "created": True, "processingCount": 1,
        }),
    })
    for dup_idx in range(1, 4):
        events.append({
            "eventId": f"dup-{dup_idx}",
            "timestamp": base_ms + 200_000 + dup_idx * 100,
            "message": json.dumps({
                "orderId": orders["duplicate_target"], "messageId": f"m-dup-{dup_idx}",
                "runId": RUN_ID, "attempt": 1, "outcome": "SUCCESS", "created": False, "processingCount": 1,
            }),
        })
    if extra_order_id:
        events.append({
            "eventId": "external-1",
            "timestamp": base_ms + 500,
            "message": json.dumps({
                "orderId": extra_order_id, "messageId": "m-ext", "runId": "OTHER",
                "attempt": 1, "outcome": "SUCCESS", "created": True, "processingCount": 1,
            }),
        })
    dims = [["service"]]
    emf = {
        "_aws": {
            "Timestamp": base_ms + 201_000,
            "CloudWatchMetrics": [{
                "Namespace": "OrderProcessing",
                "Dimensions": dims,
                "Metrics": [
                    {"Name": "OrdersReceived", "Unit": "Count"},
                    {"Name": "OrdersProcessed", "Unit": "Count"},
                    {"Name": "DuplicateOrders", "Unit": "Count"},
                    {"Name": "OrderErrors", "Unit": "Count"},
                    {"Name": "OrderRetries", "Unit": "Count"},
                    {"Name": "ProcessingDuration", "Unit": "Milliseconds"},
                ],
            }],
        },
        "service": "order-processing",
        "OrdersReceived": 12,
        "OrdersProcessed": 7,
        "DuplicateOrders": 3,
        "OrderErrors": 2,
        "OrderRetries": 2,
        "ProcessingDuration": [10] * 12,
    }
    if forbidden_dim:
        emf["_aws"]["CloudWatchMetrics"][0]["Dimensions"] = [["service", forbidden_dim]]
        emf[forbidden_dim] = "forbidden-value"
    events.append({"eventId": "emf-1", "timestamp": base_ms + 201_000, "message": json.dumps(emf)})
    return events


def build_valid_cw_map():
    return {
        "OrdersReceived": [{"Sum": 12}],
        "OrdersProcessed": [{"Sum": 7}],
        "DuplicateOrders": [{"Sum": 3}],
        "OrderErrors": [{"Sum": 2}],
        "OrderRetries": [{"Sum": 2}],
        "OrderConflicts": [],
        "ProcessingDuration": [{"SampleCount": 12, "Sum": 120.0, "Average": 10.0}],
    }


def write_manifest(state_dir):
    return mod.save_manifest(state_dir, RUN_ID, {
        "runId": RUN_ID,
        "account": ACCOUNT,
        "region": REGION,
        "gitSha": GIT_SHA,
        "zipSha256Base64": ZIP_SHA,
        "startMs": 1_797_771_600_000,
        "endMs": 1_797_771_900_000,
        "orders": mod.target_order_ids(RUN_ID),
        "wave1MessageIds": {},
        "wave2DuplicateMessageIds": [],
    })


class MetricsTC14Tests(unittest.TestCase):
    def test_preflight_is_read_only_and_checks_zip_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            zip_file = Path(tmp) / "consumer.zip"
            zip_file.write_bytes(ZIP_BYTES)
            aws = FakeAWS()
            buf = io.StringIO()
            with redirect_stdout(buf):
                ctx = mod.inspect_environment(
                    make_args("preflight", False, str(zip_file), tmp),
                    session=aws.session(),
                    require_code_hash=False,
                    require_fault_off=True,
                )
                mod.run_preflight(make_args("preflight", False, str(zip_file), tmp), ctx)
            self.assertIn("TC14 PREFLIGHT PASS", buf.getvalue())
            self.assertEqual(aws.sent_messages, [])
            self.assertEqual(aws.update_code_calls, 0)

            bad_zip = Path(tmp) / "bad.zip"
            bad_zip.write_bytes(b"corrupted")
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "SHA256 artifact không khớp"):
                    mod.run_preflight(make_args("preflight", False, str(bad_zip), tmp), ctx)

    def test_deploy_updates_code_and_verifies_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            zip_file = Path(tmp) / "consumer.zip"
            zip_file.write_bytes(ZIP_BYTES)
            old_sha = base64.b64encode(b"0" * 32).decode("ascii")
            aws = FakeAWS(code_sha=old_sha, mapping_state="Disabled")
            args = make_args("deploy", True, str(zip_file), tmp)
            buf = io.StringIO()
            with redirect_stdout(buf):
                ctx = mod.inspect_environment(args, session=aws.session(), require_code_hash=False, require_fault_off=True)
                mod.run_deploy(args, ctx, sleep_fn=lambda _: None, monotonic_fn=make_clock())
            self.assertEqual(aws.update_code_calls, 1)
            self.assertEqual(aws.code_sha, ZIP_SHA)
            self.assertIn("TC14 DEPLOY PASS", buf.getvalue())

    def test_run_sends_7_unique_then_3_duplicates_and_writes_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            aws = FakeAWS(mapping_state="Disabled")
            args = make_args("run", True, state_dir=tmp)
            buf = io.StringIO()
            with redirect_stdout(buf):
                ctx = mod.inspect_environment(args, session=aws.session(), require_code_hash=True, require_fault_off=True)
                mod.run_workload(
                    args, ctx, sleep_fn=lambda _: None,
                    monotonic_fn=make_clock(step_s=12.0), time_fn=lambda: 1_797_771_600.0,
                    wave1_timeout=120, wave2_timeout=120, check_interval=1,
                )
            self.assertEqual(len(aws.sent_messages), 10)
            for _, body in aws.sent_messages:
                self.assertEqual(body["schemaVersion"], 1)
                self.assertIn("submittedAt", body)
            self.assertEqual(aws.env["ORDER_TEST_FAULT_MODE"], "transient")
            self.assertEqual(aws.env["ORDER_TEST_FAULT_ORDER_ID"], f"{RUN_ID}-FAULT")
            manifest = mod.load_manifest(tmp, RUN_ID)
            self.assertEqual(len(manifest["wave1MessageIds"]), 7)
            self.assertEqual(len(manifest["wave2DuplicateMessageIds"]), 3)
            self.assertIn("TC14 RUN PASS", buf.getvalue())

    def test_verify_pass_with_polling_and_no_fake_zero_for_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_manifest(tmp)
            orders = mod.target_order_ids(RUN_ID)
            existing = {oid: make_order_item(oid) for oid in orders["all"]}
            aws = FakeAWS(
                mapping_state="Enabled",
                existing_orders=existing,
                log_events=build_valid_tc14_logs(),
                cw_series=[{}, build_valid_cw_map()],
            )
            args = make_args("verify", False, state_dir=tmp)
            buf = io.StringIO()
            with redirect_stdout(buf):
                ctx = mod.inspect_environment(args, session=aws.session(), require_code_hash=True, require_fault_off=False)
                mod.run_verify(args, ctx, sleep_fn=lambda _: None, monotonic_fn=make_clock(step_s=5.0),
                               poll_timeout=120, poll_interval=1)
            output = buf.getvalue()
            self.assertIn("TC14 VERIFY PASS", output)
            self.assertIn('"OrderConflicts": null', output)
            self.assertEqual(aws.sent_messages, [])

    def test_verify_refuses_missing_cloudwatch_datapoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_manifest(tmp)
            orders = mod.target_order_ids(RUN_ID)
            existing = {oid: make_order_item(oid) for oid in orders["all"]}
            aws = FakeAWS(
                existing_orders=existing,
                log_events=build_valid_tc14_logs(),
                cw_series=[{}],
            )
            args = make_args("verify", False, state_dir=tmp)
            with redirect_stdout(io.StringIO()):
                ctx = mod.inspect_environment(args, session=aws.session(), require_code_hash=True, require_fault_off=False)
                with self.assertRaisesRegex(RuntimeError, "không coi thiếu datapoint là 0"):
                    mod.run_verify(args, ctx, sleep_fn=lambda _: None, monotonic_fn=make_clock(step_s=10.0),
                                   poll_timeout=20, poll_interval=1)

    def test_verify_rejects_external_activity_and_forbidden_emf_dimension(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_manifest(tmp)
            orders = mod.target_order_ids(RUN_ID)
            existing = {oid: make_order_item(oid) for oid in orders["all"]}

            aws_ext = FakeAWS(
                existing_orders=existing,
                log_events=build_valid_tc14_logs(extra_order_id="OTHER-ORDER-999"),
                cw_series=[build_valid_cw_map()],
            )
            args = make_args("verify", False, state_dir=tmp)
            with redirect_stdout(io.StringIO()):
                ctx = mod.inspect_environment(args, session=aws_ext.session())
                with self.assertRaisesRegex(RuntimeError, "hoạt động ngoài run"):
                    mod.run_verify(args, ctx, sleep_fn=lambda _: None, monotonic_fn=make_clock(), poll_timeout=10)

            aws_dim = FakeAWS(
                existing_orders=existing,
                log_events=build_valid_tc14_logs(forbidden_dim="orderId"),
                cw_series=[build_valid_cw_map()],
            )
            with redirect_stdout(io.StringIO()):
                ctx2 = mod.inspect_environment(args, session=aws_dim.session())
                with self.assertRaisesRegex(RuntimeError, "dimension bị cấm"):
                    mod.run_verify(args, ctx2, sleep_fn=lambda _: None, monotonic_fn=make_clock(), poll_timeout=10)

    def test_verify_distinguishes_access_denied_from_other_client_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_manifest(tmp)
            orders = mod.target_order_ids(RUN_ID)
            existing = {oid: make_order_item(oid) for oid in orders["all"]}

            aws_denied = FakeAWS(
                existing_orders=existing,
                log_events=build_valid_tc14_logs(),
                cw_error=make_client_error("AccessDeniedException", "not allowed"),
            )
            args = make_args("verify", False, state_dir=tmp)
            buf = io.StringIO()
            with redirect_stdout(buf):
                ctx = mod.inspect_environment(args, session=aws_denied.session())
                with self.assertRaises(mod.MetricsAccessDeniedError):
                    mod.run_verify(args, ctx, sleep_fn=lambda _: None, monotonic_fn=make_clock(), poll_timeout=10)
            self.assertIn("TC14 BLOCKED (Learner Lab)", buf.getvalue())

            aws_err = FakeAWS(
                existing_orders=existing,
                log_events=build_valid_tc14_logs(),
                cw_error=make_client_error("InvalidParameterValue", "bad window"),
            )
            with redirect_stdout(io.StringIO()):
                ctx2 = mod.inspect_environment(args, session=aws_err.session())
                with self.assertRaises(RuntimeError) as cm:
                    mod.run_verify(args, ctx2, sleep_fn=lambda _: None, monotonic_fn=make_clock(), poll_timeout=10)
            self.assertNotIsInstance(cm.exception, mod.MetricsAccessDeniedError)

    def test_cleanup_disables_fault_and_mapping_without_purge(self):
        aws = FakeAWS(mapping_state="Enabled", fault_mode="transient", fault_target=f"{RUN_ID}-FAULT")
        args = make_args("cleanup", True)
        buf = io.StringIO()
        with redirect_stdout(buf):
            ctx = mod.inspect_environment(args, session=aws.session())
            mod.run_cleanup(args, ctx, sleep_fn=lambda _: None, monotonic_fn=make_clock())
        self.assertEqual(aws.env["ORDER_TEST_FAULT_MODE"], "off")
        self.assertNotIn("ORDER_TEST_FAULT_ORDER_ID", aws.env)
        self.assertEqual(aws.mapping_state, "Disabled")
        self.assertFalse(aws.purge_called)
        self.assertIn("TC14 CLEANUP PASS", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
