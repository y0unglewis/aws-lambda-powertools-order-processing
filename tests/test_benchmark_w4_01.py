"""Regression tests mock cho scripts/benchmark_w4_01.py (không gọi AWS thật)."""
import argparse
import base64
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts import benchmark_w4_01 as bench
from scripts import improved_aws as infra
from scripts import test_w3_09_integration as w309

ACCOUNT = "123456789012"
REGION = "us-east-1"
GIT_SHA_BASE = "1" * 40
GIT_SHA_IMP = "2" * 40
API_SHA_BASE = base64.b64encode(hashlib.sha256(b"api-base").digest()).decode("ascii")
CON_SHA_BASE = base64.b64encode(hashlib.sha256(b"con-base").digest()).decode("ascii")
API_SHA_IMP = base64.b64encode(hashlib.sha256(b"api-imp").digest()).decode("ascii")
CON_SHA_IMP = base64.b64encode(hashlib.sha256(b"con-imp").digest()).decode("ascii")


def _args(phase, variant="improved", run_id="W401-20261223010000", events=10, **overrides):
    defaults = {
        "phase": phase,
        "account": ACCOUNT,
        "region": REGION,
        "prefix": infra.DEFAULT_PREFIX,
        "variant": variant,
        "run_id": run_id,
        "git_sha": GIT_SHA_IMP if variant == "improved" else GIT_SHA_BASE,
        "api_zip_sha256_base64": API_SHA_IMP if variant == "improved" else API_SHA_BASE,
        "consumer_zip_sha256_base64": CON_SHA_IMP if variant == "improved" else CON_SHA_BASE,
        "events": events,
        "allow_custom_events": False,
        "duplicate_ratio": 0.3,
        "seed": 20261223,
        "rate_rps": 2.0,
        "max_in_flight": 2,
        "enable_mapping": False,
        "retry_on_throttle": False,
        "max_retries": 3,
        "poll_timeout_seconds": 60,
        "logs_settle_seconds": 0,
        "manifest": None,
        "output_dir": None,
        "baseline_summary": None,
        "improved_summary": None,
        "apply": False,
    }
    defaults.update(overrides)
    return argparse.Namespace(**defaults)


