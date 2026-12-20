import argparse
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import test_partial_batch_tc12 as mod

ACCOUNT = "507796976785"
REGION = "us-east-1"
RUN_ID = "W305-20261220010000"
OK1_ID = RUN_ID + "-OK1"
FAULT_ID = RUN_ID + "-FAULT"
OK2_ID = RUN_ID + "-OK2"
GIT_SHA = "caf55091234567890abcdef1234567890abcdef1"
ZIP_SHA = "0yyCRSdm1edPksQEsfdcONYpLbDaWJGxnHCuhb6ICO8="
QUEUE_URL = "https://sqs.us-east-1.amazonaws.com/507796976785/lambda-powertools-baseline-queue"
DLQ_URL = "https://sqs.us-east-1.amazonaws.com/507796976785/lambda-powertools-baseline-dlq"
QUEUE_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:lambda-powertools-baseline-queue"
DLQ_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:lambda-powertools-baseline-dlq"


def make_args(apply=True, phase="all", state_file=None):
    return argparse.Namespace(
        account=ACCOUNT,
        region=REGION,
        run_id=RUN_ID,
        git_sha=GIT_SHA,
        zip_sha256_base64=ZIP_SHA,
        phase=phase,
        state_file=state_file,
        apply=apply,
    )


def make_clock(start_s=1_797_730_000.0, step_s=15.0):
    now = [start_s]

    def tick():
        val = now[0]
        now[0] += step_s
        return val

    return tick


def make_log_event(event_id, ts_ms, payload):
    return {"eventId": event_id, "timestamp": ts_ms, "message": json.dumps(payload)}


def make_order_item(order_id, total_amount="300000", processing_count="1"):
    return {
        "orderId": {"S": order_id},
        "processingCount": {"N": processing_count},
        "totalAmount": {"N": total_amount},
        "status": {"S": "PROCESSED"},
    }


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
    def __init__(self, items_by_id_seq):
        self._seq = {k: list(v) for k, v in items_by_id_seq.items()}
        self._last = {k: (v[-1] if v else None) for k, v in items_by_id_seq.items()}

    def get_item(self, TableName, Key, ConsistentRead=True):
        oid = Key["orderId"]["S"]
        seq = self._seq.get(oid, [])
        if seq:
            val = seq.pop(0)
            self._last[oid] = val
        else:
            val = self._last.get(oid)
        return {"Item": val} if val is not None else {}


class FakeSQS:
    def __init__(self, queue_counts_seq=None, dlq_counts_seq=None, dlq_messages=None, batch_ids=None):
        self.queue_counts_seq = list(queue_counts_seq or [{"avail": 0}])
        self.dlq_counts_seq = list(dlq_counts_seq or [{"avail": 0}])
        self.dlq_messages = list(dlq_messages or [])
        self.batch_ids = batch_ids or {"ok1": "msg-ok1", "fault": "msg-fault", "ok2": "msg-ok2"}
        self.sent_batches = []
        self.receive_calls = []

    def _next_counts(self, seq):
        raw = seq.pop(0) if len(seq) > 1 else seq[0]
        return {
            "ApproximateNumberOfMessages": str(raw.get("avail", 0)),
            "ApproximateNumberOfMessagesNotVisible": str(raw.get("not_vis", 0)),
            "ApproximateNumberOfMessagesDelayed": str(raw.get("delayed", 0)),
        }

    def get_queue_attributes(self, QueueUrl, AttributeNames):
        if QueueUrl == QUEUE_URL:
            return {"Attributes": self._next_counts(self.queue_counts_seq)}
        if QueueUrl == DLQ_URL:
            return {"Attributes": self._next_counts(self.dlq_counts_seq)}
        raise AssertionError(f"Unexpected QueueUrl: {QueueUrl}")

    def send_message_batch(self, QueueUrl, Entries):
        self.sent_batches.append((QueueUrl, Entries))
        return {
            "Successful": [{"Id": e["Id"], "MessageId": self.batch_ids[e["Id"]]} for e in Entries],
            "Failed": [],
        }

    def receive_message(self, **kwargs):
        self.receive_calls.append(kwargs)
        return {"Messages": [self.dlq_messages[0]]} if self.dlq_messages else {"Messages": []}


