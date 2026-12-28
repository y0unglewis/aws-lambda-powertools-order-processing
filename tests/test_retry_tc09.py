"""Regression tests mock cho scripts/test_retry_tc09.py (không gọi AWS thật)."""
import argparse
import io
import json
import unittest
from contextlib import redirect_stdout

from scripts import test_retry_tc09 as mod

ACCOUNT = "507796976785"
REGION = "us-east-1"
RUN_ID = "W303-20261219143135"
ORDER_ID = RUN_ID + "-FAULT"
GIT_SHA = "9760db8e630cdefc90ce4ffb9cbbe6f70229b745"
ZIP_SHA = "0yyCRSdm1edPksQEsfdcONYpLbDaWJGxnHCuhb6ICO8="
QUEUE_URL = f"https://sqs.{REGION}.amazonaws.com/{ACCOUNT}/lambda-powertools-baseline-queue"
DLQ_URL = f"https://sqs.{REGION}.amazonaws.com/{ACCOUNT}/lambda-powertools-baseline-dlq"
QUEUE_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:lambda-powertools-baseline-queue"
DLQ_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:lambda-powertools-baseline-dlq"


def make_args(run_id=RUN_ID, apply=True, function_response_mode="any"):
    return argparse.Namespace(
        account=ACCOUNT,
        region=REGION,
        run_id=run_id,
        git_sha=GIT_SHA,
        zip_sha256_base64=ZIP_SHA,
        function_response_mode=function_response_mode,
        apply=apply,
    )


def make_clock(start_s=1_797_700_000.0, step_s=10.0):
    now = [start_s]

    def tick():
        val = now[0]
        now[0] += step_s
        return val

    return tick


def make_order_item(order_id=ORDER_ID, processing_count="1", total_amount="300000", status="PROCESSED"):
    return {
        "orderId": {"S": order_id},
        "processingCount": {"N": processing_count},
        "totalAmount": {"N": total_amount},
        "status": {"S": status},
    }


def make_log_event(event_id, ts_ms, payload):
    return {"eventId": event_id, "timestamp": ts_ms, "message": json.dumps(payload)}


class FakePaginator:
    def __init__(self, pages):
        self._pages = pages

    def paginate(self, **kwargs):
        return list(self._pages)


class FakeLogs:
    def __init__(self, events):
        self.events = events

    def get_paginator(self, name):
        assert name == "filter_log_events"
        return FakePaginator([{"events": self.events}])


class FakeDynamoDB:
    def __init__(self, items):
        self._items = list(items)
        self._last = items[-1] if items else None

    def get_item(self, **kwargs):
        if self._items:
            val = self._items.pop(0)
            self._last = val
        else:
            val = self._last
        return {"Item": val} if val is not None else {}


class FakeSQS:
    def __init__(self, message_id="msg-tc09-001"):
        self.message_id = message_id
        self.sent = []

    def get_queue_attributes(self, QueueUrl, AttributeNames):
        return {
            "Attributes": {
                "ApproximateNumberOfMessages": "0",
                "ApproximateNumberOfMessagesNotVisible": "0",
                "ApproximateNumberOfMessagesDelayed": "0",
            }
        }

    def send_message(self, QueueUrl, MessageBody):
        self.sent.append((QueueUrl, json.loads(MessageBody)))
        return {"MessageId": self.message_id}


def make_ctx(sqs, logs, ddb, order_id=ORDER_ID, mapping_state="Enabled"):
    return {
        "order_id": order_id,
        "env": {
            "ORDERS_TABLE_NAME": mod.TABLE,
            "IDEMPOTENCY_TABLE_NAME": mod.IDEMPOTENCY_TABLE,
            "POWERTOOLS_LOG_LEVEL": "INFO",
            "ORDER_TEST_FAULT_MODE": "transient",
            "ORDER_TEST_FAULT_ORDER_ID": order_id,
        },
        "mapping": {"UUID": "102e1ffb-a393-4298-a876-27c6c3d2f155", "State": mapping_state},
        "function_response_types": ["ReportBatchItemFailures"],
        "partial_batch_enabled": True,
        "queue_url": QUEUE_URL,
        "dlq_url": DLQ_URL,
        "sqs": sqs,
        "logs": logs,
        "ddb": ddb,
    }


