import argparse
import io
import json
import unittest
from contextlib import redirect_stdout

from scripts import test_dlq_tc10_tc11 as mod

ACCOUNT = "507796976785"
REGION = "us-east-1"
RUN_ID = "W304-20261220000000"
ORDER_ID = RUN_ID + "-FAULT"
GIT_SHA = "30923d74de82d2fa33f41138553d6c0b14b82a51"
ZIP_SHA = "0yyCRSdm1edPksQEsfdcONYpLbDaWJGxnHCuhb6ICO8="
QUEUE_URL = "https://sqs.us-east-1.amazonaws.com/507796976785/lambda-powertools-baseline-queue"
DLQ_URL = "https://sqs.us-east-1.amazonaws.com/507796976785/lambda-powertools-baseline-dlq"
QUEUE_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:lambda-powertools-baseline-queue"
DLQ_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:lambda-powertools-baseline-dlq"


def make_args(phase="tc10", apply=True, run_id=RUN_ID, function_response_mode="any"):
    return argparse.Namespace(
        phase=phase,
        account=ACCOUNT,
        region=REGION,
        run_id=run_id,
        git_sha=GIT_SHA,
        zip_sha256_base64=ZIP_SHA,
        function_response_mode=function_response_mode,
        apply=apply,
    )


def make_clock(start_s=1_797_726_000.0, step_s=1.0):
    now = [start_s]

    def tick():
        val = now[0]
        now[0] += step_s
        return val

    return tick


def make_log_event(event_id, ts_ms, payload):
    return {
        "eventId": event_id,
        "timestamp": ts_ms,
        "message": json.dumps(payload),
    }


