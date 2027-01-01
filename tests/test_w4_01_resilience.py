"""Regression tests mock cho scripts/test_w4_01_resilience.py (không gọi AWS thật)."""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts import improved_aws as infra
from scripts import test_w3_09_integration as w309
from scripts import test_w4_01_resilience as res

ACCOUNT = "123456789012"
REGION = "us-east-1"
GIT_SHA = "3" * 40
RUN_ID = "W401-20261223020000"
ORDER_ID = f"{RUN_ID}-FAULT"
API_SHA = base64.b64encode(hashlib.sha256(b"api").digest()).decode("ascii")
CON_SHA = base64.b64encode(hashlib.sha256(b"con").digest()).decode("ascii")


def _args(case, phase, manifest_path=None, **overrides):
    defaults = {
        "case": case,
        "phase": phase,
        "account": ACCOUNT,
        "region": REGION,
        "prefix": infra.DEFAULT_PREFIX,
        "run_id": RUN_ID,
        "git_sha": GIT_SHA,
        "api_zip_sha256_base64": API_SHA,
        "zip_sha256_base64": CON_SHA,
        "burst_requests": 24,
        "concurrency": 12,
        "timeout_delay_ms": 15000,
        "timeout_seconds": 60,
        "manifest": str(manifest_path) if manifest_path else None,
        "apply": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


def _completed_idem_item(order_id):
    return {
        "id": {"S": res.compute_powertools_idempotency_key(order_id)},
        "status": {"S": "COMPLETED"},
        "expiration": {"N": "1798074000"},
        "data": {"M": {"orderId": {"S": order_id}, "processingCount": {"N": "1"}}},
    }


def _fake_ctx(manifest_path, events=None, order_item=None, idem_item=None, http_fn=None, cw_metrics=None):
    names = infra.resource_names(infra.DEFAULT_PREFIX)
    state = {"env": {"ORDERS_TABLE_NAME": names["orders_table"], "ORDER_TEST_FAULT_MODE": "off"}, "mapping": "Disabled"}
    events = events or []
    orders = {ORDER_ID: order_item} if order_item else {}
    idem_key = res.compute_powertools_idempotency_key(ORDER_ID)
    idems = {idem_key: idem_item} if idem_item else {}

    class _DDB:
        def get_item(self, TableName, Key, ConsistentRead=False):
            if TableName == names["orders_table"]:
                oid = Key["orderId"]["S"]
                return {"Item": orders[oid]} if oid in orders else {}
            k = Key["id"]["S"]
            return {"Item": idems[k]} if k in idems else {}

    class _SQS:
        def get_queue_attributes(self, QueueUrl, AttributeNames):
            return {"Attributes": {
                "ApproximateNumberOfMessages": "0",
                "ApproximateNumberOfMessagesNotVisible": "0",
                "ApproximateNumberOfMessagesDelayed": "0",
            }}

    class _Lam:
        def get_function_configuration(self, FunctionName):
            return {"Environment": {"Variables": dict(state["env"])}}

        def update_function_configuration(self, FunctionName, Environment):
            state["env"] = dict(Environment["Variables"])
            return {"Environment": Environment}

        def get_waiter(self, name):
            class _W:
                def wait(self, **kwargs):
                    pass
            return _W()

        def get_event_source_mapping(self, UUID):
            return {"UUID": UUID, "State": state["mapping"]}

        def update_event_source_mapping(self, UUID, Enabled):
            state["mapping"] = "Enabled" if Enabled else "Disabled"
            return {"UUID": UUID, "State": state["mapping"]}

    class _Logs:
        def filter_log_events(self, **kwargs):
            return {"events": events}

    class _API:
        def get_stage(self, ApiId, StageName):
            return {"DefaultRouteSettings": {"ThrottlingBurstLimit": 10, "ThrottlingRateLimit": 5.0}}

    class _CW:
        def get_metric_statistics(self, Namespace, MetricName, **kwargs):
            val = (cw_metrics or {}).get((Namespace, MetricName))
            return {"Datapoints": [{"Sum": val}]} if val is not None else {"Datapoints": []}

    return {
        "ddb": _DDB(),
        "sqs": _SQS(),
        "lam": _Lam(),
        "logs": _Logs(),
        "api": _API(),
        "cw": _CW(),
        "names": names,
        "http": http_fn,
        "manifest_path": str(manifest_path),
        "inv": {
            "queue_url": f"https://sqs.{REGION}.amazonaws.com/{ACCOUNT}/{names['queue']}",
            "dlq_url": f"https://sqs.{REGION}.amazonaws.com/{ACCOUNT}/{names['dlq']}",
            "http_api": {"ApiId": "api-1", "ApiEndpoint": "https://example.execute-api.us-east-1.amazonaws.com"},
            "consumer_fn": {"Configuration": {"Timeout": 10, "Environment": {"Variables": state["env"]}}},
            "mapping": {"UUID": "esm-1", "State": "Disabled"},
            "concurrency": {"totalReserved": 7},
        },
        "_state": state,
        "_orders": orders,
        "_idems": idems,
        "_idem_key": idem_key,
    }


def _advancing_clock(step=10.0):
    box = [1797991200.0]

    def _tick():
        box[0] += step
        return box[0]

    return _tick


class ResilienceW401Tests(unittest.TestCase):
    def test_compute_powertools_idempotency_key_matches_w210_evidence(self):
        # Đã xác minh trực tiếp từ evidence/week-02/W2-10/W2-10-idempotency-records_logs.txt.
        self.assertEqual(
            res.compute_powertools_idempotency_key("W210-20261216012611-DUP"),
            "order-processing#kF1WlxvjGgwqMnrwjENqmw==",
        )

    def test_validate_args_bounds_burst_and_read_only_phases(self):
        with self.assertRaisesRegex(RuntimeError, "burst-requests"):
            res.validate_args(_args("throttle429", "run", burst_requests=100, apply=True))
        with self.assertRaisesRegex(RuntimeError, "chỉ đọc"):
            res.validate_args(_args("timeout10s", "verify", apply=True))
        with self.assertRaisesRegex(RuntimeError, "timeout-delay-ms"):
            res.validate_args(_args("timeout10s", "run", timeout_delay_ms=9000, apply=True))

    def test_throttle429_distinguishes_429_503_5xx_and_corroborates_cw(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / "t429.json"
            seq = [0]

            def http_pass(method, endpoint, path, payload, signed=True):
                seq[0] += 1
                if seq[0] <= 10:
                    return {"status": 200, "body": {"status": "OK"}, "requestIdHeader": f"req-{seq[0]}"}
                return {"status": 429, "body": {"message": "Too Many Requests"}, "requestIdHeader": f"req-{seq[0]}"}

            ctx = _fake_ctx(
                mpath,
                events=[{"message": "REPORT RequestId: l-1\tDuration: 10 ms"}],
                http_fn=http_pass,
                cw_metrics={("AWS/ApiGateway", "Count"): 24, ("AWS/ApiGateway", "4xx"): 14},
            )
            res.run_case(_args("throttle429", "run", mpath, apply=True), ctx, sleep_fn=lambda _: None)
            report = res.run_verify(_args("throttle429", "verify", mpath), ctx)
            self.assertEqual(report["http429ApiGateway"], 14)
            self.assertEqual(report["http429WithGatewayMessage"], 14)
            self.assertEqual(report["http503ServiceUnavailable"], 0)
            self.assertEqual(report["http503Attribution"]["status"], "NONE")
            self.assertEqual(report["http200Ok"], 10)
            self.assertEqual(report["requestIdsCaptured"], 24)
            self.assertEqual(report["cloudWatchAndLogCorroboration"]["apiGateway4xx"], 14.0)
            self.assertIsNone(report["cloudWatchAndLogCorroboration"]["apiLambdaThrottles"])

            # 503-only phải FAIL.
            mpath2 = Path(tmp) / "t503.json"
            ctx2 = _fake_ctx(mpath2, http_fn=lambda *a, **kw: {"status": 503, "body": {"message": "Service Unavailable"}})
            res.run_case(_args("throttle429", "run", mpath2, apply=True), ctx2, sleep_fn=lambda _: None)
            with self.assertRaisesRegex(RuntimeError, "không được coi HTTP 503 là 429 PASS"):
                res.run_verify(_args("throttle429", "verify", mpath2), ctx2)

            # Có 500 khác 503 -> phải FAIL.
            mpath3 = Path(tmp) / "t500.json"
            n3 = [0]

            def http_500(*a, **kw):
                n3[0] += 1
                st = 200 if n3[0] <= 5 else (429 if n3[0] <= 20 else 500)
                return {"status": st, "body": {}}

            ctx3 = _fake_ctx(mpath3, http_fn=http_500)
            res.run_case(_args("throttle429", "run", mpath3, apply=True), ctx3, sleep_fn=lambda _: None)
            with self.assertRaisesRegex(RuntimeError, "5xx khác ngoài 503"):
                res.run_verify(_args("throttle429", "verify", mpath3), ctx3)

    def test_http_503_attribution_requires_evidence(self):
        resps_4_503 = (
            [{"status": 200}] * 10
            + [{"status": 429, "message": "Too Many Requests"}] * 10
            + [{"status": 503, "message": "Service Unavailable"}] * 4
        )
        # Thiếu metric -> UNCONFIRMED_MISSING_EVIDENCE (không mặc định Lambda throttling).
        self.assertEqual(
            res._assess_http_503_cause(resps_4_503, None)["status"],
            "UNCONFIRMED_MISSING_EVIDENCE",
        )
        # Metric = 0 -> NOT_CORROBORATED_LAMBDA_THROTTLING.
        self.assertEqual(
            res._assess_http_503_cause(resps_4_503, 0.0)["status"],
            "NOT_CORROBORATED_LAMBDA_THROTTLING",
        )
        # 0 < Metric < 4 -> PARTIALLY_CORROBORATED_LAMBDA_THROTTLING.
        self.assertEqual(
            res._assess_http_503_cause(resps_4_503, 2.0)["status"],
            "PARTIALLY_CORROBORATED_LAMBDA_THROTTLING",
        )
        # Metric >= 4 -> CORROBORATED_LAMBDA_THROTTLING.
        self.assertEqual(
            res._assess_http_503_cause(resps_4_503, 4.0)["status"],
            "CORROBORATED_LAMBDA_THROTTLING",
        )
        # Không có 503 -> NONE.
        self.assertEqual(
            res._assess_http_503_cause([{"status": 200}, {"status": 429}], None)["status"],
            "NONE",
        )
        # Tất cả 503 có errorTypeHeader throttling dù thiếu metric -> CORROBORATED_BY_ERROR_HEADER.
        resps_hdr = [
            {"status": 503, "errorTypeHeader": "TooManyRequestsException"},
            {"status": 503, "errorTypeHeader": "ThrottlingException"},
        ]
        self.assertEqual(
            res._assess_http_503_cause(resps_hdr, None)["status"],
            "CORROBORATED_BY_ERROR_HEADER",
        )

    def test_timeout10s_requires_exact_request_id_correlation_and_completed_idempotency(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / "to.json"
            fp = w309.compute_payload_fingerprint(ORDER_ID, w309.DEFAULT_PRODUCT_ID, 2, 150000)
            order_item = {
                "orderId": {"S": ORDER_ID},
                "processingCount": {"N": "1"},
                "payloadFingerprint": {"S": fp},
                "status": {"S": "PROCESSED"},
            }
            req1 = "11111111-2222-3333-4444-555555555555"
            req2 = "22222222-3333-4444-5555-666666666666"
            base_events = [
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req1, "messageId": "m-1", "attempt": 1, "created": True, "outcome": "EXECUTED"})},
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req2, "messageId": "m-1", "attempt": 2, "created": False, "outcome": "EXECUTED"})},
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req2, "messageId": "m-1", "attempt": 2, "created": False, "outcome": "SUCCESS"})},
            ]
            ctx = _fake_ctx(
                mpath,
                events=base_events + [{"message": f"2026-12-23T02:00:10Z {req1} Task timed out after 10.01 seconds"}],
                http_fn=lambda *a, **kw: {"status": 202, "body": {"orderId": ORDER_ID, "status": "ACCEPTED"}, "requestIdHeader": "api-r1"},
            )
            res.run_case(_args("timeout10s", "run", mpath, apply=True), ctx, sleep_fn=lambda _: None)
            ctx["_orders"][ORDER_ID] = order_item
            ctx["_idems"][ctx["_idem_key"]] = _completed_idem_item(ORDER_ID)

            report = res.run_verify(_args("timeout10s", "verify", mpath, timeout_seconds=30), ctx, sleep_fn=lambda _: None)
            self.assertEqual(report["runtimeTimeoutMatchedCount"], 1)
            self.assertEqual(report["attempt1RequestId"], req1)
            self.assertTrue(report["idempotencyRecord"]["valid"])
            self.assertIn("NONE", report["partialBatchResponseEffectOnRuntimeTermination"])

            res.run_cleanup(_args("timeout10s", "cleanup", mpath, apply=True), ctx, sleep_fn=lambda _: None)
            self.assertEqual(ctx["_state"]["env"]["ORDER_TEST_FAULT_MODE"], "off")
            self.assertNotIn("ORDER_TEST_TIMEOUT_DELAY_MS", ctx["_state"]["env"])

            # Runtime timeout của requestId KHÁC không được tính cho attempt 1.
            ctx_wrong_req = _fake_ctx(
                mpath,
                events=base_events + [{"message": "2026-12-23T02:00:10Z 99999999-9999-9999-9999-999999999999 Task timed out after 10.01 seconds"}],
                order_item=order_item,
                idem_item=_completed_idem_item(ORDER_ID),
            )
            with self.assertRaisesRegex(RuntimeError, "tương quan đúng requestId"):
                res.run_verify(_args("timeout10s", "verify", mpath, timeout_seconds=30),
                               ctx_wrong_req, sleep_fn=lambda _: None, clock_fn=_advancing_clock())

    def test_hardcrash_requires_sigkill_on_attempt1_and_rejects_js_exception(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / "hc.json"
            fp = w309.compute_payload_fingerprint(ORDER_ID, w309.DEFAULT_PRODUCT_ID, 2, 150000)
            order_item = {
                "orderId": {"S": ORDER_ID},
                "processingCount": {"N": "1"},
                "payloadFingerprint": {"S": fp},
                "status": {"S": "PROCESSED"},
            }
            req1 = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
            req2 = "bbbbbbbb-cccc-dddd-eeee-ffffffffffff"
            base_events = [
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req1, "messageId": "m-2", "attempt": 1, "created": True, "outcome": "EXECUTED"})},
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req2, "messageId": "m-2", "attempt": 2, "created": False, "outcome": "EXECUTED"})},
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req2, "messageId": "m-2", "attempt": 2, "created": False, "outcome": "SUCCESS"})},
            ]
            ctx = _fake_ctx(
                mpath,
                events=base_events + [{"message": f"RequestId: {req1} Error: Runtime exited with error: signal: killed Runtime.ExitError"}],
                http_fn=lambda *a, **kw: {"status": 202, "body": {"orderId": ORDER_ID, "status": "ACCEPTED"}},
            )
            res.run_case(_args("hardcrash", "run", mpath, apply=True), ctx, sleep_fn=lambda _: None)
            ctx["_orders"][ORDER_ID] = order_item
            ctx["_idems"][ctx["_idem_key"]] = _completed_idem_item(ORDER_ID)

            report = res.run_verify(_args("hardcrash", "verify", mpath, timeout_seconds=30), ctx, sleep_fn=lambda _: None)
            self.assertEqual(report["crashMechanism"], "SIGKILL")
            self.assertFalse(report["oomTested"])
            self.assertTrue(report["runtimeTerminationVsJsError"]["realRuntimeTerminationObserved"])
            self.assertFalse(report["runtimeTerminationVsJsError"]["simulatedJsErrorObserved"])
            self.assertEqual(report["runtimeHardCrashMatchedCount"], 1)
            self.assertFalse(report["simulatedPostWriteCrashOnAttempt1"])
            self.assertTrue(report["idempotencyRecord"]["valid"])

            # Generic Runtime.ExitError KHÔNG có signal: killed / SIGKILL -> phải FAIL!
            ctx_generic_exit = _fake_ctx(
                mpath,
                events=base_events + [{"message": f"RequestId: {req1} Error: Runtime exited with error: exit status 1 Runtime.ExitError"}],
                order_item=order_item,
                idem_item=_completed_idem_item(ORDER_ID),
            )
            with self.assertRaisesRegex(RuntimeError, "không chấp nhận Runtime.ExitError chung chung"):
                res.run_verify(_args("hardcrash", "verify", mpath, timeout_seconds=30),
                               ctx_generic_exit, sleep_fn=lambda _: None, clock_fn=_advancing_clock())

            # Xuất hiện SimulatedPostWriteCrashError trên attempt 1 -> phải FAIL.
            ctx_bad = _fake_ctx(
                mpath,
                events=base_events + [
                    {"message": f"RequestId: {req1} Error: Runtime exited with error: signal: killed"},
                    {"message": json.dumps({"orderId": ORDER_ID, "requestId": req1, "messageId": "m-2", "attempt": 1, "errorType": "SimulatedPostWriteCrashError", "outcome": "FAILED"})},
                ],
                order_item=order_item,
                idem_item=_completed_idem_item(ORDER_ID),
            )
            with self.assertRaisesRegex(RuntimeError, "không được coi ngoại lệ JS là hard crash"):
                res.run_verify(_args("hardcrash", "verify", mpath, timeout_seconds=30),
                               ctx_bad, sleep_fn=lambda _: None, clock_fn=_advancing_clock())

    def test_timeout10s_rejects_js_timeout_error_and_throttle429_requires_corroboration(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / "to-js.json"
            fp = w309.compute_payload_fingerprint(ORDER_ID, w309.DEFAULT_PRODUCT_ID, 2, 150000)
            order_item = {
                "orderId": {"S": ORDER_ID},
                "processingCount": {"N": "1"},
                "payloadFingerprint": {"S": fp},
                "status": {"S": "PROCESSED"},
            }
            req1 = "11111111-2222-3333-4444-555555555555"
            req2 = "22222222-3333-4444-5555-666666666666"
            events = [
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req1, "messageId": "m-1", "attempt": 1, "created": True, "outcome": "EXECUTED"})},
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req1, "messageId": "m-1", "attempt": 1, "errorType": "SimulatedTimeoutFaultNotTerminatedError", "outcome": "FAILED"})},
                {"message": f"2026-12-23T02:00:10Z {req1} Task timed out after 10.01 seconds"},
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req2, "messageId": "m-1", "attempt": 2, "created": False, "outcome": "EXECUTED"})},
                {"message": json.dumps({"orderId": ORDER_ID, "requestId": req2, "messageId": "m-1", "attempt": 2, "created": False, "outcome": "SUCCESS"})},
            ]
            ctx = _fake_ctx(
                mpath,
                events=events,
                http_fn=lambda *a, **kw: {"status": 202, "body": {"orderId": ORDER_ID, "status": "ACCEPTED"}},
            )
            res.run_case(_args("timeout10s", "run", mpath, apply=True), ctx, sleep_fn=lambda _: None)
            ctx["_orders"][ORDER_ID] = order_item
            ctx["_idems"][ctx["_idem_key"]] = _completed_idem_item(ORDER_ID)
            with self.assertRaisesRegex(RuntimeError, "không được coi lỗi JS mô phỏng là runtime timeout"):
                res.run_verify(_args("timeout10s", "verify", mpath, timeout_seconds=30),
                               ctx, sleep_fn=lambda _: None, clock_fn=_advancing_clock())

            # HTTP 429 trần không có thông điệp Too Many Requests -> FAIL.
            m429 = Path(tmp) / "t429-bare.json"
            n = [0]

            def http_bare_429(*a, **kw):
                n[0] += 1
                return {"status": 200 if n[0] <= 10 else 429, "body": {}}

            ctx_bare = _fake_ctx(m429, http_fn=http_bare_429)
            res.run_case(_args("throttle429", "run", m429, apply=True), ctx_bare, sleep_fn=lambda _: None)
            with self.assertRaisesRegex(RuntimeError, "Too Many Requests"):
                res.run_verify(_args("throttle429", "verify", m429), ctx_bare)

            # HTTP 429 có message nhưng CW 4xx = 0 mâu thuẫn -> FAIL.
            m429_c = Path(tmp) / "t429-cw0.json"
            n2 = [0]

            def http_msg_429(*a, **kw):
                n2[0] += 1
                return {
                    "status": 200 if n2[0] <= 10 else 429,
                    "body": {"message": "Too Many Requests"} if n2[0] > 10 else {},
                    "requestIdHeader": f"req-{n2[0]}",
                }

            ctx_cw0 = _fake_ctx(m429_c, http_fn=http_msg_429, cw_metrics={("AWS/ApiGateway", "4xx"): 0.0})
            res.run_case(_args("throttle429", "run", m429_c, apply=True), ctx_cw0, sleep_fn=lambda _: None)
            with self.assertRaisesRegex(RuntimeError, "mâu thuẫn với HTTP 429"):
                res.run_verify(_args("throttle429", "verify", m429_c), ctx_cw0)

            # Manifest sai consumerZipSha256Base64 -> FAIL.
            with self.assertRaisesRegex(RuntimeError, "artifact SHA256"):
                res.run_verify(_args("throttle429", "verify", m429_c, zip_sha256_base64=API_SHA), ctx_cw0)


if __name__ == "__main__":
    unittest.main()