class _FakeCtx:
    def __init__(
        self,
        variant,
        orders_items,
        consumer_events,
        manifest_path,
        mapping_state="Disabled",
        dlq_visible=0,
        esm_source_arn=None,
        consumer_memory_mb=256,
        cw_datapoints=None,
    ):
        names = infra.resource_names(infra.DEFAULT_PREFIX)
        self.variant = variant
        self.mapping_state = mapping_state
        self.dlq_visible = dlq_visible
        self.esm_source_arn = esm_source_arn or infra.arn(REGION, ACCOUNT, "sqs", names["queue"])
        self.consumer_memory_mb = consumer_memory_mb
        self.cw_datapoints = cw_datapoints if cw_datapoints is not None else {}
        self.purged = False
        self.deleted = []

        class _Paginator:
            def __init__(self, fn):
                self._fn = fn

            def paginate(self, **kwargs):
                yield self._fn(**kwargs)

        class _DDB:
            def __init__(self, items, outer):
                self._items = items
                self._outer = outer

            def describe_table(self, TableName):
                if self._outer.variant == "baseline" and "idempotency" in TableName:
                    raise infra.ClientError(
                        {"Error": {"Code": "ResourceNotFoundException", "Message": "not found"}},
                        "DescribeTable",
                    )
                return {"Table": {"TableName": TableName, "TableArn": f"arn:aws:dynamodb:{REGION}:{ACCOUNT}:table/{TableName}"}}

            def describe_time_to_live(self, TableName):
                return {"TimeToLiveDescription": {"TimeToLiveStatus": "ENABLED", "AttributeName": "expiration"}}

            def list_tags_of_resource(self, ResourceArn):
                return {"Tags": [{"Key": k, "Value": v} for k, v in infra.BASE_TAGS.items()]}

            def get_item(self, TableName, Key, ConsistentRead=False):
                item = self._items.get(Key["orderId"]["S"])
                return {"Item": item} if item else {}

            def delete_table(self, **kwargs):
                self._outer.deleted.append(kwargs)

        class _SQS:
            def __init__(self, outer):
                self._outer = outer

            def get_queue_url(self, QueueName):
                return {"QueueUrl": f"https://sqs.{REGION}.amazonaws.com/{ACCOUNT}/{QueueName}"}

            def list_queue_tags(self, QueueUrl):
                return {"Tags": dict(infra.BASE_TAGS)}

            def get_queue_attributes(self, QueueUrl, AttributeNames):
                is_dlq = QueueUrl.endswith("-dlq")
                return {"Attributes": {
                    "ApproximateNumberOfMessages": str(self._outer.dlq_visible if is_dlq else 0),
                    "ApproximateNumberOfMessagesNotVisible": "0",
                    "ApproximateNumberOfMessagesDelayed": "0",
                    "VisibilityTimeout": "60",
                    "RedrivePolicy": json.dumps({"maxReceiveCount": 5}),
                }}

            def purge_queue(self, **kwargs):
                self._outer.purged = True

        class _Lam:
            def __init__(self, outer):
                self._outer = outer

            def get_function(self, FunctionName):
                if outer.variant == "improved":
                    sha = API_SHA_IMP if FunctionName.endswith("-api") else CON_SHA_IMP
                else:
                    sha = API_SHA_BASE if FunctionName.endswith("-api") else CON_SHA_BASE
                env = {"ORDERS_TABLE_NAME": names["orders_table"]}
                if FunctionName.endswith("-consumer") and outer.variant == "improved":
                    env["ORDER_TEST_FAULT_MODE"] = "off"
                mem = outer.consumer_memory_mb if FunctionName.endswith("-consumer") else 256
                return {
                    "Configuration": {
                        "FunctionName": FunctionName,
                        "FunctionArn": f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{FunctionName}",
                        "Role": f"arn:aws:iam::{ACCOUNT}:role/LabRole",
                        "Runtime": "nodejs22.x",
                        "Timeout": 10,
                        "MemorySize": mem,
                        "CodeSha256": sha,
                        "Environment": {"Variables": env},
                    },
                    "Tags": dict(infra.BASE_TAGS),
                }

            def get_paginator(self, name):
                def _list(**kwargs):
                    return {"EventSourceMappings": [{
                        "UUID": "esm-1",
                        "EventSourceArn": self._outer.esm_source_arn,
                        "FunctionArn": f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{names['consumer_fn']}",
                        "State": self._outer.mapping_state,
                        "BatchSize": 5,
                        "MaximumBatchingWindowInSeconds": 0,
                        "ScalingConfig": {"MaximumConcurrency": 5},
                        "FunctionResponseTypes": ["ReportBatchItemFailures"] if self._outer.variant == "improved" else [],
                    }]}
                return _Paginator(_list)

            def get_event_source_mapping(self, UUID):
                return {"UUID": UUID, "State": self._outer.mapping_state}

            def update_event_source_mapping(self, UUID, Enabled):
                self._outer.mapping_state = "Enabled" if Enabled else "Disabled"
                return {"UUID": UUID, "State": self._outer.mapping_state}

            def get_account_settings(self):
                return {"AccountLimit": {"ConcurrentExecutions": 400, "UnreservedConcurrentExecutions": 393}}

            def get_function_concurrency(self, FunctionName):
                return {"ReservedConcurrentExecutions": 2 if FunctionName.endswith("-api") else 5}

        outer = self

        class _API:
            def get_paginator(self, name):
                return _Paginator(lambda **kw: {"Items": [{
                    "Name": names["http_api"],
                    "ApiId": "api-1",
                    "ApiEndpoint": "https://example.execute-api.us-east-1.amazonaws.com",
                    "Tags": dict(infra.BASE_TAGS),
                }]})

            def get_stage(self, ApiId, StageName):
                if outer.variant == "improved":
                    return {"DefaultRouteSettings": {"ThrottlingBurstLimit": 10, "ThrottlingRateLimit": 5.0}}
                return {"DefaultRouteSettings": {}}

        class _Logs:
            def get_paginator(self, name):
                return _Paginator(lambda **kw: {"logGroups": []})

            def filter_log_events(self, **kwargs):
                return {"events": consumer_events}

        class _CW:
            def get_dashboard(self, DashboardName):
                raise infra.ClientError({"Error": {"Code": "DashboardNotFoundError", "Message": "missing"}}, "GetDashboard")

            def describe_alarms(self, AlarmNames, AlarmTypes=None):
                return {"MetricAlarms": []}

            def get_metric_statistics(self, Namespace, MetricName, Dimensions, StartTime, EndTime, Period, Statistics):
                fn = Dimensions[0]["Value"] if Dimensions else ""
                dps = outer.cw_datapoints.get((fn, MetricName), [])
                return {"Datapoints": dps}

        self.ctx = {
            "ddb": _DDB(orders_items, outer),
            "sqs": _SQS(outer),
            "lam": _Lam(outer),
            "api": _API(),
            "logs": _Logs(),
            "cw": _CW(),
            "names": names,
            "http": None,
            "manifest_path": str(manifest_path),
        }


def _make_full_order_item(order, processing_count=1, status="PROCESSED", processed_at="2026-12-23T01:00:05.000Z",
                          override_fp=None, override_total=None):
    oid = order["orderId"]
    total = order["quantity"] * order["unitPrice"] if override_total is None else override_total
    fp = override_fp or w309.compute_payload_fingerprint(oid, order["productId"], order["quantity"], order["unitPrice"])
    return {
        "orderId": {"S": oid},
        "productId": {"S": order["productId"]},
        "quantity": {"N": str(order["quantity"])},
        "unitPrice": {"N": str(order["unitPrice"])},
        "totalAmount": {"N": str(total)},
        "payloadFingerprint": {"S": fp},
        "processingCount": {"N": str(processing_count)},
        "status": {"S": status},
        "processedAt": {"S": processed_at},
    }