def make_session(
    run_id=RUN_ID,
    function_response_types=None,
    extra_env=None,
):
    order_id = run_id + "-FAULT"
    fn_arn = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{mod.CONSUMER}"
    env_vars = {
        "ORDERS_TABLE_NAME": mod.TABLE,
        "IDEMPOTENCY_TABLE_NAME": mod.IDEMPOTENCY_TABLE,
        "POWERTOOLS_LOG_LEVEL": "INFO",
        "ORDER_TEST_FAULT_MODE": "transient",
        "ORDER_TEST_FAULT_ORDER_ID": order_id,
    }
    if extra_env:
        env_vars.update(extra_env)

    mapping = {
        "UUID": "102e1ffb-a393-4298-a876-27c6c3d2f155",
        "EventSourceArn": QUEUE_ARN,
        "FunctionArn": fn_arn,
        "BatchSize": 5,
        "MaximumBatchingWindowInSeconds": 0,
        "ScalingConfig": {"MaximumConcurrency": 5},
        "State": "Disabled",
    }
    if function_response_types is not None:
        mapping["FunctionResponseTypes"] = function_response_types

    class FakeSTS:
        def get_caller_identity(self):
            return {"Account": ACCOUNT}

    class FakeLambda:
        def get_function_configuration(self, FunctionName):
            return {
                "FunctionArn": fn_arn,
                "CodeSha256": ZIP_SHA,
                "State": "Active",
                "LastUpdateStatus": "Successful",
                "Role": f"arn:aws:iam::{ACCOUNT}:role/LabRole",
                "Runtime": "nodejs22.x",
                "Timeout": 10,
                "Environment": {"Variables": env_vars},
            }

        def list_tags(self, Resource):
            return {"Tags": dict(mod.TAGS)}

        def get_paginator(self, name):
            return FakePaginator([{"EventSourceMappings": [mapping]}])

        def get_function_concurrency(self, FunctionName):
            return {"ReservedConcurrentExecutions": 5 if FunctionName == mod.CONSUMER else 2}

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

    class FakeCommonSQS:
        def get_queue_url(self, QueueName):
            return {"QueueUrl": QUEUE_URL if QueueName.endswith("-queue") else DLQ_URL}

        def list_queue_tags(self, QueueUrl):
            return {"Tags": dict(mod.TAGS)}

        def get_queue_attributes(self, QueueUrl, AttributeNames):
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
                    }
                }
            return {
                "Attributes": {
                    "QueueArn": DLQ_ARN,
                    "FifoQueue": "false",
                    "SqsManagedSseEnabled": "true",
                }
            }

    clients = {
        "sts": FakeSTS(),
        "lambda": FakeLambda(),
        "dynamodb": FakeDDB(),
        "sqs": FakeCommonSQS(),
        "logs": FakeLogs([]),
    }

    class FakeSession:
        def client(self, service, config=None):
            return clients[service]

    return FakeSession()