def make_ctx(sqs, logs, ddb, mapping_state="Enabled"):
    return {
        "orders": mod.target_order_ids(RUN_ID),
        "env": {
            "ORDERS_TABLE_NAME": mod.TABLE,
            "IDEMPOTENCY_TABLE_NAME": mod.IDEMPOTENCY_TABLE,
            "POWERTOOLS_LOG_LEVEL": "INFO",
            "ORDER_TEST_FAULT_MODE": "persistent",
            "ORDER_TEST_FAULT_ORDER_ID": FAULT_ID,
        },
        "mapping": {
            "UUID": "102e1ffb-a393-4298-a876-27c6c3d2f155",
            "State": mapping_state,
            "FunctionResponseTypes": ["ReportBatchItemFailures"],
        },
        "max_receive_count": 5,
        "queue_url": QUEUE_URL,
        "dlq_url": DLQ_URL,
        "queue_arn": QUEUE_ARN,
        "dlq_arn": DLQ_ARN,
        "sqs": sqs,
        "logs": logs,
        "ddb": ddb,
    }


def make_tc12_events(
    ok1_req="req-batch-1",
    fault_req_1="req-batch-1",
    ok2_req="req-batch-1",
    batch_size_1=3,
    fault_attempts=(1, 2, 3, 4, 5),
    ok1_extra_attempt=None,
    run_id=RUN_ID,
    base_ms=1_797_730_001_000,
):
    events = [
        make_log_event("ev-ok1-exec", base_ms, {
            "orderId": OK1_ID, "messageId": "msg-ok1", "runId": run_id, "attempt": 1,
            "requestId": ok1_req, "batchSize": batch_size_1, "outcome": "EXECUTED",
            "errorType": None, "processingCount": 1,
        }),
        make_log_event("ev-ok1-succ", base_ms + 20, {
            "orderId": OK1_ID, "messageId": "msg-ok1", "runId": run_id, "attempt": 1,
            "requestId": ok1_req, "batchSize": batch_size_1, "outcome": "SUCCESS",
            "errorType": None, "processingCount": 1,
        }),
        make_log_event("ev-ok2-exec", base_ms + 60, {
            "orderId": OK2_ID, "messageId": "msg-ok2", "runId": run_id, "attempt": 1,
            "requestId": ok2_req, "batchSize": batch_size_1, "outcome": "EXECUTED",
            "errorType": None, "processingCount": 1,
        }),
        make_log_event("ev-ok2-succ", base_ms + 80, {
            "orderId": OK2_ID, "messageId": "msg-ok2", "runId": run_id, "attempt": 1,
            "requestId": ok2_req, "batchSize": batch_size_1, "outcome": "SUCCESS",
            "errorType": None, "processingCount": 1,
        }),
    ]
    for idx, att in enumerate(fault_attempts, start=1):
        events.append(make_log_event(f"ev-fault-{idx}", base_ms + 40 + (idx - 1) * 60_000, {
            "orderId": FAULT_ID, "messageId": "msg-fault", "runId": run_id, "attempt": att,
            "requestId": fault_req_1 if att == 1 else f"req-retry-{att}",
            "batchSize": batch_size_1 if att == 1 else 1,
            "outcome": "FAILED", "errorType": "SimulatedPersistentError", "processingCount": None,
        }))
    if ok1_extra_attempt is not None:
        events.append(make_log_event("ev-ok1-retry", base_ms + 60_500, {
            "orderId": OK1_ID, "messageId": "msg-ok1", "runId": run_id, "attempt": ok1_extra_attempt,
            "requestId": "req-retry-ok1", "batchSize": 1, "outcome": "SUCCESS",
            "errorType": None, "processingCount": 1,
        }))
    return events


