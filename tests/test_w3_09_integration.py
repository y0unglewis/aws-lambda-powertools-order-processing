import argparse
import base64
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from scripts import test_w3_09_integration as mod
from tests.test_improved_aws import (
    ACCOUNT,
    DEFAULT_CODE_SHA,
    GIT_SHA,
    NAMES,
    PREFIX,
    REGION,
    FakeImprovedAWS,
    seed_fake_repo,
)

RUN_ID = "W309-20261221000000"
ZIP_SHA = DEFAULT_CODE_SHA
API_ZIP_SHA = DEFAULT_CODE_SHA


def make_args(case="tc05", phase="preflight", apply=False, manifest=None,
              repo_root=".", artifacts="artifacts/improved",
              zip_sha=ZIP_SHA, api_zip_sha=API_ZIP_SHA,
              tc05_mode="strict", tc05_max_retries=6,
              tc05_base_backoff_seconds=0.5, tc05_max_backoff_seconds=8.0,
              tc05_max_elapsed_seconds=60.0):
    return argparse.Namespace(
        account=ACCOUNT,
        region=REGION,
        prefix=PREFIX,
        run_id=RUN_ID,
        git_sha=GIT_SHA,
        zip_sha256_base64=zip_sha,
        api_zip_sha256_base64=api_zip_sha,
        case=case,
        phase=phase,
        manifest=manifest,
        repo_root=repo_root,
        artifacts=artifacts,
        timeout_seconds=120,
        tc05_mode=tc05_mode,
        tc05_max_retries=tc05_max_retries,
        tc05_base_backoff_seconds=tc05_base_backoff_seconds,
        tc05_max_backoff_seconds=tc05_max_backoff_seconds,
        tc05_max_elapsed_seconds=tc05_max_elapsed_seconds,
        apply=apply,
    )


class FakeIntegrationAWS(FakeImprovedAWS):
    def __init__(self):
        super().__init__()
        self.items = {}
        self.log_events = []
        self.log_events_provider = None
        self.queue_counts = {
            "ApproximateNumberOfMessages": "0",
            "ApproximateNumberOfMessagesNotVisible": "0",
            "ApproximateNumberOfMessagesDelayed": "0",
        }
        self.conflict_error_type = "IdempotencyValidationError"
        self.conflict_payload_override = None
        self.conflict_tail_override = None
        self.conflict_request_id = "req-conflict-1"
        self.conflict_function_error = "Unhandled"

    def session(self):
        base = super().session()
        parent = self

        class FakeDDBWithItems:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def get_item(self, TableName, Key, ConsistentRead=True):
                oid = Key["orderId"]["S"]
                return {"Item": parent.items[oid]} if oid in parent.items else {}

        class FakeSQSWithCounts:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def get_queue_attributes(self, QueueUrl, AttributeNames):
                base_attrs = self._inner.get_queue_attributes(QueueUrl, AttributeNames)
                return {"Attributes": {**base_attrs["Attributes"], **parent.queue_counts}}

        class FakeLogsWithEvents:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def get_paginator(self, name):
                if name == "filter_log_events":
                    events = parent.log_events_provider() if parent.log_events_provider else parent.log_events
                    return _EventsPaginator(events)
                return self._inner.get_paginator(name)

        class FakeLambdaWithInvoke:
            def __init__(self, inner):
                self._inner = inner

            def __getattr__(self, name):
                return getattr(self._inner, name)

            def invoke(self, FunctionName, InvocationType, LogType, Payload):
                event = json.loads(Payload.decode("utf-8"))
                rec = event["Records"][0]
                body = json.loads(rec["body"])
                run_id = "-".join(body["orderId"].split("-")[:2])
                log_line = parent.conflict_tail_override
                if log_line is None:
                    structured = json.dumps({
                        "orderId": body["orderId"],
                        "runId": run_id,
                        "messageId": rec["messageId"],
                        "requestId": parent.conflict_request_id,
                        "outcome": "FAILED",
                        "errorType": parent.conflict_error_type,
                    })
                    invoke_err = json.dumps({
                        "errorType": "FullBatchFailureError",
                        "errorMessage": "All records failed processing. See individual errors below.",
                        "name": "FullBatchFailureError",
                        "recordErrors": [
                            {
                                "errorType": "Error",
                                "errorMessage": "Order processing failed.",
                                "stack": ["Error: Order processing failed."],
                            }
                        ],
                        "stack": [
                            "FullBatchFailureError: All records failed processing. See individual errors below.",
                            "    at BatchProcessor.clean (/var/task/node_modules/@aws-lambda-powertools/batch/lib/cjs/BasePartialBatchProcessor.js:79:19)",
                        ],
                    })
                    log_line = (
                        f"START RequestId: {parent.conflict_request_id} Version: $LATEST\n"
                        f"{structured}\n"
                        f"2026-12-21T03:02:58.000Z\t{parent.conflict_request_id}\tERROR\tInvoke Error \t{invoke_err}\n"
                        f"END RequestId: {parent.conflict_request_id}"
                    )
                payload_obj = parent.conflict_payload_override
                if payload_obj is None:
                    # Cấu trúc phản hồi Lambda Node.js 22.x thực tế trên AWS (không gắn recordErrors vào Invoke payload).
                    payload_obj = {
                        "errorType": "FullBatchFailureError",
                        "errorMessage": "All records failed processing. See individual errors below.",
                        "trace": [
                            "FullBatchFailureError: All records failed processing. See individual errors below.",
                            "    at BatchProcessor.clean (/var/task/node_modules/@aws-lambda-powertools/batch/lib/cjs/BasePartialBatchProcessor.js:79:19)",
                        ],
                    }
                res = {
                    "StatusCode": 200,
                    "ResponseMetadata": {"RequestId": parent.conflict_request_id},
                    "Payload": io.BytesIO(json.dumps(payload_obj).encode("utf-8")),
                    "LogResult": base64.b64encode(log_line.encode("utf-8")).decode("ascii"),
                }
                if parent.conflict_function_error:
                    res["FunctionError"] = parent.conflict_function_error
                return res

        class WrappedSession:
            def client(self, service, config=None):
                client = base.client(service, config=config)
                if service == "dynamodb":
                    return FakeDDBWithItems(client)
                if service == "sqs":
                    return FakeSQSWithCounts(client)
                if service == "logs":
                    return FakeLogsWithEvents(client)
                if service == "lambda":
                    return FakeLambdaWithInvoke(client)
                return client

        return WrappedSession()