def make_order_item(processing_count="1", total_amount="300000", status="PROCESSED"):
    return {
        "orderId": {"S": ORDER_ID},
        "processingCount": {"N": processing_count},
        "totalAmount": {"N": total_amount},
        "status": {"S": status},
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
    def __init__(
        self,
        queue_counts_seq=None,
        dlq_counts_seq=None,
        sent_message_id="msg-tc10-001",
        dlq_messages=None,
        list_move_tasks_seq=None,
        start_move_result=None,
        start_move_error=None,
        list_move_error=None,
    ):
        self.queue_counts_seq = list(queue_counts_seq or [{"0": 0}])
        self.dlq_counts_seq = list(dlq_counts_seq or [{"0": 0}])
        self.sent_message_id = sent_message_id
        self.dlq_messages = list(dlq_messages or [])
        self.list_move_tasks_seq = list(list_move_tasks_seq or [[]])
        self.start_move_result = start_move_result or {"TaskHandle": "handle-current"}
        self.start_move_error = start_move_error
        self.list_move_error = list_move_error
        self.sent_bodies = []
        self.receive_calls = []
        self.start_move_calls = []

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
        raise AssertionError(f"Unexpected queue URL: {QueueUrl}")

    def send_message(self, QueueUrl, MessageBody):
        self.sent_bodies.append((QueueUrl, json.loads(MessageBody)))
        return {"MessageId": self.sent_message_id}

    def receive_message(self, **kwargs):
        self.receive_calls.append(kwargs)
        if not self.dlq_messages:
            return {"Messages": []}
        msg = self.dlq_messages[0]
        return {"Messages": [msg]}

    def list_message_move_tasks(self, **kwargs):
        if self.list_move_error is not None:
            raise self.list_move_error
        item = self.list_move_tasks_seq.pop(0) if len(self.list_move_tasks_seq) > 1 else self.list_move_tasks_seq[0]
        if isinstance(item, Exception):
            raise item
        return {"Results": item}

    def start_message_move_task(self, **kwargs):
        self.start_move_calls.append(kwargs)
        if self.start_move_error is not None:
            raise self.start_move_error
        return self.start_move_result


def make_ctx(sqs, logs, ddb, fault_mode="persistent", fault_target=ORDER_ID, mapping_state="Enabled"):
    env = {
        "ORDERS_TABLE_NAME": mod.TABLE,
        "IDEMPOTENCY_TABLE_NAME": mod.IDEMPOTENCY_TABLE,
        "POWERTOOLS_LOG_LEVEL": "INFO",
        "ORDER_TEST_FAULT_MODE": fault_mode,
    }
    if fault_target is not None:
        env["ORDER_TEST_FAULT_ORDER_ID"] = fault_target
    return {
        "order_id": ORDER_ID,
        "env": env,
        "mapping": {"UUID": "102e1ffb-a393-4298-a876-27c6c3d2f155", "State": mapping_state},
        "max_receive_count": 5,
        "queue_url": QUEUE_URL,
        "dlq_url": DLQ_URL,
        "queue_arn": QUEUE_ARN,
        "dlq_arn": DLQ_ARN,
        "sqs": sqs,
        "logs": logs,
        "ddb": ddb,
    }


def make_client_error(code, message="err"):
    return mod.ClientError({"Error": {"Code": code, "Message": message}}, "TestOp")


class TC10Tests(unittest.TestCase):
    def _tc10_events(self, attempts, message_id="msg-tc10-001", run_id=RUN_ID,
                     error_type="SimulatedPersistentError", base_ms=1_797_726_001_000):
        return [
            make_log_event(
                f"ev-{idx}",
                base_ms + idx * 60_000,
                {
                    "orderId": ORDER_ID,
                    "messageId": message_id,
                    "runId": run_id,
                    "attempt": attempt,
                    "outcome": "FAILED",
                    "errorType": error_type,
                    "processingCount": None,
                },
            )
            for idx, attempt in enumerate(attempts, start=1)
        ]

    def _dlq_msg(self, message_id="msg-tc10-001", order_id=ORDER_ID):
        return {
            "MessageId": message_id,
            "Body": json.dumps({"orderId": order_id}),
            "Attributes": {"ApproximateReceiveCount": "6"},
        }

    def test_tc10_pass_exact_attempts_1_to_5(self):
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}, {"avail": 0}, {"avail": 0}],
            dlq_counts_seq=[{"avail": 0}, {"avail": 1}, {"avail": 1}],
            dlq_messages=[self._dlq_msg()],
        )
        logs = FakeLogs(self._tc10_events([1, 2, 3, 4, 5]))
        ddb = FakeDynamoDB([None])
        ctx = make_ctx(sqs, logs, ddb, fault_mode="persistent", fault_target=ORDER_ID)
        clock = make_clock(1_797_726_000.0, step_s=15.0)
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.run_tc10(
                make_args("tc10", apply=True), ctx,
                sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                timeout_seconds=120, check_interval_seconds=1,
            )
        output = buf.getvalue()
        self.assertIn("Observed receives: [1, 2, 3, 4, 5]", output)
        self.assertIn("TC10 PASS", output)

    def test_tc10_rejects_wrong_attempt_range_2_to_6(self):
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}, {"avail": 0}, {"avail": 0}],
            dlq_counts_seq=[{"avail": 0}, {"avail": 1}, {"avail": 1}],
            dlq_messages=[self._dlq_msg()],
        )
        logs = FakeLogs(self._tc10_events([2, 3, 4, 5, 6]))
        ddb = FakeDynamoDB([None])
        ctx = make_ctx(sqs, logs, ddb)
        clock = make_clock(1_797_726_000.0, step_s=10.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "attempt không nằm trong phạm vi 1..5"):
                mod.run_tc10(
                    make_args("tc10", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    timeout_seconds=60, check_interval_seconds=1,
                )

    def test_tc10_rejects_missing_attempt_even_if_dlq_has_message(self):
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}, {"avail": 0}, {"avail": 0}],
            dlq_counts_seq=[{"avail": 0}, {"avail": 1}, {"avail": 1}],
            dlq_messages=[self._dlq_msg()],
        )
        logs = FakeLogs(self._tc10_events([1, 2, 3, 4]))
        ddb = FakeDynamoDB([None])
        ctx = make_ctx(sqs, logs, ddb)
        clock = make_clock(1_797_726_000.0, step_s=30.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "TC10 chưa đủ minh chứng"):
                mod.run_tc10(
                    make_args("tc10", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    timeout_seconds=60, check_interval_seconds=1,
                )

    def test_tc10_rejects_wrong_run_id_correlation(self):
        sqs = FakeSQS(queue_counts_seq=[{"avail": 0}], dlq_counts_seq=[{"avail": 0}])
        logs = FakeLogs(self._tc10_events([1, 2, 3, 4, 5], run_id="W304-19990101000000"))
        ddb = FakeDynamoDB([None])
        ctx = make_ctx(sqs, logs, ddb)
        clock = make_clock(1_797_726_000.0, step_s=10.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "runId không khớp"):
                mod.run_tc10(
                    make_args("tc10", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    timeout_seconds=60, check_interval_seconds=1,
                )

    def test_tc10_rejects_wrong_message_id_correlation(self):
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 0}],
            sent_message_id="msg-tc10-expected",
        )
        logs = FakeLogs(self._tc10_events([1, 2, 3, 4, 5], message_id="msg-tc10-other"))
        ddb = FakeDynamoDB([None])
        ctx = make_ctx(sqs, logs, ddb)
        clock = make_clock(1_797_726_000.0, step_s=10.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "messageId không khớp"):
                mod.run_tc10(
                    make_args("tc10", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    timeout_seconds=60, check_interval_seconds=1,
                )


    def test_tc10_pass_with_improved_emf_and_fields(self):
        base_ms = 1_797_726_001_000
        events = [
            {"eventId": "emf-1", "timestamp": base_ms, "message": json.dumps({"_aws": {"CloudWatchMetrics": []}})},
        ] + [
            make_log_event(
                f"ev-imp-{idx}",
                base_ms + idx * 60_000,
                {
                    "orderId": ORDER_ID,
                    "messageId": "msg-tc10-001",
                    "runId": RUN_ID,
                    "requestId": f"req-{idx}",
                    "batchSize": 1,
                    "attempt": attempt,
                    "outcome": "FAILED",
                    "errorType": "SimulatedPersistentError",
                    "processingCount": None,
                },
            )
            for idx, attempt in enumerate([1, 2, 3, 4, 5], start=1)
        ]
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}, {"avail": 0}, {"avail": 0}],
            dlq_counts_seq=[{"avail": 0}, {"avail": 1}, {"avail": 1}],
            dlq_messages=[self._dlq_msg()],
        )
        ctx = make_ctx(sqs, FakeLogs(events), FakeDynamoDB([None]))
        clock = make_clock(1_797_726_000.0, step_s=15.0)
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.run_tc10(
                make_args("tc10", apply=True), ctx,
                sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                timeout_seconds=120, check_interval_seconds=1,
            )
        output = buf.getvalue()
        self.assertIn("TC10 PASS", output)
        self.assertIn('"batchSize": 1', output)