class TC12Tests(unittest.TestCase):
    def _dlq_fault_msg(self):
        return {
            "MessageId": "msg-fault",
            "Body": json.dumps({"orderId": FAULT_ID}),
            "Attributes": {"ApproximateReceiveCount": "6"},
        }

    def test_preflight_is_strictly_read_only(self):
        sqs = FakeSQS(queue_counts_seq=[{"avail": 0}], dlq_counts_seq=[{"avail": 0}])
        ddb = FakeDynamoDB({OK1_ID: [None], FAULT_ID: [None], OK2_ID: [None]})
        ctx = make_ctx(sqs, FakeLogs([]), ddb, mapping_state="Disabled")
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.run_tc12(make_args(apply=False), ctx, sleep_fn=lambda _: None)
        self.assertIn("TC12 PREFLIGHT PASS", buf.getvalue())
        self.assertEqual(sqs.sent_batches, [])
        self.assertEqual(sqs.receive_calls, [])

    def test_tc12_pass_same_invocation_and_only_fault_retried(self):
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}, {"avail": 0}, {"avail": 0}],
            dlq_counts_seq=[{"avail": 0}, {"avail": 1}, {"avail": 1}],
            dlq_messages=[self._dlq_fault_msg()],
        )
        ddb = FakeDynamoDB({
            OK1_ID: [None, make_order_item(OK1_ID, "300000")],
            FAULT_ID: [None],
            OK2_ID: [None, make_order_item(OK2_ID, "200000")],
        })
        logs = FakeLogs(make_tc12_events())
        ctx = make_ctx(sqs, logs, ddb)
        clock = make_clock(1_797_730_000.0, step_s=15.0)
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.run_tc12(
                make_args(apply=True), ctx,
                sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_730_000.0,
                timeout_seconds=120, check_interval_seconds=1,
            )
        output = buf.getvalue()
        self.assertIn("TC12 PASS", output)
        self.assertIn('"requestId": "req-batch-1"', output)
        self.assertIn('"batchSize": 3', output)
        self.assertIn("Fault observed receives: [1, 2, 3, 4, 5]", output)

    def _make_invocation_rows(self, assignments):
        orders = mod.target_order_ids(RUN_ID)
        rows = []

        for key, (request_id, batch_size) in assignments.items():
            rows.append((0, {
                "orderId": orders[key],
                "attempt": 1,
                "requestId": request_id,
                "batchSize": batch_size,
                "outcome": "FAILED" if key == "fault" else "SUCCESS",
            }))

        return rows

    def test_tc12_pass_mixed_batch_with_ok1(self):
        rows = self._make_invocation_rows({
            "ok1": ("req-A", 2),
            "fault": ("req-A", 2),
            "ok2": ("req-B", 1),
        })

        self.assertEqual(
            mod.verify_same_invocation(rows, mod.target_order_ids(RUN_ID)),
            ("req-A", 2),
        )

    def test_tc12_pass_mixed_batch_with_ok2(self):
        rows = self._make_invocation_rows({
            "ok1": ("req-A", 1),
            "fault": ("req-B", 2),
            "ok2": ("req-B", 2),
        })

        self.assertEqual(
            mod.verify_same_invocation(rows, mod.target_order_ids(RUN_ID)),
            ("req-B", 2),
        )

    def test_tc12_inconclusive_when_fault_is_isolated(self):
        rows = self._make_invocation_rows({
            "ok1": ("req-A", 2),
            "fault": ("req-B", 1),
            "ok2": ("req-A", 2),
        })

        with self.assertRaisesRegex(RuntimeError, "TC12 INCONCLUSIVE"):
            mod.verify_same_invocation(rows, mod.target_order_ids(RUN_ID))

    def test_tc12_inconclusive_when_all_records_are_isolated(self):
        rows = self._make_invocation_rows({
            "ok1": ("req-A", 1),
            "fault": ("req-B", 1),
            "ok2": ("req-C", 1),
        })

        with self.assertRaisesRegex(RuntimeError, "TC12 INCONCLUSIVE"):
            mod.verify_same_invocation(rows, mod.target_order_ids(RUN_ID))

    def test_tc12_rejects_inconsistent_batch_membership(self):
        rows = self._make_invocation_rows({
            "ok1": ("req-A", 2),
            "fault": ("req-A", 2),
            "ok2": ("req-A", 2),
        })

        with self.assertRaisesRegex(RuntimeError, "Unexpected batch membership"):
            mod.verify_same_invocation(rows, mod.target_order_ids(RUN_ID))

    def test_tc12_rejects_inconsistent_batch_size(self):
        rows = self._make_invocation_rows({
            "ok1": ("req-A", 2),
            "fault": ("req-A", 3),
            "ok2": ("req-B", 1),
        })

        with self.assertRaisesRegex(RuntimeError, "Inconsistent batchSize"):
            mod.verify_same_invocation(rows, mod.target_order_ids(RUN_ID))

    def test_tc12_waits_for_incomplete_logs(self):
        rows = self._make_invocation_rows({
            "ok1": ("req-A", 2),
            "fault": ("req-A", 2),
        })

        self.assertIsNone(
            mod.verify_same_invocation(rows, mod.target_order_ids(RUN_ID))
        )

    def test_tc12_rejects_valid_record_retried(self):
        sqs = FakeSQS(queue_counts_seq=[{"avail": 0}], dlq_counts_seq=[{"avail": 0}])
        ddb = FakeDynamoDB({OK1_ID: [None], FAULT_ID: [None], OK2_ID: [None]})
        logs = FakeLogs(make_tc12_events(ok1_extra_attempt=2))
        ctx = make_ctx(sqs, logs, ddb)
        clock = make_clock(1_797_730_000.0, step_s=10.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "đơn hợp lệ .* bị retry"):
                mod.run_tc12(
                    make_args(apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_730_000.0,
                    timeout_seconds=60, check_interval_seconds=1,
                )

    def test_tc12_rejects_wrong_fault_attempts_or_correlation(self):
        sqs = FakeSQS(queue_counts_seq=[{"avail": 0}], dlq_counts_seq=[{"avail": 0}])
        ddb = FakeDynamoDB({OK1_ID: [None], FAULT_ID: [None], OK2_ID: [None]})
        logs_bad_att = FakeLogs(make_tc12_events(fault_attempts=(1, 2, 3, 4, 6)))
        ctx = make_ctx(sqs, logs_bad_att, ddb)
        clock = make_clock(1_797_730_000.0, step_s=10.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "attempt của đơn lỗi ngoài phạm vi 1..5"):
                mod.run_tc12(
                    make_args(apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_730_000.0,
                    timeout_seconds=60, check_interval_seconds=1,
                )

        sqs2 = FakeSQS(queue_counts_seq=[{"avail": 0}], dlq_counts_seq=[{"avail": 0}])
        ddb2 = FakeDynamoDB({OK1_ID: [None], FAULT_ID: [None], OK2_ID: [None]})
        logs_bad_run = FakeLogs(make_tc12_events(run_id="W305-19990101000000"))
        ctx2 = make_ctx(sqs2, logs_bad_run, ddb2)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "runId không khớp"):
                mod.run_tc12(
                    make_args(apply=True), ctx2,
                    sleep_fn=lambda _: None, monotonic_fn=make_clock(), time_fn=lambda: 1_797_730_000.0,
                    timeout_seconds=60, check_interval_seconds=1,
                )

    def test_tc12_enqueue_and_verify_two_phase_flow(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = str(Path(tmp) / "tc12_state.json")
            sqs_enq = FakeSQS(queue_counts_seq=[{"avail": 0}], dlq_counts_seq=[{"avail": 0}])
            ddb_enq = FakeDynamoDB({OK1_ID: [None], FAULT_ID: [None], OK2_ID: [None]})
            ctx_enq = make_ctx(sqs_enq, FakeLogs([]), ddb_enq, mapping_state="Disabled")
            with redirect_stdout(io.StringIO()):
                mod.run_tc12(
                    make_args(apply=True, phase="enqueue", state_file=state_path),
                    ctx_enq, time_fn=lambda: 1_797_730_000.0,
                )
            self.assertEqual(len(sqs_enq.sent_batches), 1)

            sqs_ver = FakeSQS(
                queue_counts_seq=[{"avail": 0}, {"avail": 0}],
                dlq_counts_seq=[{"avail": 1}, {"avail": 1}],
                dlq_messages=[self._dlq_fault_msg()],
            )
            ddb_ver = FakeDynamoDB({
                OK1_ID: [make_order_item(OK1_ID, "300000")],
                FAULT_ID: [None],
                OK2_ID: [make_order_item(OK2_ID, "200000")],
            })
            ctx_ver = make_ctx(sqs_ver, FakeLogs(make_tc12_events()), ddb_ver, mapping_state="Enabled")
            buf = io.StringIO()
            with redirect_stdout(buf):
                mod.run_tc12(
                    make_args(apply=True, phase="verify", state_file=state_path),
                    ctx_ver, sleep_fn=lambda _: None, monotonic_fn=make_clock(),
                    timeout_seconds=120, check_interval_seconds=1,
                )
            self.assertIn("TC12 PASS", buf.getvalue())

    def test_check_common_requires_report_batch_item_failures(self):
        fn_arn = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{mod.CONSUMER}"

        def build_session(response_types):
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
                        "Environment": {
                            "Variables": {
                                "ORDERS_TABLE_NAME": mod.TABLE,
                                "IDEMPOTENCY_TABLE_NAME": mod.IDEMPOTENCY_TABLE,
                                "POWERTOOLS_LOG_LEVEL": "INFO",
                                "ORDER_TEST_FAULT_MODE": "persistent",
                                "ORDER_TEST_FAULT_ORDER_ID": FAULT_ID,
                            }
                        },
                    }

                def list_tags(self, Resource):
                    return {"Tags": dict(mod.TAGS)}

                def get_paginator(self, name):
                    return FakePaginator([{
                        "EventSourceMappings": [{
                            "UUID": "102e1ffb-a393-4298-a876-27c6c3d2f155",
                            "EventSourceArn": QUEUE_ARN,
                            "FunctionArn": fn_arn,
                            "FunctionResponseTypes": response_types,
                            "BatchSize": 5,
                            "MaximumBatchingWindowInSeconds": 0,
                            "ScalingConfig": {"MaximumConcurrency": 5},
                            "State": "Disabled",
                        }]
                    }])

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

        with redirect_stdout(io.StringIO()):
            ctx = mod.check_common(make_args(apply=False), session=build_session(["ReportBatchItemFailures"]))
        self.assertEqual(ctx["max_receive_count"], 5)

        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "ReportBatchItemFailures"):
                mod.check_common(make_args(apply=False), session=build_session([]))


if __name__ == "__main__":
    unittest.main()