def _make_complete_logs(variant, requests, unique_orders):
    events = []
    if variant == "baseline":
        events.append({"logStreamName": "s-base", "timestamp": 1000, "message": "START RequestId: r-b1"})
        seen_pc = {}
        for i, req in enumerate(requests, start=1):
            if req.get("httpStatus") != 202:
                continue
            oid = req["orderId"]
            seen_pc[oid] = seen_pc.get(oid, 0) + 1
            events.append({
                "logStreamName": "s-base", "timestamp": 1010 + i,
                "message": f"Order processed: {oid}, processingCount: {seen_pc[oid]}, messageId: mb-{i}",
            })
        events.append({"logStreamName": "s-base", "timestamp": 1500, "message": "REPORT RequestId: r-b1\tDuration: 120.5 ms\tInit Duration: 250 ms"})
        # Invocation nhiễu ngoài run -> bị loại.
        events.append({"logStreamName": "s-noise", "timestamp": 1510, "message": "REPORT RequestId: r-noise\tDuration: 500.0 ms"})
        return events

    accepted = [r for r in requests if r.get("httpStatus") == 202]
    events.append({"logStreamName": "s-imp", "timestamp": 1000, "message": "START RequestId: r-i1"})
    seen_ids = set()
    dup_count = 0
    for i, req in enumerate(accepted, start=1):
        oid = req["orderId"]
        is_first = oid not in seen_ids
        seen_ids.add(oid)
        if not is_first:
            dup_count += 1
        else:
            events.append({
                "logStreamName": "s-imp", "timestamp": 1100 + i * 2,
                "message": json.dumps({"orderId": oid, "requestId": "r-i1", "messageId": f"mi-{i}", "outcome": "EXECUTED", "attempt": 1}),
            })
        events.append({
            "logStreamName": "s-imp", "timestamp": 1101 + i * 2,
            "message": json.dumps({"orderId": oid, "requestId": "r-i1", "messageId": f"mi-{i}", "outcome": "SUCCESS", "attempt": 1}),
        })
    events.append({
        "logStreamName": "s-imp", "timestamp": 1400,
        "message": json.dumps({
            "_aws": {"CloudWatchMetrics": [{"Namespace": "OrderProcessing"}]},
            "OrdersReceived": len(accepted),
            "OrdersProcessed": len(seen_ids),
            "DuplicateOrders": dup_count,
            "ProcessingDuration": [35.0, 20.0, 18.0],
        }),
    })
    events.append({"logStreamName": "s-imp", "timestamp": 1450, "message": "REPORT RequestId: r-i1\tDuration: 60.2 ms"})
    # Invocation nhiễu + EMF ngoài run trên stream khác -> bị loại.
    events.append({"logStreamName": "s-noise", "timestamp": 1460, "message": "START RequestId: r-noise"})
    events.append({
        "logStreamName": "s-noise", "timestamp": 1465,
        "message": json.dumps({
            "_aws": {"CloudWatchMetrics": [{"Namespace": "OrderProcessing"}]},
            "OrderConflicts": 99,
        }),
    })
    events.append({"logStreamName": "s-noise", "timestamp": 1470, "message": "REPORT RequestId: r-noise\tDuration: 800.0 ms"})
    return events