class _EventsPaginator:
    def __init__(self, events):
        self._events = events

    def paginate(self, **kwargs):
        return [{"events": list(self._events)}]


def put_order_item(aws, order_id, count=1, quantity=2, unit_price=150000):
    fp = mod.compute_payload_fingerprint(order_id, "PROD-001", quantity, unit_price)
    aws.items[order_id] = {
        "orderId": {"S": order_id},
        "productId": {"S": "PROD-001"},
        "quantity": {"N": str(quantity)},
        "unitPrice": {"N": str(unit_price)},
        "processingCount": {"N": str(count)},
        "totalAmount": {"N": str(quantity * unit_price)},
        "payloadFingerprint": {"S": fp},
        "status": {"S": "PROCESSED"},
    }


class W309IntegrationTests(unittest.TestCase):
    def test_preflight_is_read_only_and_rejects_apply(self):
        aws = FakeIntegrationAWS()
        aws.seed_full_stack()
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "chỉ đọc"):
                mod.build_context(make_args("tc05", "preflight", apply=True), session=aws.session())
            ctx = mod.build_context(make_args("tc05", "preflight", apply=False), session=aws.session())
            mod.run_preflight(make_args("tc05", "preflight", apply=False), ctx)
        self.assertEqual(aws.mutations, [])

    def test_conflict_verification_realistic_full_batch_failure_cw_fallback_and_rejections(self):
        aws = FakeIntegrationAWS()
        aws.seed_full_stack()
        order_id = f"{RUN_ID}-FAULT"
        with redirect_stdout(io.StringIO()):
            ctx = mod.build_context(make_args("tc08", "preflight"), session=aws.session())

        # 1) Phản hồi AWS Lambda Node.js 22.x thực tế: generic payload (không có recordErrors) + Tail có Invoke Error chứa recordErrors đã sanitize -> PASS.
        res_tail = mod.invoke_direct_conflict(ctx, order_id, RUN_ID, sleep_fn=lambda _: None)
        self.assertEqual(res_tail["logSource"], "tail")
        self.assertEqual(res_tail["envelopeMode"], "generic_full_batch_failure")
        self.assertTrue(res_tail["nestedRecordErrorsPresent"])
        self.assertTrue(res_tail["nestedRecordErrorsVerified"])
        self.assertEqual(res_tail["nestedRecordErrorsSource"], "runtime_log")
        self.assertEqual(res_tail["verificationMode"], "nested_record_errors_verified")
        mod.verify_conflict_check(res_tail, order_id, RUN_ID, "TC08")
        mod.verify_conflict_check(res_tail, order_id, RUN_ID, "TC15")

        # 2) Payload có sẵn nested recordErrors đã sanitize + Tail bị cắt -> fallback polling CloudWatch Logs -> PASS.
        aws.conflict_payload_override = {
            "errorType": "FullBatchFailureError",
            "errorMessage": "All records failed processing. See individual errors below.",
            "recordErrors": [{"errorType": "Error", "errorMessage": "Order processing failed."}],
        }
        aws.conflict_tail_override = "START RequestId: truncated..."
        polls = {"n": 0}

        def delayed_cw():
            polls["n"] += 1
            if polls["n"] < 2:
                return []
            return [{
                "timestamp": 1000,
                "message": json.dumps({
                    "orderId": order_id,
                    "runId": RUN_ID,
                    "messageId": f"{RUN_ID}-DIRECT-CONFLICT",
                    "requestId": aws.conflict_request_id,
                    "outcome": "FAILED",
                    "errorType": "OrderPayloadConflictError",
                }),
            }]

        aws.log_events_provider = delayed_cw
        res_cw = mod.invoke_direct_conflict(
            ctx, order_id, RUN_ID, timeout_seconds=30,
            sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 100]).__next__, time_fn=lambda: 1000.0,
        )
        self.assertEqual(res_cw["logSource"], "cloudwatch")
        self.assertEqual(res_cw["nestedRecordErrorsSource"], "payload")
        self.assertTrue(res_cw["nestedRecordErrorsVerified"])
        mod.verify_conflict_check(res_cw, order_id, RUN_ID, "TC08")

        # 3) Generic FullBatchFailureError thực tế (payload không có recordErrors; Tail chỉ có structured log,
        # thiếu Invoke Error) -> tự polling CloudWatch theo requestId và xác minh bằng generic runtime Invoke Error
        # mà KHÔNG đánh dấu nestedRecordErrorsVerified=True.
        aws.conflict_payload_override = {
            "errorType": "FullBatchFailureError",
            "errorMessage": "All records failed processing. See individual errors below.",
            "trace": [
                "FullBatchFailureError: All records failed processing. See individual errors below.",
                "    at BatchProcessor.clean (/var/task/node_modules/@aws-lambda-powertools/batch/lib/cjs/BasePartialBatchProcessor.js:79:19)",
            ],
        }
        aws.conflict_request_id = "b5686a11-b515-4029-96a3-160f543d4b25"
        aws.conflict_tail_override = json.dumps({
            "orderId": order_id,
            "runId": RUN_ID,
            "messageId": f"{RUN_ID}-DIRECT-CONFLICT",
            "requestId": aws.conflict_request_id,
            "outcome": "FAILED",
            "errorType": "IdempotencyValidationError",
        })
        generic_invoke_err = json.dumps({
            "errorType": "FullBatchFailureError",
            "errorMessage": "All records failed processing. See individual errors below.",
            "name": "FullBatchFailureError",
            "recordErrors": [{}],
            "stack": ["FullBatchFailureError: All records failed processing. See individual errors below."],
        })
        aws.log_events_provider = lambda: [{
            "timestamp": 1000,
            "message": f"2026-12-21T03:02:58.000Z\t{aws.conflict_request_id}\tERROR\tInvoke Error \t{generic_invoke_err}",
        }]
        res_generic = mod.invoke_direct_conflict(
            ctx, order_id, RUN_ID, timeout_seconds=30,
            sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 100]).__next__, time_fn=lambda: 1000.0,
        )
        self.assertEqual(res_generic["logSource"], "tail+cloudwatch")
        self.assertFalse(res_generic["nestedRecordErrorsPresent"])
        self.assertFalse(res_generic["nestedRecordErrorsVerified"])
        self.assertEqual(res_generic["nestedRecordErrorsSource"], "none")
        self.assertTrue(res_generic["runtimeErrorObserved"])
        self.assertTrue(res_generic["tracePresent"])
        self.assertTrue(res_generic["runtimeRecordErrorsEmptyObjects"])
        self.assertEqual(res_generic["verificationMode"], "generic_envelope_with_correlated_invocation_logs")
        mod.verify_conflict_check(res_generic, order_id, RUN_ID, "TC08")
        mod.verify_conflict_check(res_generic, order_id, RUN_ID, "TC15")

        # 4) Giữ nguyên kết quả TC08 attempt01 FAILED: manifest cũ thiếu bằng chứng runtime/trace/envelope phải bị từ chối.
        attempt01_real_response = {
            "statusCode": 200,
            "functionError": "Unhandled",
            "errorType": "FullBatchFailureError",
            "errorMessage": "All records failed processing. See individual errors below.",
            "recordErrorMessages": [],
            "sanitizedBatchFailure": False,
            "orderId": "W309-20261221030258-FAULT",
            "runId": "W309-20261221030258",
            "messageId": "W309-20261221030258-DIRECT-CONFLICT",
            "requestId": "b5686a11-b515-4029-96a3-160f543d4b25",
            "logSource": "tail",
            "errorTypes": ["IdempotencyValidationError"],
            "leakedSensitiveFields": [],
        }
        with self.assertRaisesRegex(RuntimeError, "FullBatchFailureError"):
            mod.verify_conflict_check(
                attempt01_real_response, "W309-20261221030258-FAULT", "W309-20261221030258", "TC08"
            )

        # 5) Negative case — thiếu bằng chứng (generic FullBatchFailureError không có recordErrors, không có trace/Invoke Error) -> INCONCLUSIVE/FAIL.
        aws.conflict_payload_override = {
            "errorType": "FullBatchFailureError",
            "errorMessage": "All records failed processing. See individual errors below.",
        }
        aws.log_events_provider = lambda: []
        res_insufficient = mod.invoke_direct_conflict(
            ctx, order_id, RUN_ID, timeout_seconds=30,
            sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 100]).__next__, time_fn=lambda: 1000.0,
        )
        self.assertEqual(res_insufficient["verificationMode"], "inconclusive_insufficient_evidence")
        with self.assertRaisesRegex(RuntimeError, "INCONCLUSIVE/FAIL"):
            mod.verify_conflict_check(res_insufficient, order_id, RUN_ID, "TC08")

        # 6) Negative case — lỗi con không sanitize (trong Payload recordErrors VÀ trong runtime Invoke Error).
        aws.log_events_provider = None
        aws.conflict_tail_override = None
        aws.conflict_payload_override = {
            "errorType": "FullBatchFailureError",
            "errorMessage": "All records failed processing. See individual errors below.",
            "recordErrors": [{"errorType": "Error", "errorMessage": "Arbitrary unrelated error"}],
        }
        res_bad_nested = mod.invoke_direct_conflict(ctx, order_id, RUN_ID, sleep_fn=lambda _: None)
        with self.assertRaisesRegex(RuntimeError, "FullBatchFailureError"):
            mod.verify_conflict_check(res_bad_nested, order_id, RUN_ID, "TC08")

        aws.conflict_payload_override = None
        unsanitized_invoke_err = json.dumps({
            "errorType": "FullBatchFailureError",
            "errorMessage": "All records failed processing. See individual errors below.",
            "recordErrors": [{"errorType": "IdempotencyValidationError", "errorMessage": "Payload does not match saved record"}],
            "stack": ["FullBatchFailureError: All records failed processing. See individual errors below."],
        })
        aws.conflict_tail_override = (
            json.dumps({
                "orderId": order_id, "runId": RUN_ID, "messageId": f"{RUN_ID}-DIRECT-CONFLICT",
                "requestId": aws.conflict_request_id, "outcome": "FAILED", "errorType": "IdempotencyValidationError",
            }) + "\n"
            f"2026-12-21T03:02:58.000Z\t{aws.conflict_request_id}\tERROR\tInvoke Error \t{unsanitized_invoke_err}"
        )
        res_unsanitized_rt = mod.invoke_direct_conflict(ctx, order_id, RUN_ID, sleep_fn=lambda _: None)
        with self.assertRaisesRegex(RuntimeError, "chưa sanitize"):
            mod.verify_conflict_check(res_unsanitized_rt, order_id, RUN_ID, "TC08")

        # 7) Negative case — sai requestId giữa structured log và invocation (và Invoke Error thuộc requestId khác).
        aws.conflict_tail_override = (
            json.dumps({
                "orderId": order_id, "runId": RUN_ID, "messageId": f"{RUN_ID}-DIRECT-CONFLICT",
                "requestId": "wrong-req-id", "outcome": "FAILED", "errorType": "IdempotencyValidationError",
            }) + "\n"
            f"2026-12-21T03:02:58.000Z\twrong-req-id\tERROR\tInvoke Error \t{generic_invoke_err}"
        )
        res_wrong_req = mod.invoke_direct_conflict(
            ctx, order_id, RUN_ID, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 100]).__next__
        )
        with self.assertRaisesRegex(RuntimeError, "tương quan"):
            mod.verify_conflict_check(res_wrong_req, order_id, RUN_ID, "TC08")

        # 8) Negative case — sai runId.
        aws.conflict_tail_override = json.dumps({
            "orderId": order_id, "runId": "W309-19990101000000", "messageId": f"{RUN_ID}-DIRECT-CONFLICT",
            "requestId": aws.conflict_request_id, "outcome": "FAILED", "errorType": "IdempotencyValidationError",
        })
        res_wrong_run = mod.invoke_direct_conflict(
            ctx, order_id, RUN_ID, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 100]).__next__
        )
        with self.assertRaisesRegex(RuntimeError, "tương quan"):
            mod.verify_conflict_check(res_wrong_run, order_id, RUN_ID, "TC08")

        # 9) Negative case — thiếu FunctionError.
        aws.conflict_tail_override = None
        aws.conflict_function_error = None
        res_no_fn_err = mod.invoke_direct_conflict(ctx, order_id, RUN_ID, sleep_fn=lambda _: None)
        with self.assertRaisesRegex(RuntimeError, "FunctionError"):
            mod.verify_conflict_check(res_no_fn_err, order_id, RUN_ID, "TC08")
        aws.conflict_function_error = "Unhandled"

        # 10) Negative case — lỗi nghiệp vụ không phải conflict (ví dụ TimeoutError).
        aws.conflict_error_type = "TimeoutError"
        res_wrong_err = mod.invoke_direct_conflict(
            ctx, order_id, RUN_ID, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 100]).__next__
        )
        with self.assertRaisesRegex(RuntimeError, "tương quan|IdempotencyValidationError"):
            mod.verify_conflict_check(res_wrong_err, order_id, RUN_ID, "TC08")

        # 11) Negative case — rò rỉ existingRecord trong Tail -> FAIL.
        aws.conflict_error_type = "IdempotencyValidationError"
        aws.conflict_tail_override = json.dumps({
            "orderId": order_id, "runId": RUN_ID, "messageId": f"{RUN_ID}-DIRECT-CONFLICT",
            "requestId": aws.conflict_request_id, "outcome": "FAILED",
            "errorType": "IdempotencyValidationError", "existingRecord": {"secret": 1},
        })
        res_leak = mod.invoke_direct_conflict(
            ctx, order_id, RUN_ID, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 100]).__next__
        )
        with self.assertRaisesRegex(RuntimeError, "rò rỉ"):
            mod.verify_conflict_check(res_leak, order_id, RUN_ID, "TC08")

    def test_tc05_concurrent_duplicates_no_hidden_429_and_manifest_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "tc05.json")
            aws = FakeIntegrationAWS()
            aws.seed_full_stack()
            sent = []

            def fake_http(method, base_url, path, payload=None, signed=True):
                sent.append((method, path, signed))
                return {"status": 202, "body": {"orderId": payload["orderId"], "status": "ACCEPTED"}, "signed": signed}

            with redirect_stdout(io.StringIO()):
                r_args = make_args("tc05", "run", apply=True, manifest=manifest)
                r_ctx = mod.build_context(r_args, session=aws.session(), http_requester=fake_http)
                mod.run_workload(r_args, r_ctx, sleep_fn=lambda _: None, monotonic_fn=lambda: 0, time_fn=lambda: 1000.0)
            self.assertEqual(len(sent), 10)
            self.assertTrue(all(item[2] is True for item in sent))

            order_id = f"{RUN_ID}-DUP10"
            put_order_item(aws, order_id, count=1)
            aws.log_events = [
                {"message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": "MSG-1", "outcome": "EXECUTED", "created": True, "processingCount": 1})},
                {"message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": "MSG-2", "outcome": "FAILED", "errorType": "IdempotencyAlreadyInProgressError"})},
            ] + [
                {"message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": f"MSG-{idx}", "outcome": "SUCCESS", "created": (idx == 1), "processingCount": 1})}
                for idx in range(1, 11)
            ]

            sent.clear()
            v_args = make_args("tc05", "verify", apply=False, manifest=manifest)
            v_buf = io.StringIO()
            with redirect_stdout(v_buf):
                v_ctx = mod.build_context(v_args, session=aws.session(), http_requester=fake_http)
                mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 3, 4, 200]).__next__)
            self.assertEqual(sent, [])
            self.assertIn("W3-09 TC05 VERIFY PASS", v_buf.getvalue())

            # Manifest lệch apiZipSha256Base64 -> FAIL.
            raw_m = json.loads(Path(manifest).read_text(encoding="utf-8"))
            bad_m = {**raw_m, "apiZipSha256Base64": "A" * 43 + "="}
            Path(manifest).write_text(json.dumps(bad_m), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "Manifest kiểm thử W3-09 không khớp"):
                    mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 200]).__next__)

            # 1 request trả 429 trong manifest -> FAIL (không che giấu 429).
            raw_m["results"]["responses"][0] = {"status": 429, "body": {"message": "Too Many Requests"}, "signed": True}
            Path(manifest).write_text(json.dumps(raw_m), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "HTTP response không hợp lệ"):
                    mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 200]).__next__)

    def test_tc08_post_write_crash_request_id_correlation_mandatory_conflict_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "tc08.json")
            aws = FakeIntegrationAWS()
            aws.seed_full_stack()
            order_id = f"{RUN_ID}-FAULT"
            msg_id = "MSG-TC08-1"

            def fake_http(method, base_url, path, payload=None, signed=True):
                put_order_item(aws, order_id, count=1)
                aws.log_events = [
                    {"timestamp": 100, "message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": msg_id, "requestId": "req-1", "attempt": 1, "outcome": "EXECUTED", "created": True, "processingCount": 1})},
                    {"timestamp": 110, "message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": msg_id, "requestId": "req-1", "attempt": 1, "outcome": "FAILED", "errorType": "SimulatedPostWriteCrashError"})},
                    {"timestamp": 200, "message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": msg_id, "requestId": "req-2", "attempt": 2, "outcome": "EXECUTED", "created": False, "processingCount": 1})},
                    {"timestamp": 210, "message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": msg_id, "requestId": "req-2", "attempt": 2, "outcome": "SUCCESS", "created": False, "processingCount": 1})},
                ]
                return {"status": 202, "body": {"orderId": order_id, "status": "ACCEPTED"}, "signed": signed}

            with redirect_stdout(io.StringIO()):
                r_args = make_args("tc08", "run", apply=True, manifest=manifest)
                r_ctx = mod.build_context(r_args, session=aws.session(), http_requester=fake_http)
                mod.run_workload(r_args, r_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 3, 4]).__next__, time_fn=lambda: 1000.0)

            v_args = make_args("tc08", "verify", apply=False, manifest=manifest)
            with redirect_stdout(io.StringIO()):
                v_ctx = mod.build_context(v_args, session=aws.session(), http_requester=fake_http)

            # 1) Thiếu conflictCheck trong manifest -> BẮT BUỘC FAIL.
            saved = json.loads(Path(manifest).read_text(encoding="utf-8"))
            no_conflict = json.loads(json.dumps(saved))
            no_conflict["results"].pop("conflictCheck", None)
            Path(manifest).write_text(json.dumps(no_conflict), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "thiếu conflictCheck bắt buộc"):
                    mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 200]).__next__)
            Path(manifest).write_text(json.dumps(saved), encoding="utf-8")

            # 2) Sai requestId giữa EXECUTED(1) và FAILED(1) -> FAIL.
            aws.log_events[1] = {"timestamp": 110, "message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": msg_id, "requestId": "req-other", "attempt": 1, "outcome": "FAILED", "errorType": "SimulatedPostWriteCrashError"})}
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "messageId/orderId/runId/requestId"):
                    mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 3, 200]).__next__)

            # 3) Đủ chuỗi tương quan messageId + requestId + conflictCheck -> PASS.
            aws.log_events[1] = {"timestamp": 110, "message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": msg_id, "requestId": "req-1", "attempt": 1, "outcome": "FAILED", "errorType": "SimulatedPostWriteCrashError"})}
            v_buf = io.StringIO()
            with redirect_stdout(v_buf):
                mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 3, 4, 200]).__next__)
            self.assertIn("KHÔNG phải hard runtime crash", v_buf.getvalue())
            self.assertIn("W3-09 TC08 VERIFY PASS", v_buf.getvalue())

            # 4) Cleanup tắt fault, xóa target và disable mapping.
            with redirect_stdout(io.StringIO()):
                c_args = make_args("tc08", "cleanup", apply=True, manifest=manifest)
                c_ctx = mod.build_context(c_args, session=aws.session(), http_requester=fake_http)
                mod.run_cleanup(c_args, c_ctx, sleep_fn=lambda _: None)
            final_env = aws.functions[NAMES["consumer_fn"]]["Configuration"]["Environment"]["Variables"]
            self.assertEqual(final_env["ORDER_TEST_FAULT_MODE"], "off")
            self.assertNotIn("ORDER_TEST_FAULT_ORDER_ID", final_env)
            self.assertEqual(aws.mappings["uuid-1"]["State"], "Disabled")

    def test_tc15_full_integration_delayed_logs_emf_and_security_verify(self):
        with tempfile.TemporaryDirectory() as tmp:
            root, art, api_sha, con_sha = seed_fake_repo(tmp)
            manifest = str(Path(tmp) / "tc15.json")
            aws = FakeIntegrationAWS()
            aws.seed_full_stack(api_sha=api_sha, con_sha=con_sha)
            valid_id = f"{RUN_ID}-E2E"

            def fake_http(method, base_url, path, payload=None, signed=True):
                if not signed:
                    return {"status": 403, "body": {"message": "Forbidden"}, "signed": False}
                if method == "GET" and path == "/health":
                    return {"status": 200, "body": {"status": "OK"}, "signed": True}
                if method == "POST" and path == "/orders":
                    if payload["quantity"] == 0:
                        return {"status": 400, "body": {"message": "Invalid"}, "signed": True}
                    put_order_item(aws, payload["orderId"], count=1)
                    return {"status": 202, "body": {"orderId": payload["orderId"], "status": "ACCEPTED"}, "signed": True}
                if method == "GET" and path == f"/orders/{valid_id}":
                    return {"status": 200, "body": {"orderId": valid_id, "status": "PROCESSED"}, "signed": True}
                return {"status": 404, "body": {"message": "Not found"}, "signed": True}

            with redirect_stdout(io.StringIO()):
                r_args = make_args(
                    "tc15", "run", apply=True, manifest=manifest,
                    repo_root=str(root), artifacts=str(art), zip_sha=con_sha, api_zip_sha=api_sha,
                )
                r_ctx = mod.build_context(r_args, session=aws.session(), http_requester=fake_http)
                mod.run_workload(r_args, r_ctx, sleep_fn=lambda _: None, monotonic_fn=lambda: 0, time_fn=lambda: 1000.0)

            # Mô phỏng độ trễ CloudWatch + lọc EMF theo đúng logStreamName và cửa sổ thời gian invocation.
            poll_count = {"n": 0}
            stream_name = "2026/12/21/[$LATEST]tc15stream"

            def delayed_tc15_logs():
                poll_count["n"] += 1
                if poll_count["n"] < 2:
                    # Lần poll 1 chỉ có EMF từ log stream khác và ngoài cửa sổ thời gian -> phải bỏ qua!
                    return [
                        {"timestamp": 1000000, "logStreamName": stream_name,
                         "message": json.dumps({"orderId": valid_id, "runId": RUN_ID, "messageId": "MSG-INIT", "requestId": "req-init", "outcome": "SUCCESS", "created": True, "processingCount": 1})},
                        {"timestamp": 1002000, "logStreamName": stream_name,
                         "message": json.dumps({"orderId": valid_id, "runId": RUN_ID, "messageId": "MSG-DUP", "requestId": "req-dup", "outcome": "SUCCESS", "created": False, "processingCount": 1})},
                        {"timestamp": 1001000, "logStreamName": "2026/12/21/[$LATEST]unrelated-stream",
                         "message": json.dumps({
                             "service": "order-processing", "OrdersReceived": 2, "OrdersProcessed": 1, "DuplicateOrders": 1,
                             "_aws": {"CloudWatchMetrics": [{"Namespace": "OrderProcessing", "Dimensions": [["service"]], "Metrics": [
                                 {"Name": "OrdersReceived", "Unit": "Count"},
                                 {"Name": "OrdersProcessed", "Unit": "Count"},
                                 {"Name": "DuplicateOrders", "Unit": "Count"},
                             ]}]},
                         })},
                    ]
                return [
                    {"timestamp": 1000000, "logStreamName": stream_name,
                     "message": json.dumps({"orderId": valid_id, "runId": RUN_ID, "messageId": "MSG-INIT", "requestId": "req-init", "outcome": "SUCCESS", "created": True, "processingCount": 1})},
                    {"timestamp": 1002000, "logStreamName": stream_name,
                     "message": json.dumps({"orderId": valid_id, "runId": RUN_ID, "messageId": "MSG-DUP", "requestId": "req-dup", "outcome": "SUCCESS", "created": False, "processingCount": 1})},
                    {"timestamp": 1002500, "logStreamName": stream_name,
                     "message": json.dumps({
                         "service": "order-processing",
                         "OrdersReceived": 2,
                         "OrdersProcessed": 1,
                         "DuplicateOrders": 1,
                         "_aws": {
                             "CloudWatchMetrics": [{
                                 "Namespace": "OrderProcessing",
                                 "Dimensions": [["service"]],
                                 "Metrics": [
                                     {"Name": "OrdersReceived", "Unit": "Count"},
                                     {"Name": "OrdersProcessed", "Unit": "Count"},
                                     {"Name": "DuplicateOrders", "Unit": "Count"},
                                 ],
                             }]
                         },
                     })},
                ]

            aws.log_events_provider = delayed_tc15_logs
            v_buf = io.StringIO()
            with redirect_stdout(v_buf):
                v_args = make_args(
                    "tc15", "verify", apply=False, manifest=manifest,
                    repo_root=str(root), artifacts=str(art), zip_sha=con_sha, api_zip_sha=api_sha,
                )
                v_ctx = mod.build_context(v_args, session=aws.session(), http_requester=fake_http)
                mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 3, 4, 5, 200]).__next__)
            self.assertEqual(poll_count["n"], 2)
            self.assertIn(stream_name, v_buf.getvalue())
            self.assertIn("W3-09 SECURITY AUDIT PASS", v_buf.getvalue())
            self.assertIn('"liveThrottling429Test": "NOT_RUN"', v_buf.getvalue())
            self.assertIn("W3-09 TC15 VERIFY PASS", v_buf.getvalue())

            # EMF chứa dimension high-cardinality bị cấm (orderId) -> phải FAIL ngay.
            with self.assertRaisesRegex(RuntimeError, "dimension high-cardinality bị cấm"):
                mod._emf_has_tc15_metrics(
                    [{
                        "_logStreamName": stream_name, "_eventTimestamp": 1002500,
                        "service": "order-processing", "OrdersReceived": 1,
                        "_aws": {"CloudWatchMetrics": [{"Namespace": "OrderProcessing", "Dimensions": [["service", "orderId"]], "Metrics": [{"Name": "OrdersReceived"}]}]},
                    }],
                    [{"_logStreamName": stream_name, "_eventTimestamp": 1002000}],
                )

            # 403 do expired token không được chấp nhận là AWS_IAM denial PASS.
            bad_manifest = json.loads(Path(manifest).read_text(encoding="utf-8"))
            bad_manifest["results"]["unauthHealth"] = {"status": 403, "body": {"message": "The security token included in the request is expired"}}
            Path(manifest).write_text(json.dumps(bad_manifest), encoding="utf-8")
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "không phải do thiếu xác thực AWS_IAM"):
                    mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 200]).__next__)

    def test_integration_run_cleanup_blocks_non_empty_queue_and_verifies_state(self):
        aws = FakeIntegrationAWS()
        aws.seed_full_stack()
        aws.functions[NAMES["consumer_fn"]]["Configuration"]["Environment"]["Variables"].update({
            "ORDER_TEST_FAULT_MODE": "post_write_crash",
            "ORDER_TEST_FAULT_ORDER_ID": f"{RUN_ID}-FAULT",
        })
        aws.mappings["uuid-1"]["State"] = "Enabled"

        # 1) Queue chưa rỗng -> KHÔNG báo PASS, ném lỗi CLEANUP BLOCKED, không purge/xóa queue.
        aws.queue_counts["ApproximateNumberOfMessages"] = "1"
        c_args = make_args("tc08", "cleanup", apply=True)
        buf_blocked = io.StringIO()
        with redirect_stdout(buf_blocked):
            ctx = mod.build_context(c_args, session=aws.session())
            with self.assertRaisesRegex(RuntimeError, "CLEANUP BLOCKED"):
                mod.run_cleanup(c_args, ctx, sleep_fn=lambda _: None)
        self.assertNotIn("CLEANUP PASS", buf_blocked.getvalue())
        self.assertFalse(any(op in ("delete_queue", "purge_queue") for op, _ in aws.mutations))

        # 2) Queue rỗng ổn định -> xác minh fault off, target đã xóa, mapping Disabled và báo CLEANUP PASS.
        aws.queue_counts["ApproximateNumberOfMessages"] = "0"
        buf_ok = io.StringIO()
        with redirect_stdout(buf_ok):
            ctx2 = mod.build_context(c_args, session=aws.session())
            mod.run_cleanup(c_args, ctx2, sleep_fn=lambda _: None)
        self.assertIn("W3-09 TC08 CLEANUP PASS", buf_ok.getvalue())
        env = aws.functions[NAMES["consumer_fn"]]["Configuration"]["Environment"]["Variables"]
        self.assertEqual(env["ORDER_TEST_FAULT_MODE"], "off")
        self.assertNotIn("ORDER_TEST_FAULT_ORDER_ID", env)
        self.assertEqual(aws.mappings["uuid-1"]["State"], "Disabled")

    def test_tc05_client_retry_success_preserves_initial_503_and_reports_rates(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "tc05-retry.json")
            aws = FakeIntegrationAWS()
            aws.seed_full_stack()
            order_id = f"{RUN_ID}-DUP10"
            sleeps = []
            threading_mod = __import__("threading")
            lock = threading_mod.Lock()
            thread_rank = {}
            thread_attempts = {}

            def fake_http(method, base_url, path, payload=None, signed=True):
                tid = threading_mod.get_ident()
                with lock:
                    if tid not in thread_rank:
                        thread_rank[tid] = len(thread_rank) + 1
                    thread_attempts[tid] = thread_attempts.get(tid, 0) + 1
                    rank = thread_rank[tid]
                    att = thread_attempts[tid]
                # Mô phỏng đúng attempt01 AWS thật: 2 logical request đầu 202 ngay lần 1,
                # 8 logical request còn lại trả 503 lần 1 (Lambda concurrency=2) rồi 202 khi retry.
                if rank > 2 and att == 1:
                    return {"status": 503, "body": {"message": "Service Unavailable"}, "signed": signed}
                return {"status": 202, "body": {"orderId": payload["orderId"], "status": "ACCEPTED"}, "signed": signed}

            r_args = make_args("tc05", "run", apply=True, manifest=manifest, tc05_mode="client-retry", tc05_max_retries=4)
            with redirect_stdout(io.StringIO()):
                r_ctx = mod.build_context(r_args, session=aws.session(), http_requester=fake_http)
                saved = mod.run_workload(
                    r_args, r_ctx,
                    sleep_fn=lambda d: sleeps.append(d),
                    monotonic_fn=lambda: 0.0,
                    time_fn=lambda: 1000.0,
                    random_fn=lambda lo, hi: hi,
                )

            stats = saved["results"]["tc05Stats"]
            self.assertEqual(saved["tc05Mode"], "client-retry")
            self.assertEqual(stats["initialAccepted"], 2)
            self.assertAlmostEqual(stats["initialAcceptanceRate"], 0.2)
            self.assertEqual(stats["finalAccepted"], 10)
            self.assertAlmostEqual(stats["finalAcceptanceRate"], 1.0)
            self.assertEqual(stats["totalRetries"], 8)
            self.assertEqual(stats["initialStatuses"].count(503), 8)
            self.assertEqual(stats["finalStatuses"].count(202), 10)
            self.assertEqual(len(sleeps), 8)

            put_order_item(aws, order_id, count=1)
            aws.log_events = [
                {"message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": "MSG-1", "outcome": "EXECUTED", "created": True, "processingCount": 1})},
            ] + [
                {"message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": f"MSG-{idx}", "outcome": "SUCCESS", "created": (idx == 1), "processingCount": 1})}
                for idx in range(1, 11)
            ]

            v_args = make_args("tc05", "verify", apply=False, manifest=manifest, tc05_mode="client-retry", tc05_max_retries=4)
            v_buf = io.StringIO()
            with redirect_stdout(v_buf):
                v_ctx = mod.build_context(v_args, session=aws.session(), http_requester=fake_http)
                mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 3, 4, 200]).__next__)
            out = v_buf.getvalue()
            self.assertIn("CLIENT-RETRY) VERIFY PASS", out)
            self.assertIn('"initialAcceptanceRate": 0.2', out)
            self.assertIn('"finalAcceptanceRate": 1.0', out)
            self.assertIn('"totalRetries": 8', out)

            # Duplicate side effect: 2 lần EXECUTED(created=True) -> phải FAIL dù HTTP 10/10 202.
            aws.log_events.append(
                {"message": json.dumps({"orderId": order_id, "runId": RUN_ID, "messageId": "MSG-2", "outcome": "EXECUTED", "created": True, "processingCount": 1})}
            )
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "nhiều hơn 1 lần EXECUTED"):
                    mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 3, 4, 200]).__next__)

            # Duplicate side effect trên DynamoDB (processingCount=2) -> phải FAIL.
            put_order_item(aws, order_id, count=2)
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "processingCount != 1"):
                    mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 2, 3, 4, 200]).__next__)

    def test_tc05_client_retry_exhausted_and_non_retryable_errors_stop_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            aws = FakeIntegrationAWS()
            aws.seed_full_stack()

            # 1) Hết giới hạn retry (tất cả đều trả 503 liên tục với max_retries=2 -> mỗi request đúng 3 attempts rồi dừng).
            m_exhaust = str(Path(tmp) / "tc05-exhaust.json")
            r_args = make_args("tc05", "run", apply=True, manifest=m_exhaust, tc05_mode="client-retry", tc05_max_retries=2)
            with redirect_stdout(io.StringIO()):
                r_ctx = mod.build_context(
                    r_args, session=aws.session(),
                    http_requester=lambda *a, **kw: {"status": 503, "body": {"message": "Service Unavailable"}, "signed": True},
                )
                saved = mod.run_workload(
                    r_args, r_ctx, sleep_fn=lambda _: None, monotonic_fn=lambda: 0.0,
                    time_fn=lambda: 1000.0, random_fn=lambda lo, hi: hi,
                )
            self.assertTrue(all(r["attemptCount"] == 3 and r["stopReason"] == "max_retries_exhausted"
                                for r in saved["results"]["responses"]))
            self.assertEqual(saved["results"]["tc05Stats"]["finalAccepted"], 0)
            v_args = make_args("tc05", "verify", apply=False, manifest=m_exhaust, tc05_mode="client-retry", tc05_max_retries=2)
            with redirect_stdout(io.StringIO()):
                v_ctx = mod.build_context(v_args, session=aws.session())
                with self.assertRaisesRegex(RuntimeError, "chưa đạt 10/10 HTTP 202 cuối cùng"):
                    mod.run_verify(v_args, v_ctx, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 200]).__next__)

            # 2) Lỗi không được retry (403 Forbidden) -> dừng ngay ở attempt 1 (0 retry), verify FAIL.
            m_nonretry = str(Path(tmp) / "tc05-nonretry.json")
            r_args2 = make_args("tc05", "run", apply=True, manifest=m_nonretry, tc05_mode="client-retry", tc05_max_retries=4)
            with redirect_stdout(io.StringIO()):
                r_ctx2 = mod.build_context(
                    r_args2, session=aws.session(),
                    http_requester=lambda *a, **kw: {"status": 403, "body": {"message": "Forbidden"}, "signed": True},
                )
                saved2 = mod.run_workload(
                    r_args2, r_ctx2, sleep_fn=lambda _: None, monotonic_fn=lambda: 0.0,
                    time_fn=lambda: 1000.0, random_fn=lambda lo, hi: hi,
                )
            self.assertTrue(all(r["attemptCount"] == 1 and r["retryCount"] == 0 and r["stopReason"] == "non_retryable_status"
                                for r in saved2["results"]["responses"]))
            v_args2 = make_args("tc05", "verify", apply=False, manifest=m_nonretry, tc05_mode="client-retry", tc05_max_retries=4)
            with redirect_stdout(io.StringIO()):
                v_ctx2 = mod.build_context(v_args2, session=aws.session())
                with self.assertRaisesRegex(RuntimeError, "chưa đạt 10/10 HTTP 202 cuối cùng"):
                    mod.run_verify(v_args2, v_ctx2, sleep_fn=lambda _: None, monotonic_fn=iter([0, 1, 200]).__next__)


if __name__ == "__main__":
    unittest.main()