class TC09CompatibilityTests(unittest.TestCase):
    def test_check_common_supports_both_w3_and_report_batch_item_failures(self):
        # Tương thích W3 cũ (FunctionResponseTypes=[]).
        buf = io.StringIO()
        with redirect_stdout(buf):
            ctx_none = mod.check_common(
                make_args(apply=False, function_response_mode="any"),
                session=make_session(function_response_types=[]),
            )
        self.assertEqual(ctx_none["function_response_types"], [])
        self.assertFalse(ctx_none["partial_batch_enabled"])
        self.assertIn("PartialBatchResponse: Disabled", buf.getvalue())

        # Tương thích Improved hiện tại (ReportBatchItemFailures).
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            ctx_rbf = mod.check_common(
                make_args(apply=False, function_response_mode="report-batch-item-failures"),
                session=make_session(function_response_types=["ReportBatchItemFailures"]),
            )
        self.assertEqual(ctx_rbf["function_response_types"], ["ReportBatchItemFailures"])
        self.assertTrue(ctx_rbf["partial_batch_enabled"])
        self.assertIn("PartialBatchResponse: Enabled", buf2.getvalue())

        # Chế độ tường minh none phải từ chối ReportBatchItemFailures.
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, r"FunctionResponseTypes=\[\]"):
                mod.check_common(
                    make_args(apply=False, function_response_mode="none"),
                    session=make_session(function_response_types=["ReportBatchItemFailures"]),
                )

        # Chế độ tường minh report-batch-item-failures phải từ chối [].
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "ReportBatchItemFailures"):
                mod.check_common(
                    make_args(apply=False, function_response_mode="report-batch-item-failures"),
                    session=make_session(function_response_types=[]),
                )

        # Giá trị lạ luôn bị từ chối.
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "không được hỗ trợ"):
                mod.check_common(
                    make_args(apply=False, function_response_mode="any"),
                    session=make_session(function_response_types=["UnsupportedType"]),
                )

    def test_check_common_accepts_w401_run_id_with_note_and_rejects_stale_timeout_env(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            ctx = mod.check_common(
                make_args(run_id="W401-20261223010101", apply=False),
                session=make_session(run_id="W401-20261223010101", function_response_types=["ReportBatchItemFailures"]),
            )
        self.assertEqual(ctx["order_id"], "W401-20261223010101-FAULT")
        self.assertIn("v0.2.0-reliable", buf.getvalue())

        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "ORDER_TEST_TIMEOUT_DELAY_MS"):
                mod.check_common(
                    make_args(apply=False),
                    session=make_session(extra_env={"ORDER_TEST_TIMEOUT_DELAY_MS": "15000"}),
                )

    def test_run_tc09_pass_with_improved_logs_emf_and_runtime_error(self):
        base_ms = 1_797_700_001_000
        events = [
            {"eventId": "emf-1", "timestamp": base_ms, "message": json.dumps({"_aws": {"CloudWatchMetrics": []}})},
            {"eventId": "rt-1", "timestamp": base_ms + 1, "message": json.dumps({"errorType": "FullBatchFailureError"})},
            make_log_event("ev-1", base_ms + 1000, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "requestId": "req-1", "batchSize": 1, "attempt": 1,
                "outcome": "FAILED", "errorType": "SimulatedTransientError", "processingCount": None,
            }),
            make_log_event("ev-2", base_ms + 61000, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "requestId": "req-2", "batchSize": 1, "attempt": 2,
                "outcome": "FAILED", "errorType": "SimulatedTransientError", "processingCount": None,
            }),
            make_log_event("ev-3", base_ms + 121000, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "requestId": "req-3", "batchSize": 1, "attempt": 3, "created": True,
                "outcome": "EXECUTED", "errorType": None, "processingCount": 1,
            }),
            make_log_event("ev-4", base_ms + 121050, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "requestId": "req-3", "batchSize": 1, "attempt": 3, "created": True,
                "outcome": "SUCCESS", "errorType": None, "processingCount": 1,
            }),
        ]
        ctx = make_ctx(FakeSQS(), FakeLogs(events), FakeDynamoDB([None, make_order_item()]))
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.run_tc09(
                make_args(apply=True), ctx,
                sleep_fn=lambda _: None, monotonic_fn=make_clock(), time_fn=lambda: 1_797_700_000.0,
                timeout_seconds=120, check_interval_seconds=1,
            )
        output = buf.getvalue()
        self.assertIn("TC09 PASS", output)
        self.assertIn('"created": true', output)
        self.assertIn('"batchSize": 1', output)

    def test_run_tc09_pass_with_legacy_w3_log_shape(self):
        base_ms = 1_797_700_001_000
        events = [
            make_log_event("ev-1", base_ms + 1000, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "attempt": 1, "outcome": "FAILED", "errorType": "SimulatedTransientError", "processingCount": None,
            }),
            make_log_event("ev-2", base_ms + 61000, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "attempt": 2, "outcome": "FAILED", "errorType": "SimulatedTransientError", "processingCount": None,
            }),
            make_log_event("ev-3", base_ms + 121000, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "attempt": 3, "outcome": "EXECUTED", "errorType": None, "processingCount": 1,
            }),
            make_log_event("ev-4", base_ms + 121050, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "attempt": 3, "outcome": "SUCCESS", "errorType": None, "processingCount": 1,
            }),
        ]
        ctx = make_ctx(FakeSQS(), FakeLogs(events), FakeDynamoDB([None, make_order_item()]))
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.run_tc09(
                make_args(apply=True), ctx,
                sleep_fn=lambda _: None, monotonic_fn=make_clock(), time_fn=lambda: 1_797_700_000.0,
                timeout_seconds=120, check_interval_seconds=1,
            )
        self.assertIn("TC09 PASS", buf.getvalue())

    def test_run_tc09_rejects_bad_correlation_error_type_attempt_and_missing_executed(self):
        base_ms = 1_797_700_001_000
        # 1. Sai runId.
        ev_run = [make_log_event("e1", base_ms, {
            "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": "W303-19990101000000",
            "attempt": 1, "outcome": "FAILED", "errorType": "SimulatedTransientError", "processingCount": None,
        })]
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "runId không khớp"):
                mod.run_tc09(make_args(), make_ctx(FakeSQS(), FakeLogs(ev_run), FakeDynamoDB([None])),
                             sleep_fn=lambda _: None, monotonic_fn=make_clock(), time_fn=lambda: 1_797_700_000.0)

        # 2. Sai messageId.
        ev_msg = [make_log_event("e1", base_ms, {
            "orderId": ORDER_ID, "messageId": "msg-other", "runId": RUN_ID,
            "attempt": 1, "outcome": "FAILED", "errorType": "SimulatedTransientError", "processingCount": None,
        })]
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "messageId không khớp"):
                mod.run_tc09(make_args(), make_ctx(FakeSQS(), FakeLogs(ev_msg), FakeDynamoDB([None])),
                             sleep_fn=lambda _: None, monotonic_fn=make_clock(), time_fn=lambda: 1_797_700_000.0)

        # 3. Sai errorType.
        ev_err = [make_log_event("e1", base_ms, {
            "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
            "attempt": 1, "outcome": "FAILED", "errorType": "SimulatedPersistentError", "processingCount": None,
        })]
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "loại lỗi không đúng"):
                mod.run_tc09(make_args(), make_ctx(FakeSQS(), FakeLogs(ev_err), FakeDynamoDB([None])),
                             sleep_fn=lambda _: None, monotonic_fn=make_clock(), time_fn=lambda: 1_797_700_000.0)

        # 4. FAILED ở attempt 3.
        ev_att3 = [make_log_event("e1", base_ms, {
            "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
            "attempt": 3, "outcome": "FAILED", "errorType": "SimulatedTransientError", "processingCount": None,
        })]
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "attempt không hợp lệ"):
                mod.run_tc09(make_args(), make_ctx(FakeSQS(), FakeLogs(ev_att3), FakeDynamoDB([None])),
                             sleep_fn=lambda _: None, monotonic_fn=make_clock(), time_fn=lambda: 1_797_700_000.0)

        # 5. Thiếu EXECUTED (chỉ có FAILED 1,2 và SUCCESS 3).
        ev_no_exec = [
            make_log_event("e1", base_ms, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "attempt": 1, "outcome": "FAILED", "errorType": "SimulatedTransientError", "processingCount": None,
            }),
            make_log_event("e2", base_ms + 60000, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "attempt": 2, "outcome": "FAILED", "errorType": "SimulatedTransientError", "processingCount": None,
            }),
            make_log_event("e3", base_ms + 120000, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "attempt": 3, "outcome": "SUCCESS", "errorType": None, "processingCount": 1,
            }),
        ]
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "chưa đủ minh chứng"):
                mod.run_tc09(make_args(), make_ctx(FakeSQS(), FakeLogs(ev_no_exec), FakeDynamoDB([None, make_order_item()])),
                             sleep_fn=lambda _: None, monotonic_fn=make_clock(step_s=20.0), time_fn=lambda: 1_797_700_000.0,
                             timeout_seconds=40)

        # 6. processingCount != 1.
        ev_bad_pc = [
            make_log_event("e1", base_ms, {
                "orderId": ORDER_ID, "messageId": "msg-tc09-001", "runId": RUN_ID,
                "attempt": 3, "outcome": "SUCCESS", "errorType": None, "processingCount": 2,
            }),
        ]
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "processingCount trong log không bằng 1"):
                mod.run_tc09(make_args(), make_ctx(FakeSQS(), FakeLogs(ev_bad_pc), FakeDynamoDB([None])),
                             sleep_fn=lambda _: None, monotonic_fn=make_clock(), time_fn=lambda: 1_797_700_000.0)


if __name__ == "__main__":
    unittest.main()