class TC11Tests(unittest.TestCase):
    def _dlq_msg(self, message_id="msg-pre-redrive"):
        return {
            "MessageId": message_id,
            "Body": json.dumps({"orderId": ORDER_ID}),
            "Attributes": {"ApproximateReceiveCount": "7"},
        }

    def _tc11_events(self, executed_msg_id="msg-post-redrive", success_msg_id="msg-post-redrive",
                     run_id=RUN_ID, base_ms=1_797_726_005_000):
        return [
            make_log_event("ev-exec", base_ms, {
                "orderId": ORDER_ID,
                "messageId": executed_msg_id,
                "runId": run_id,
                "attempt": 1,
                "outcome": "EXECUTED",
                "errorType": None,
                "processingCount": 1,
            }),
            make_log_event("ev-succ", base_ms + 50, {
                "orderId": ORDER_ID,
                "messageId": success_msg_id,
                "runId": run_id,
                "attempt": 1,
                "outcome": "SUCCESS",
                "errorType": None,
                "processingCount": 1,
            }),
        ]

    def test_tc11_preflight_notes_receive_message_side_effect_and_does_not_redrive(self):
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
        )
        ctx = make_ctx(sqs, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.run_tc11(make_args("tc11", apply=False), ctx, sleep_fn=lambda _: None)
        output = buf.getvalue()
        self.assertIn("TC11 PREFLIGHT PASS", output)
        self.assertIn("ApproximateReceiveCount", output)
        self.assertEqual(sqs.start_move_calls, [])
        self.assertEqual(len(sqs.receive_calls), 1)
        self.assertEqual(sqs.receive_calls[0]["VisibilityTimeout"], 0)

    def test_tc11_pass_with_different_post_redrive_message_id_and_handle_pinning(self):
        old_task = {
            "Status": "COMPLETED",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "ApproximateNumberOfMessagesMoved": 1,
            "ApproximateNumberOfMessagesToMove": 1,
            "StartedTimestamp": 1_797_725_000_000,
        }
        running_current = {
            "TaskHandle": "handle-current",
            "Status": "RUNNING",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "ApproximateNumberOfMessagesMoved": 0,
            "StartedTimestamp": 1_797_726_001_000,
        }
        completed_current = {
            "Status": "COMPLETED",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "ApproximateNumberOfMessagesMoved": 1,
            "ApproximateNumberOfMessagesToMove": 1,
            "StartedTimestamp": 1_797_726_001_000,
        }
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}, {"avail": 0}, {"avail": 0}],
            dlq_counts_seq=[{"avail": 1}, {"avail": 0}, {"avail": 0}],
            dlq_messages=[self._dlq_msg("msg-before-redrive")],
            list_move_tasks_seq=[
                [old_task],
                [running_current, old_task],
                [completed_current, old_task],
            ],
            start_move_result={"TaskHandle": "handle-current"},
        )
        logs = FakeLogs(self._tc11_events("msg-after-redrive-new", "msg-after-redrive-new"))
        ddb = FakeDynamoDB([None, make_order_item()])
        ctx = make_ctx(sqs, logs, ddb, fault_mode="off", fault_target=None)
        clock = make_clock(1_797_726_000.0, step_s=15.0)
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.run_tc11(
                make_args("tc11", apply=True), ctx,
                sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                move_timeout_seconds=120, process_timeout_seconds=120, check_interval_seconds=1,
            )
        output = buf.getvalue()
        self.assertIn("TC11 PASS", output)
        self.assertIn("msg-before-redrive", output)
        self.assertIn("msg-after-redrive-new", output)

    def test_tc11_does_not_accept_preexisting_completed_task_as_current(self):
        old_task = {
            "Status": "COMPLETED",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "ApproximateNumberOfMessagesMoved": 1,
            "ApproximateNumberOfMessagesToMove": 1,
            "StartedTimestamp": 1_797_725_999_000,
        }
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
            list_move_tasks_seq=[[old_task], [old_task]],
            start_move_result={"TaskHandle": "handle-new"},
        )
        ctx = make_ctx(sqs, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        clock = make_clock(1_797_726_000.0, step_s=20.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Không xác minh được native SQS redrive task"):
                mod.run_tc11(
                    make_args("tc11", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    move_timeout_seconds=40, process_timeout_seconds=40, check_interval_seconds=1,
                )

    def test_tc11_stops_when_redrive_task_is_ambiguous(self):
        cand1 = {
            "Status": "COMPLETED",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "ApproximateNumberOfMessagesMoved": 1,
            "StartedTimestamp": 1_797_726_001_000,
        }
        cand2 = {
            "Status": "COMPLETED",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "ApproximateNumberOfMessagesMoved": 1,
            "StartedTimestamp": 1_797_726_002_000,
        }
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
            list_move_tasks_seq=[[], [cand1, cand2]],
            start_move_result={"TaskHandle": "handle-ambiguous"},
        )
        ctx = make_ctx(sqs, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        clock = make_clock(1_797_726_000.0, step_s=5.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Không thể xác định duy nhất redrive task"):
                mod.run_tc11(
                    make_args("tc11", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    move_timeout_seconds=60, process_timeout_seconds=60, check_interval_seconds=1,
                )

    def test_tc11_rejects_wrong_destination_arn_on_matching_handle(self):
        wrong_dest = {
            "TaskHandle": "handle-current",
            "Status": "RUNNING",
            "SourceArn": DLQ_ARN,
            "DestinationArn": f"arn:aws:sqs:{REGION}:{ACCOUNT}:other-queue",
            "StartedTimestamp": 1_797_726_001_000,
        }
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
            list_move_tasks_seq=[[], [wrong_dest]],
            start_move_result={"TaskHandle": "handle-current"},
        )
        ctx = make_ctx(sqs, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        clock = make_clock(1_797_726_000.0, step_s=5.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "sai SourceArn hoặc DestinationArn"):
                mod.run_tc11(
                    make_args("tc11", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    move_timeout_seconds=60, process_timeout_seconds=60, check_interval_seconds=1,
                )

    def test_tc11_rejects_completed_task_with_moved_count_not_equal_to_1(self):
        for bad_moved in (0, 2):
            with self.subTest(bad_moved=bad_moved):
                completed_bad = {
                    "Status": "COMPLETED",
                    "SourceArn": DLQ_ARN,
                    "DestinationArn": QUEUE_ARN,
                    "ApproximateNumberOfMessagesMoved": bad_moved,
                    "ApproximateNumberOfMessagesToMove": bad_moved,
                    "StartedTimestamp": 1_797_726_001_000,
                }
                sqs = FakeSQS(
                    queue_counts_seq=[{"avail": 0}],
                    dlq_counts_seq=[{"avail": 1}],
                    dlq_messages=[self._dlq_msg()],
                    list_move_tasks_seq=[[], [completed_bad]],
                    start_move_result={"TaskHandle": "handle-current"},
                )
                ctx = make_ctx(sqs, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
                clock = make_clock(1_797_726_000.0, step_s=5.0)
                with redirect_stdout(io.StringIO()):
                    with self.assertRaisesRegex(RuntimeError, "số message được chuyển không bằng 1"):
                        mod.run_tc11(
                            make_args("tc11", apply=True), ctx,
                            sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                            move_timeout_seconds=60, process_timeout_seconds=60, check_interval_seconds=1,
                        )

    def test_tc11_distinguishes_access_denied_from_other_api_errors(self):
        sqs_denied = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
            list_move_tasks_seq=[[]],
            start_move_error=make_client_error("AccessDeniedException", "not authorized"),
        )
        ctx_denied = make_ctx(sqs_denied, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        buf = io.StringIO()
        with redirect_stdout(buf):
            with self.assertRaises(mod.RedriveAccessDeniedError):
                mod.run_tc11(make_args("tc11", apply=True), ctx_denied, sleep_fn=lambda _: None)
        self.assertIn("TC11 BLOCKED (Learner Lab)", buf.getvalue())

        sqs_api_err = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
            list_move_tasks_seq=[[]],
            start_move_error=make_client_error("InvalidParameterValue", "bad arn"),
        )
        ctx_api_err = make_ctx(sqs_api_err, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        buf2 = io.StringIO()
        with redirect_stdout(buf2):
            with self.assertRaises(RuntimeError) as cm:
                mod.run_tc11(make_args("tc11", apply=True), ctx_api_err, sleep_fn=lambda _: None)
        self.assertNotIsInstance(cm.exception, mod.RedriveAccessDeniedError)
        self.assertIn("Lỗi AWS API hoặc cấu hình", str(cm.exception))
        self.assertNotIn("TC11 BLOCKED (Learner Lab)", buf2.getvalue())

    def test_tc11_rejects_executed_and_success_from_different_messages(self):
        completed = {
            "Status": "COMPLETED",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "ApproximateNumberOfMessagesMoved": 1,
            "ApproximateNumberOfMessagesToMove": 1,
            "StartedTimestamp": 1_797_726_001_000,
        }
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}, {"avail": 0}, {"avail": 0}],
            dlq_counts_seq=[{"avail": 1}, {"avail": 0}, {"avail": 0}],
            dlq_messages=[self._dlq_msg()],
            list_move_tasks_seq=[[], [completed]],
            start_move_result={"TaskHandle": "handle-current"},
        )
        logs = FakeLogs(self._tc11_events(executed_msg_id="msg-post-A", success_msg_id="msg-post-B"))
        ddb = FakeDynamoDB([None, make_order_item()])
        ctx = make_ctx(sqs, logs, ddb, fault_mode="off", fault_target=None)
        clock = make_clock(1_797_726_000.0, step_s=10.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "EXECUTED và SUCCESS không thuộc cùng một messageId"):
                mod.run_tc11(
                    make_args("tc11", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    move_timeout_seconds=60, process_timeout_seconds=60, check_interval_seconds=1,
                )

    def test_tc11_rejects_wrong_run_id_in_post_redrive_logs(self):
        completed = {
            "Status": "COMPLETED",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "ApproximateNumberOfMessagesMoved": 1,
            "ApproximateNumberOfMessagesToMove": 1,
            "StartedTimestamp": 1_797_726_001_000,
        }
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}, {"avail": 0}, {"avail": 0}],
            dlq_counts_seq=[{"avail": 1}, {"avail": 0}, {"avail": 0}],
            dlq_messages=[self._dlq_msg()],
            list_move_tasks_seq=[[], [completed]],
            start_move_result={"TaskHandle": "handle-current"},
        )
        logs = FakeLogs(self._tc11_events(run_id="W304-19990101000000"))
        ddb = FakeDynamoDB([None, make_order_item()])
        ctx = make_ctx(sqs, logs, ddb, fault_mode="off", fault_target=None)
        clock = make_clock(1_797_726_000.0, step_s=10.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "runId không khớp"):
                mod.run_tc11(
                    make_args("tc11", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    move_timeout_seconds=60, process_timeout_seconds=60, check_interval_seconds=1,
                )

    def test_tc11_rejects_preexisting_running_redrive_task(self):
        running_other = {
            "TaskHandle": "handle-other-running",
            "Status": "RUNNING",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "StartedTimestamp": 1_797_725_990_000,
        }
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
            list_move_tasks_seq=[[running_other]],
        )
        ctx = make_ctx(sqs, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Đang có native redrive task khác hoạt động"):
                mod.run_tc11(make_args("tc11", apply=True), ctx, sleep_fn=lambda _: None)
        self.assertEqual(sqs.start_move_calls, [])

    def test_tc11_ignores_task_with_different_task_handle(self):
        other_running = {
            "TaskHandle": "handle-someone-else",
            "Status": "RUNNING",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "StartedTimestamp": 1_797_726_001_000,
        }
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
            list_move_tasks_seq=[[], [other_running]],
            start_move_result={"TaskHandle": "handle-ours"},
        )
        ctx = make_ctx(sqs, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        clock = make_clock(1_797_726_000.0, step_s=20.0)
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Không xác minh được native SQS redrive task"):
                mod.run_tc11(
                    make_args("tc11", apply=True), ctx,
                    sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                    move_timeout_seconds=40, process_timeout_seconds=40, check_interval_seconds=1,
                )

    def test_tc11_list_move_tasks_distinguishes_access_denied_from_throttling(self):
        sqs_denied = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
            list_move_error=make_client_error("AccessDenied", "denied"),
        )
        ctx_denied = make_ctx(sqs_denied, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        with redirect_stdout(io.StringIO()):
            with self.assertRaises(mod.RedriveAccessDeniedError):
                mod.run_tc11(make_args("tc11", apply=True), ctx_denied, sleep_fn=lambda _: None)

        sqs_throttle = FakeSQS(
            queue_counts_seq=[{"avail": 0}],
            dlq_counts_seq=[{"avail": 1}],
            dlq_messages=[self._dlq_msg()],
            list_move_error=make_client_error("ThrottlingException", "rate exceeded"),
        )
        ctx_throttle = make_ctx(sqs_throttle, FakeLogs([]), FakeDynamoDB([None]), fault_mode="off", fault_target=None)
        with redirect_stdout(io.StringIO()):
            with self.assertRaises(RuntimeError) as cm:
                mod.run_tc11(make_args("tc11", apply=True), ctx_throttle, sleep_fn=lambda _: None)
        self.assertNotIsInstance(cm.exception, mod.RedriveAccessDeniedError)
        self.assertIn("Lỗi AWS API hoặc cấu hình", str(cm.exception))


    def test_tc11_pass_with_improved_emf_and_created_flag(self):
        completed = {
            "Status": "COMPLETED",
            "SourceArn": DLQ_ARN,
            "DestinationArn": QUEUE_ARN,
            "ApproximateNumberOfMessagesMoved": 1,
            "ApproximateNumberOfMessagesToMove": 1,
            "StartedTimestamp": 1_797_726_001_000,
        }
        base_ms = 1_797_726_005_000
        events = [
            {"eventId": "emf-1", "timestamp": base_ms, "message": json.dumps({"_aws": {"CloudWatchMetrics": []}})},
            make_log_event("ev-exec", base_ms + 10, {
                "orderId": ORDER_ID, "messageId": "msg-post-redrive", "runId": RUN_ID,
                "requestId": "req-redrive", "batchSize": 1, "created": True,
                "attempt": 1, "outcome": "EXECUTED", "errorType": None, "processingCount": 1,
            }),
            make_log_event("ev-succ", base_ms + 50, {
                "orderId": ORDER_ID, "messageId": "msg-post-redrive", "runId": RUN_ID,
                "requestId": "req-redrive", "batchSize": 1, "created": True,
                "attempt": 1, "outcome": "SUCCESS", "errorType": None, "processingCount": 1,
            }),
        ]
        sqs = FakeSQS(
            queue_counts_seq=[{"avail": 0}, {"avail": 0}, {"avail": 0}],
            dlq_counts_seq=[{"avail": 1}, {"avail": 0}, {"avail": 0}],
            dlq_messages=[self._dlq_msg("msg-before-redrive")],
            list_move_tasks_seq=[[], [completed]],
            start_move_result={"TaskHandle": "handle-current"},
        )
        ctx = make_ctx(sqs, FakeLogs(events), FakeDynamoDB([None, make_order_item()]), fault_mode="off", fault_target=None)
        clock = make_clock(1_797_726_000.0, step_s=15.0)
        buf = io.StringIO()
        with redirect_stdout(buf):
            mod.run_tc11(
                make_args("tc11", apply=True), ctx,
                sleep_fn=lambda _: None, monotonic_fn=clock, time_fn=lambda: 1_797_726_000.0,
                move_timeout_seconds=120, process_timeout_seconds=120, check_interval_seconds=1,
            )
        output = buf.getvalue()
        self.assertIn("TC11 PASS", output)
        self.assertIn('"created": true', output)


class CommonSafetyCheckTests(unittest.TestCase):
    def _make_session(
        self,
        account=ACCOUNT,
        consumer_tags=None,
        consumer_concurrency=5,
        max_receive_count=5,
        function_response_types=None,
        extra_env=None,
    ):
        tags = dict(mod.TAGS) if consumer_tags is None else consumer_tags
        fn_arn = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{mod.CONSUMER}"
        env_vars = {
            "ORDERS_TABLE_NAME": mod.TABLE,
            "IDEMPOTENCY_TABLE_NAME": mod.IDEMPOTENCY_TABLE,
            "POWERTOOLS_LOG_LEVEL": "INFO",
            "ORDER_TEST_FAULT_MODE": "off",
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
                return {"Account": account}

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
                return {"Tags": tags}

            def get_paginator(self, name):
                return FakePaginator([{"EventSourceMappings": [mapping]}])

            def get_function_concurrency(self, FunctionName):
                if FunctionName == mod.CONSUMER:
                    return {"ReservedConcurrentExecutions": consumer_concurrency}
                return {"ReservedConcurrentExecutions": 2}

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
                                "maxReceiveCount": max_receive_count,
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

    def test_check_common_preserves_ownership_account_concurrency_and_mode_labels(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            ctx = mod.check_common(make_args("tc11", apply=False), session=self._make_session())
        self.assertEqual(ctx["max_receive_count"], 5)
        self.assertIn("ReceiveMessage VisibilityTimeout=0", buf.getvalue())

        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Sai AWS Account"):
                mod.check_common(make_args("tc10", apply=False), session=self._make_session(account="111111111111"))

        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Sai tags Consumer"):
                mod.check_common(make_args("tc10", apply=False), session=self._make_session(consumer_tags={}))

        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Sai concurrency"):
                mod.check_common(make_args("tc10", apply=False), session=self._make_session(consumer_concurrency=10))

        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "Sai redrive policy"):
                mod.check_common(make_args("tc10", apply=False), session=self._make_session(max_receive_count=3))

    def test_check_common_supports_report_batch_item_failures_w401_and_rejects_invalid_configs(self):
        # Chấp nhận ReportBatchItemFailures trên Improved.
        buf = io.StringIO()
        with redirect_stdout(buf):
            ctx = mod.check_common(
                make_args("tc10", apply=False, function_response_mode="report-batch-item-failures"),
                session=self._make_session(function_response_types=["ReportBatchItemFailures"]),
            )
        self.assertEqual(ctx["function_response_types"], ["ReportBatchItemFailures"])
        self.assertTrue(ctx["partial_batch_enabled"])
        self.assertIn("PartialBatchResponse: Enabled", buf.getvalue())

        # Chấp nhận [] cho W3 cũ.
        with redirect_stdout(io.StringIO()):
            ctx_none = mod.check_common(
                make_args("tc10", apply=False, function_response_mode="none"),
                session=self._make_session(function_response_types=[]),
            )
        self.assertEqual(ctx_none["function_response_types"], [])
        self.assertFalse(ctx_none["partial_batch_enabled"])

        # Từ chối mode mismatch.
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "ReportBatchItemFailures"):
                mod.check_common(
                    make_args("tc10", apply=False, function_response_mode="report-batch-item-failures"),
                    session=self._make_session(function_response_types=[]),
                )
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, r"FunctionResponseTypes=\[\]"):
                mod.check_common(
                    make_args("tc10", apply=False, function_response_mode="none"),
                    session=self._make_session(function_response_types=["ReportBatchItemFailures"]),
                )

        # Từ chối giá trị lạ.
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "không được hỗ trợ"):
                mod.check_common(
                    make_args("tc10", apply=False, function_response_mode="any"),
                    session=self._make_session(function_response_types=["UnsupportedType"]),
                )

        # Chấp nhận Run ID W401-* kèm ghi chú v0.2.0-reliable.
        buf_w4 = io.StringIO()
        with redirect_stdout(buf_w4):
            ctx_w4 = mod.check_common(
                make_args("tc10", apply=False, run_id="W401-20261223010101"),
                session=self._make_session(function_response_types=["ReportBatchItemFailures"]),
            )
        self.assertEqual(ctx_w4["order_id"], "W401-20261223010101-FAULT")
        self.assertIn("v0.2.0-reliable", buf_w4.getvalue())

        # Từ chối nếu còn sót ORDER_TEST_TIMEOUT_DELAY_MS.
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "ORDER_TEST_TIMEOUT_DELAY_MS"):
                mod.check_common(
                    make_args("tc10", apply=False),
                    session=self._make_session(extra_env={"ORDER_TEST_TIMEOUT_DELAY_MS": "15000"}),
                )


if __name__ == "__main__":
    unittest.main()