class BenchmarkW401Tests(unittest.TestCase):
    def test_deterministic_workload_identical_across_variants_for_10_and_100(self):
        for total, exp_unique, exp_dup in ((10, 7, 3), (100, 70, 30)):
            w1 = bench.generate_workload("W401-20261223010000", total, 0.3, seed=20261223)
            w2 = bench.generate_workload("W401-20261223010000", total, 0.3, seed=20261223)
            self.assertEqual(w1["uniqueCount"], exp_unique)
            self.assertEqual(w1["duplicateCount"], exp_dup)
            self.assertEqual(len(w1["requests"]), total)
            self.assertEqual(w1["requests"], w2["requests"])
            self.assertEqual(w1["fixtureDigestSha256"], w2["fixtureDigestSha256"])

    def test_preflight_warns_disabled_esm_and_run_requires_explicit_enable(self):
        with self.assertRaisesRegex(RuntimeError, "chỉ đọc"):
            bench.validate_args(_args("preflight", apply=True))
        with tempfile.TemporaryDirectory() as tmp:
            fake = _FakeCtx("improved", {}, [], Path(tmp) / "m.json", mapping_state="Disabled")
            res = bench.run_preflight(_args("preflight"), fake.ctx, sleep_fn=lambda _: None)
            self.assertTrue(any("Disabled" in w for w in res["warnings"]))
            with self.assertRaisesRegex(RuntimeError, "--enable-mapping"):
                bench.run_benchmark(_args("run", manifest=str(Path(tmp) / "m.json"), apply=True),
                                    fake.ctx, sleep_fn=lambda _: None)
            self.assertEqual(fake.mapping_state, "Disabled")

    def test_guards_require_both_shas_valid_esm_arn_and_empty_dlq(self):
        with self.assertRaisesRegex(RuntimeError, "api-zip-sha256-base64"):
            bench.validate_args(_args("preflight", api_zip_sha256_base64=None))
        with self.assertRaisesRegex(RuntimeError, "consumer-zip-sha256-base64"):
            bench.validate_args(_args("preflight", consumer_zip_sha256_base64=None))
        with tempfile.TemporaryDirectory() as tmp:
            bad_esm = _FakeCtx(
                "improved", {}, [], Path(tmp) / "m.json",
                esm_source_arn=f"arn:aws:sqs:{REGION}:{ACCOUNT}:wrong-queue",
            )
            with self.assertRaisesRegex(RuntimeError, "Event Source Mapping không khớp"):
                bench.run_preflight(_args("preflight"), bad_esm.ctx, sleep_fn=lambda _: None)

            dirty_dlq = _FakeCtx("improved", {}, [], Path(tmp) / "m.json", dlq_visible=1)
            with self.assertRaisesRegex(RuntimeError, "rỗng"):
                bench.run_preflight(_args("preflight"), dirty_dlq.ctx, sleep_fn=lambda _: None)

    def test_emf_correlation_warm_stream_isolates_foreign_invocation_and_rejects_ambiguous(self):
        targets = {"W401-20261223010000-ORD-001"}
        # BẮT BUỘC: hai invocation cùng warm logStreamName; ngoài run=12, trong run=1 -> phải ra 1 (không phải 13).
        warm_events = [
            {"logStreamName": "warm-stream-1", "timestamp": 1000, "message": "START RequestId: req-foreign"},
            {"logStreamName": "warm-stream-1", "timestamp": 1010,
             "message": json.dumps({"orderId": "OTHER-ORDER", "requestId": "req-foreign", "messageId": "m-f", "outcome": "SUCCESS", "attempt": 1})},
            {"logStreamName": "warm-stream-1", "timestamp": 1020,
             "message": json.dumps({"_aws": {"CloudWatchMetrics": []}, "OrdersReceived": 12, "OrdersProcessed": 12})},
            {"logStreamName": "warm-stream-1", "timestamp": 1030, "message": "REPORT RequestId: req-foreign\tDuration: 90.0 ms"},
            {"logStreamName": "warm-stream-1", "timestamp": 2000, "message": "START RequestId: req-in-run"},
            {"logStreamName": "warm-stream-1", "timestamp": 2010,
             "message": json.dumps({"orderId": "W401-20261223010000-ORD-001", "requestId": "req-in-run", "messageId": "m-1", "outcome": "SUCCESS", "attempt": 1})},
            {"logStreamName": "warm-stream-1", "timestamp": 2020,
             "message": json.dumps({"_aws": {"CloudWatchMetrics": []}, "OrdersReceived": 1, "OrdersProcessed": 1})},
            {"logStreamName": "warm-stream-1", "timestamp": 2030, "message": "REPORT RequestId: req-in-run\tDuration: 25.0 ms"},
        ]
        parsed = bench.parse_consumer_logs(warm_events, targets, variant="improved")
        self.assertTrue(parsed["emfAttribution"]["reliable"])
        self.assertEqual(parsed["emfTotals"]["OrdersReceived"], 1)
        self.assertEqual(parsed["emfAttribution"]["excludedForeignEmfEventCount"], 1)
        self.assertEqual(parsed["uncorrelatedInvocationsExcluded"], 1)

        # EMF ngoài ranh giới START..REPORT trên stream của run -> không cộng theo stream, đánh dấu incomplete.
        unattr_events = list(warm_events) + [
            {"logStreamName": "warm-stream-1", "timestamp": 3000,
             "message": json.dumps({"_aws": {"CloudWatchMetrics": []}, "OrdersReceived": 5})},
        ]
        parsed_unattr = bench.parse_consumer_logs(unattr_events, targets, variant="improved")
        self.assertFalse(parsed_unattr["emfAttribution"]["reliable"])
        self.assertIsNone(parsed_unattr["emfTotals"])

        # Mixed invocation (cùng requestId chứa đơn trong run và đơn ngoài run) -> unreliable.
        mixed_events = [
            {"logStreamName": "warm-stream-2", "timestamp": 1000, "message": "START RequestId: req-mix"},
            {"logStreamName": "warm-stream-2", "timestamp": 1010,
             "message": json.dumps({"orderId": "W401-20261223010000-ORD-001", "requestId": "req-mix", "messageId": "m-1", "outcome": "SUCCESS", "attempt": 1})},
            {"logStreamName": "warm-stream-2", "timestamp": 1015,
             "message": json.dumps({"orderId": "FOREIGN-ORDER", "requestId": "req-mix", "messageId": "m-2", "outcome": "SUCCESS", "attempt": 1})},
            {"logStreamName": "warm-stream-2", "timestamp": 1020,
             "message": json.dumps({"_aws": {"CloudWatchMetrics": []}, "OrdersReceived": 2})},
            {"logStreamName": "warm-stream-2", "timestamp": 1030, "message": "REPORT RequestId: req-mix\tDuration: 40.0 ms"},
        ]
        parsed_mixed = bench.parse_consumer_logs(mixed_events, targets, variant="improved")
        self.assertFalse(parsed_mixed["emfAttribution"]["reliable"])
        self.assertIsNone(parsed_mixed["emfTotals"])

    def test_parse_consumer_logs_baseline_correlates_run_and_keeps_missing_none(self):
        targets = {"W401-20261223010000-ORD-001"}
        events = [
            {"logStreamName": "s1", "timestamp": 1000, "message": "START RequestId: req-in-run"},
            {"logStreamName": "s1", "timestamp": 1010,
             "message": "Order processed: W401-20261223010000-ORD-001, processingCount: 1, messageId: m-1"},
            {"logStreamName": "s1", "timestamp": 1020, "message": "REPORT RequestId: req-in-run\tDuration: 55.5 ms\tInit Duration: 200 ms"},
            {"logStreamName": "s2", "timestamp": 1005, "message": "START RequestId: req-other"},
            {"logStreamName": "s2", "timestamp": 1015,
             "message": "Order processed: OTHER-ORDER, processingCount: 1, messageId: m-other"},
            {"logStreamName": "s2", "timestamp": 1025, "message": "REPORT RequestId: req-other\tDuration: 99.0 ms"},
        ]
        parsed = bench.parse_consumer_logs(events, targets, variant="baseline")
        self.assertEqual(len(parsed["invocations"]), 1)
        self.assertEqual(parsed["invocations"][0]["requestId"], "req-in-run")
        self.assertEqual(parsed["uncorrelatedInvocationsExcluded"], 1)
        self.assertIsNone(parsed["emfTotals"])
        self.assertIsNone(parsed["structured"])
        self.assertEqual(parsed["baselineLogStats"]["successfulProcessedLogLines"], 1)

    def test_cloudwatch_lambda_metrics_collected_separately_and_missing_kept_none(self):
        names = infra.resource_names(infra.DEFAULT_PREFIX)
        ts = datetime(2026, 12, 23, 1, 0, 0, tzinfo=timezone.utc)
        cw_dps = {
            (names["api_fn"], "ConcurrentExecutions"): [{"Timestamp": ts, "Maximum": 2.0, "Unit": "Count"}],
            (names["api_fn"], "Invocations"): [{"Timestamp": ts, "Sum": 10.0, "Unit": "Count"}],
            (names["consumer_fn"], "ConcurrentExecutions"): [{"Timestamp": ts, "Maximum": 3.0, "Unit": "Count"}],
            (names["consumer_fn"], "Invocations"): [{"Timestamp": ts, "Sum": 10.0, "Unit": "Count"}],
            (names["consumer_fn"], "Errors"): [{"Timestamp": ts, "Sum": 0.0, "Unit": "Count"}],
            # Throttles không có datapoint -> phải giữ None, không thay bằng 0.
        }
        fake = _FakeCtx("improved", {}, [], Path("unused"), cw_datapoints=cw_dps)
        res = bench.collect_lambda_cloudwatch_metrics(
            fake.ctx["cw"], names["api_fn"], names["consumer_fn"],
            int(ts.timestamp() * 1000), int(ts.timestamp() * 1000) + 30000,
        )
        self.assertTrue(res["summary"]["doNotSumFunctionMaxima"])
        self.assertEqual(res["summary"]["api"]["ConcurrentExecutions"]["value"], 2.0)
        self.assertEqual(res["summary"]["api"]["ConcurrentExecutions"]["statistic"], "Maximum")
        self.assertEqual(res["summary"]["consumer"]["ConcurrentExecutions"]["value"], 3.0)
        self.assertIsNone(res["summary"]["consumer"]["Throttles"]["value"])
        self.assertEqual(res["summary"]["consumer"]["Throttles"]["datapointCount"], 0)
        self.assertEqual(len(res["raw"]["api"]["Invocations"]["rawDatapoints"]), 1)

    def test_completeness_rejects_missing_logs_bad_processing_count_and_fixture_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            run_id = "W401-20261223010000"
            workload = bench.generate_workload(run_id, 10, 0.3, seed=20261223)

            def _run_case(variant, custom_logs=None, corrupt_order_fn=None):
                manifest_path = tmp_path / f"{variant}-{id(custom_logs)}.json"
                out_dir = tmp_path / f"out-{variant}-{id(custom_logs)}"
                orders_items = {}
                sent = []

                def fake_http(method, endpoint, path, payload, signed=True):
                    oid = payload["orderId"]
                    if oid not in orders_items:
                        orders_items[oid] = _make_full_order_item(payload, processing_count=1)
                    elif variant == "baseline":
                        orders_items[oid]["processingCount"]["N"] = str(int(orders_items[oid]["processingCount"]["N"]) + 1)
                    resp = {"status": 202, "body": {"orderId": oid, "status": "ACCEPTED"}}
                    sent.append((payload, resp))
                    return resp

                fake = _FakeCtx(variant, orders_items, [], manifest_path, mapping_state="Enabled")
                fake.ctx["http"] = fake_http
                clock = [1797987600.0]

                def tick():
                    clock[0] += 0.05
                    return clock[0]

                manifest = bench.run_benchmark(
                    _args("run", variant=variant, run_id=run_id, manifest=str(manifest_path), apply=True),
                    fake.ctx, sleep_fn=lambda _: None, clock_fn=tick,
                )
                if corrupt_order_fn:
                    corrupt_order_fn(orders_items)
                logs = custom_logs(manifest["requests"], workload["uniqueOrders"])
                fake.ctx["logs"].filter_log_events = lambda **kw: {"events": logs}
                with self.assertRaisesRegex(RuntimeError, "INCOMPLETE"):
                    bench.run_verify(
                        _args("verify", variant=variant, run_id=run_id, manifest=str(manifest_path), output_dir=str(out_dir)),
                        fake.ctx, sleep_fn=lambda _: None, clock_fn=tick,
                    )
                return json.loads((out_dir / "summary.json").read_text(encoding="utf-8"))

            # Tái hiện lỗi review: Baseline 10 accepted nhưng chỉ 7 processed log lines -> KHÔNG runCompleted!
            s_base = _run_case(
                "baseline",
                custom_logs=lambda reqs, uo: [
                    {"logStreamName": "sb", "timestamp": 1000, "message": "START RequestId: rb1"},
                    *[
                        {"logStreamName": "sb", "timestamp": 1010 + i,
                         "message": f"Order processed: {o['orderId']}, processingCount: 1, messageId: m-{i}"}
                        for i, o in enumerate(uo, start=1)
                    ],
                    {"logStreamName": "sb", "timestamp": 1200, "message": "REPORT RequestId: rb1\tDuration: 50 ms"},
                ],
            )
            self.assertTrue(s_base["completeness"]["businessCompleted"])
            self.assertFalse(s_base["completeness"]["evidenceComplete"])
            self.assertFalse(s_base["completeness"]["runCompleted"])
            self.assertIsNone(s_base["counts"]["recordAttempts"])
            self.assertEqual(s_base["counts"]["successfulProcessedLogLines"], 7)

            # Tái hiện lỗi review: Improved 10 accepted nhưng OrdersReceived=9 và 7 distinct messageIds -> KHÔNG runCompleted!
            s_imp = _run_case(
                "improved",
                custom_logs=lambda reqs, uo: [
                    {"logStreamName": "si", "timestamp": 1000, "message": "START RequestId: ri1"},
                    *[
                        {"logStreamName": "si", "timestamp": 1010 + i,
                         "message": json.dumps({"orderId": o["orderId"], "requestId": "ri1", "messageId": f"mi-{i}", "outcome": "SUCCESS", "attempt": 1})}
                        for i, o in enumerate(uo, start=1)
                    ],
                    {"logStreamName": "si", "timestamp": 1100,
                     "message": json.dumps({"_aws": {"CloudWatchMetrics": []}, "OrdersReceived": 9, "OrdersProcessed": 7})},
                    {"logStreamName": "si", "timestamp": 1200, "message": "REPORT RequestId: ri1\tDuration: 50 ms"},
                ],
            )
            self.assertTrue(s_imp["completeness"]["businessCompleted"])
            self.assertFalse(s_imp["completeness"]["evidenceComplete"])
            self.assertFalse(s_imp["completeness"]["runCompleted"])

            # Improved có processingCount=2 và sai payloadFingerprint -> businessCompleted=False!
            def _corrupt(items):
                first = workload["uniqueOrders"][0]["orderId"]
                items[first]["processingCount"]["N"] = "2"
                items[first]["payloadFingerprint"]["S"] = "bad-fp"

            s_bad_biz = _run_case("improved", custom_logs=lambda reqs, uo: _make_complete_logs("improved", reqs, uo),
                                  corrupt_order_fn=_corrupt)
            self.assertFalse(s_bad_biz["completeness"]["businessCompleted"])
            self.assertFalse(s_bad_biz["completeness"]["runCompleted"])
            self.assertEqual(len(s_bad_biz["completeness"]["invalidProcessingCountOrders"]), 1)
            self.assertEqual(len(s_bad_biz["completeness"]["businessFieldMismatches"]), 1)

    def test_end_to_end_mock_baseline_vs_improved_and_strict_compare(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            run_id = "W401-20261223010000"
            workload = bench.generate_workload(run_id, 10, 0.3, seed=20261223)
            first_dup_seq = next(r["seq"] for r in workload["requests"] if r["isDuplicateInput"])
            names = infra.resource_names(infra.DEFAULT_PREFIX)
            ts = datetime(2026, 12, 23, 1, 0, 0, tzinfo=timezone.utc)
            cw_dps = {
                (names["api_fn"], "ConcurrentExecutions"): [{"Timestamp": ts, "Maximum": 2.0, "Unit": "Count"}],
                (names["api_fn"], "Invocations"): [{"Timestamp": ts, "Sum": 10.0, "Unit": "Count"}],
                (names["consumer_fn"], "ConcurrentExecutions"): [{"Timestamp": ts, "Maximum": 1.0, "Unit": "Count"}],
                (names["consumer_fn"], "Invocations"): [{"Timestamp": ts, "Sum": 1.0, "Unit": "Count"}],
            }

            def _run_variant(variant, fail_seq=None):
                out_dir = tmp_path / f"{variant}-{fail_seq or 'full'}"
                manifest_path = tmp_path / f"{variant}-{fail_seq or 'full'}.json"
                orders_items = {}
                msg_counter = [0]

                def fake_http(method, endpoint, path, payload, signed=True):
                    msg_counter[0] += 1
                    if fail_seq is not None and msg_counter[0] == fail_seq:
                        return {
                            "status": 503,
                            "body": {"message": "Service Unavailable"},
                            "requestIdHeader": f"apigw-req-{msg_counter[0]}",
                        }
                    oid = payload["orderId"]
                    if oid not in orders_items:
                        orders_items[oid] = _make_full_order_item(payload, processing_count=1)
                    elif variant == "baseline":
                        orders_items[oid]["processingCount"]["N"] = str(int(orders_items[oid]["processingCount"]["N"]) + 1)
                    return {"status": 202, "body": {"orderId": oid, "status": "ACCEPTED"}, "requestIdHeader": f"apigw-req-{msg_counter[0]}"}

                fake = _FakeCtx(variant, orders_items, [], manifest_path, mapping_state="Enabled", cw_datapoints=cw_dps)
                fake.ctx["http"] = fake_http
                clock = [1797987600.0]

                def tick():
                    clock[0] += 0.05
                    return clock[0]

                manifest = bench.run_benchmark(
                    _args("run", variant=variant, run_id=run_id, manifest=str(manifest_path), apply=True),
                    fake.ctx, sleep_fn=lambda _: None, clock_fn=tick,
                )
                logs = _make_complete_logs(variant, manifest["requests"], workload["uniqueOrders"])
                fake.ctx["logs"].filter_log_events = lambda **kw: {"events": logs}
                summary = bench.run_verify(
                    _args("verify", variant=variant, run_id=run_id, manifest=str(manifest_path), output_dir=str(out_dir)),
                    fake.ctx, sleep_fn=lambda _: None, clock_fn=tick,
                )
                self.assertTrue((out_dir / "cloudwatch_metrics.json").is_file())
                bench.run_cleanup(
                    _args("cleanup", variant=variant, run_id=run_id, manifest=str(manifest_path), apply=True),
                    fake.ctx, sleep_fn=lambda _: None,
                )
                self.assertEqual(fake.mapping_state, "Disabled")
                self.assertFalse(fake.purged)
                return summary, out_dir

            base_sum, base_dir = _run_variant("baseline")
            imp_partial, imp_partial_dir = _run_variant("improved", fail_seq=first_dup_seq)
            imp_full, imp_full_dir = _run_variant("improved")

            self.assertIsNone(base_sum["counts"]["recordAttempts"])
            self.assertEqual(base_sum["counts"]["successfulProcessedLogLines"], 10)
            self.assertEqual(imp_full["counts"]["recordAttempts"], 10)
            self.assertEqual(imp_partial["counts"]["failedRequests"], 1)
            with open(imp_partial_dir / "requests.csv", encoding="utf-8") as fh:
                self.assertTrue(any(r["httpStatus"] == "503" for r in csv.DictReader(fh)))

            # Compare khi 10/10 vs 9/10 -> KHÔNG eligible.
            cmp_partial = bench.run_compare(_args(
                "compare",
                baseline_summary=str(base_dir / "summary.json"),
                improved_summary=str(imp_partial_dir / "summary.json"),
                output_dir=str(tmp_path / "cmp-partial"),
            ))
            self.assertFalse(cmp_partial["improvementRatioEligible"])
            self.assertIn("improved_not_100pct_http_202", cmp_partial["ineligibleReasons"])
            self.assertIn("accepted_202_count_mismatch", cmp_partial["ineligibleReasons"])

            # Compare đầy đủ -> eligible = True, tách rõ intentionalArchitecturalDiffs.
            cmp_ok = bench.run_compare(_args(
                "compare",
                baseline_summary=str(base_dir / "summary.json"),
                improved_summary=str(imp_full_dir / "summary.json"),
                output_dir=str(tmp_path / "cmp-ok"),
            ))
            self.assertTrue(cmp_ok["improvementRatioEligible"])
            self.assertEqual(cmp_ok["duplicateSideEffectReductionPct"], 100.0)
            self.assertEqual(cmp_ok["unintendedConfigDiffs"], [])
            intent_vars = {d["variable"] for d in cmp_ok["intentionalArchitecturalDiffs"]}
            self.assertIn("stageThrottleBurst", intent_vars)
            self.assertIn("hasIdempotencyTable", intent_vars)

            # Tái hiện lỗi review: đổi rateRps=99, maxInFlight=20 -> BẮT BUỘC ineligible!
            tampered = json.loads((imp_full_dir / "summary.json").read_text(encoding="utf-8"))
            tampered["workload"]["rateRps"] = 99
            tampered["workload"]["maxInFlight"] = 20
            tampered_path = tmp_path / "imp_tampered.json"
            tampered_path.write_text(json.dumps(tampered), encoding="utf-8")
            cmp_t = bench.run_compare(_args(
                "compare",
                baseline_summary=str(base_dir / "summary.json"),
                improved_summary=str(tampered_path),
                output_dir=str(tmp_path / "cmp-tampered"),
            ))
            self.assertFalse(cmp_t["improvementRatioEligible"])
            self.assertIsNone(cmp_t["duplicateSideEffectReductionPct"])
            self.assertIn("workload_rate_rps_mismatch", cmp_t["ineligibleReasons"])
            self.assertIn("workload_max_in_flight_mismatch", cmp_t["ineligibleReasons"])

            # Bật retryOnThrottle=True -> không phải primary control benchmark -> ineligible.
            retry_sum = json.loads((imp_full_dir / "summary.json").read_text(encoding="utf-8"))
            retry_sum["workload"]["retryOnThrottle"] = True
            retry_path = tmp_path / "imp_retry.json"
            retry_path.write_text(json.dumps(retry_sum), encoding="utf-8")
            cmp_retry = bench.run_compare(_args(
                "compare",
                baseline_summary=str(base_dir / "summary.json"),
                improved_summary=str(retry_path),
                output_dir=str(tmp_path / "cmp-retry"),
            ))
            self.assertFalse(cmp_retry["improvementRatioEligible"])
            self.assertIn("client_retry_enabled_not_primary_control_benchmark", cmp_retry["ineligibleReasons"])

            # Lệch consumerMemoryMb (cấu hình dùng chung) -> ineligible.
            mem_sum = json.loads((imp_full_dir / "summary.json").read_text(encoding="utf-8"))
            mem_sum["configSnapshot"]["consumerMemoryMb"] = 512
            mem_path = tmp_path / "imp_mem.json"
            mem_path.write_text(json.dumps(mem_sum), encoding="utf-8")
            cmp_mem = bench.run_compare(_args(
                "compare",
                baseline_summary=str(base_dir / "summary.json"),
                improved_summary=str(mem_path),
                output_dir=str(tmp_path / "cmp-mem"),
            ))
            self.assertFalse(cmp_mem["improvementRatioEligible"])
            self.assertIn("unintended_aws_config_mismatch:consumerMemoryMb", cmp_mem["ineligibleReasons"])

            # Sai variant (hai file improved) -> phải báo lỗi.
            with self.assertRaisesRegex(RuntimeError, "Sai variant"):
                bench.run_compare(_args(
                    "compare",
                    baseline_summary=str(imp_full_dir / "summary.json"),
                    improved_summary=str(imp_full_dir / "summary.json"),
                    output_dir=str(tmp_path / "cmp-bad-var"),
                ))

            # Manifest verify lệch consumerCodeSha256 -> phải báo lỗi.
            bad_manifest = json.loads((tmp_path / "improved-full.json").read_text(encoding="utf-8"))
            bad_manifest["consumerCodeSha256"] = CON_SHA_BASE
            bad_m_path = tmp_path / "bad-manifest.json"
            bad_m_path.write_text(json.dumps(bad_manifest), encoding="utf-8")
            fake_bad = _FakeCtx("improved", {}, [], bad_m_path, mapping_state="Enabled")
            with self.assertRaisesRegex(RuntimeError, "consumerCodeSha256"):
                bench.run_verify(
                    _args("verify", variant="improved", run_id=run_id, manifest=str(bad_m_path), output_dir=str(tmp_path / "bad-v")),
                    fake_bad.ctx, sleep_fn=lambda _: None,
                )


if __name__ == "__main__":
    unittest.main()
