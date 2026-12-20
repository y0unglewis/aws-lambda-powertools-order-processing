import argparse
from datetime import datetime, timezone
import io
import json
import tempfile
import unittest
from unittest import mock
from contextlib import redirect_stdout
from pathlib import Path

from scripts import manage_cloudwatch_monitoring as mod

ACCOUNT = "507796976785"
REGION = "us-east-1"
GIT_SHA = "b6f47701234567890abcdef1234567890abcdef1"
FN_ARN = f"arn:aws:lambda:{REGION}:{ACCOUNT}:function:{mod.CONSUMER}"
QUEUE_URL = f"https://sqs.{REGION}.amazonaws.com/{ACCOUNT}/{mod.QUEUE_NAME}"
DLQ_URL = f"https://sqs.{REGION}.amazonaws.com/{ACCOUNT}/{mod.DLQ_NAME}"
QUEUE_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:{mod.QUEUE_NAME}"
DLQ_ARN = f"arn:aws:sqs:{REGION}:{ACCOUNT}:{mod.DLQ_NAME}"


def make_args(phase="preflight", apply=False, manifest=None, lookback_hours=24):
    return argparse.Namespace(
        account=ACCOUNT,
        region=REGION,
        git_sha=GIT_SHA,
        phase=phase,
        apply=apply,
        manifest=manifest or ".w3-08-monitoring-manifest.json",
        lookback_hours=lookback_hours,
    )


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
        cw_error_on=None,
        cw_error_code="AccessDeniedException",
        cw_error_target=None,
        dashboard_validation_messages=None,
        dashboard_validation_creates=True,
    ):
        self.dashboards = {}
        self.alarms = {}
        self.alarm_tags = {}
        self.mutations = []
        self.alarm_put_calls = []
        self.get_dashboard_calls = []
        self.metric_stat_calls = []
        self.cw_error_on = cw_error_on
        self.cw_error_code = cw_error_code
        self.cw_error_target = cw_error_target
        self.dashboard_validation_messages = list(dashboard_validation_messages or [])
        self.dashboard_validation_creates = dashboard_validation_creates
        self.metric_stats = {}

    def _maybe_error(self, op_name, target=None):
        if self.cw_error_on == op_name and (self.cw_error_target is None or self.cw_error_target == target):
            raise make_client_error(self.cw_error_code, f"{op_name} failed")

    def session(self):
        parent = self

        class FakeSTS:
            def get_caller_identity(self):
                return {"Account": ACCOUNT}

        class FakeLambda:
            def get_function_configuration(self, FunctionName):
                return {
                    "FunctionArn": FN_ARN,
                    "State": "Active",
                    "LastUpdateStatus": "Successful",
                    "Role": f"arn:aws:iam::{ACCOUNT}:role/LabRole",
                    "Runtime": "nodejs22.x",
                    "Timeout": 10,
                }

            def list_tags(self, Resource):
                return {"Tags": dict(mod.TAGS)}

            def get_paginator(self, name):
                return FakePaginator([{
                    "EventSourceMappings": [{
                        "UUID": "102e1ffb-a393-4298-a876-27c6c3d2f155",
                        "EventSourceArn": QUEUE_ARN,
                        "FunctionArn": FN_ARN,
                        "FunctionResponseTypes": ["ReportBatchItemFailures"],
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

        class FakeSQS:
            def get_queue_url(self, QueueName):
                return {"QueueUrl": QUEUE_URL if QueueName == mod.QUEUE_NAME else DLQ_URL}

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

        class FakeCW:
            def list_dashboards(self):
                parent._maybe_error("list_dashboards")
                return {
                    "DashboardEntries": [{"DashboardName": name} for name in parent.dashboards]
                }

            def get_dashboard(self, DashboardName):
                parent._maybe_error("get_dashboard")
                parent.get_dashboard_calls.append(DashboardName)
                if DashboardName not in parent.dashboards:
                    raise make_client_error("ResourceNotFound", "Dashboard not found")
                return {"DashboardName": DashboardName, "DashboardBody": parent.dashboards[DashboardName]}

            def put_dashboard(self, DashboardName, DashboardBody):
                parent._maybe_error("put_dashboard")
                parent.mutations.append(("put_dashboard", DashboardName))
                if not parent.dashboard_validation_messages or parent.dashboard_validation_creates:
                    parent.dashboards[DashboardName] = DashboardBody
                return {"DashboardValidationMessages": list(parent.dashboard_validation_messages)}

            def delete_dashboards(self, DashboardNames):
                parent._maybe_error("delete_dashboards")
                parent.mutations.append(("delete_dashboards", tuple(DashboardNames)))
                for name in DashboardNames:
                    parent.dashboards.pop(name, None)

            def describe_alarms(self, AlarmNames, AlarmTypes):
                parent._maybe_error("describe_alarms")
                found = [parent.alarms[name] for name in AlarmNames if name in parent.alarms]
                return {"MetricAlarms": found}

            def list_tags_for_resource(self, ResourceARN):
                parent._maybe_error("list_tags_for_resource")
                return {"Tags": parent.alarm_tags.get(ResourceARN, [])}

            def put_metric_alarm(self, Tags=None, **kwargs):
                name = kwargs["AlarmName"]
                parent._maybe_error("put_metric_alarm", target=name)
                is_update = name in parent.alarms
                if is_update and Tags is not None:
                    raise make_client_error("ValidationError", "Tags cannot be updated via PutMetricAlarm")
                arn = f"arn:aws:cloudwatch:{REGION}:{ACCOUNT}:alarm:{name}"
                parent.mutations.append(("put_metric_alarm", name))
                parent.alarm_put_calls.append((name, Tags is not None))
                parent.alarms[name] = {
                    **kwargs,
                    "AlarmArn": arn,
                    "StateValue": "OK",
                    "StateReason": "Threshold not breached",
                }
                if not is_update:
                    parent.alarm_tags[arn] = list(Tags or [])

            def delete_alarms(self, AlarmNames):
                parent._maybe_error("delete_alarms")
                parent.mutations.append(("delete_alarms", tuple(AlarmNames)))
                for name in AlarmNames:
                    alarm = parent.alarms.pop(name, None)
                    if alarm:
                        parent.alarm_tags.pop(alarm["AlarmArn"], None)

            def list_metrics(self, Namespace, Dimensions):
                parent._maybe_error("list_metrics")
                return {
                    "Metrics": [
                        {"Namespace": Namespace, "MetricName": name, "Dimensions": Dimensions}
                        for name in (*mod.COUNT_METRICS[:3], mod.DURATION_METRIC)
                    ]
                }

            def get_metric_statistics(self, Namespace, MetricName, Dimensions, StartTime, EndTime, Period, Statistics):
                parent._maybe_error("get_metric_statistics")
                parent.metric_stat_calls.append({
                    "Namespace": Namespace,
                    "MetricName": MetricName,
                    "StartTime": StartTime,
                    "EndTime": EndTime,
                    "Period": Period,
                    "Statistics": list(Statistics),
                })
                key = (Namespace, MetricName)
                configured = parent.metric_stats.get(key, [])
                if callable(configured):
                    return {"Datapoints": configured(StartTime, EndTime)}
                return {"Datapoints": configured}

        clients = {
            "sts": FakeSTS(),
            "lambda": FakeLambda(),
            "dynamodb": FakeDDB(),
            "sqs": FakeSQS(),
            "cloudwatch": FakeCW(),
        }

        class FakeSession:
            def client(self, service, config=None):
                return clients[service]

        return FakeSession()


class CloudWatchMonitoringTests(unittest.TestCase):
    def test_preflight_is_strictly_read_only_and_rejects_apply(self):
        aws = FakeAWS()
        with redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(RuntimeError, "chỉ đọc"):
                mod.inspect_base_resources(make_args("preflight", apply=True), session=aws.session())

        buf = io.StringIO()
        with redirect_stdout(buf):
            ctx = mod.inspect_base_resources(make_args("preflight", apply=False), session=aws.session())
            mod.run_preflight(make_args("preflight", apply=False), ctx)
        self.assertIn("W3-08 PREFLIGHT PASS", buf.getvalue())
        self.assertEqual(aws.mutations, [])

    def test_deploy_dry_run_makes_no_mutations_and_apply_is_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "manifest.json")
            aws = FakeAWS()

            dry_buf = io.StringIO()
            with redirect_stdout(dry_buf):
                args_dry = make_args("deploy", apply=False, manifest=manifest)
                ctx = mod.inspect_base_resources(args_dry, session=aws.session())
                mod.run_deploy(args_dry, ctx)
            self.assertIn("W3-08 DEPLOY DRY-RUN", dry_buf.getvalue())
            self.assertEqual(aws.mutations, [])
            self.assertFalse(Path(manifest).exists())

            apply_buf = io.StringIO()
            with redirect_stdout(apply_buf):
                args_apply = make_args("deploy", apply=True, manifest=manifest)
                ctx = mod.inspect_base_resources(args_apply, session=aws.session())
                mod.run_deploy(args_apply, ctx)
                mod.run_deploy(args_apply, ctx)
            self.assertIn("W3-08 DEPLOY PASS", apply_buf.getvalue())
            self.assertIn(mod.DASHBOARD_NAME, aws.dashboards)
            self.assertEqual(set(aws.alarms), {mod.DLQ_ALARM_NAME, mod.LAMBDA_ERRORS_ALARM_NAME})

            saved_text = Path(manifest).read_text(encoding="utf-8")
            self.assertNotIn("aws_secret_access_key", saved_text.lower())
            self.assertNotIn("sessiontoken", saved_text.lower())
            saved = json.loads(saved_text)
            self.assertEqual(saved["status"], "COMPLETE")
            self.assertEqual(saved["ownershipMarker"], mod.OWNERSHIP_MARKER)
            self.assertEqual(saved["dashboardName"], mod.DASHBOARD_NAME)
            self.assertEqual(saved["alarms"], [mod.DLQ_ALARM_NAME, mod.LAMBDA_ERRORS_ALARM_NAME])
            self.assertEqual(
                aws.alarm_put_calls,
                [
                    (mod.DLQ_ALARM_NAME, True),
                    (mod.LAMBDA_ERRORS_ALARM_NAME, True),
                    (mod.DLQ_ALARM_NAME, False),
                    (mod.LAMBDA_ERRORS_ALARM_NAME, False),
                ],
            )

    def test_dashboard_and_alarm_specs_have_no_hardcoded_tc14_or_forbidden_dims(self):
        body = mod.build_dashboard_body(REGION, ACCOUNT)
        mod.validate_dashboard_body(body, ACCOUNT, REGION)
        serialized = json.dumps(body)
        self.assertNotIn("338.1517300833347", serialized)
        self.assertNotIn("W307-20261220133509", serialized)
        for dim in mod.FORBIDDEN_DIMENSIONS:
            self.assertNotIn(f'"{dim}"', serialized)

        specs = mod.build_alarm_specs()
        self.assertEqual(len(specs), 2)
        for spec in specs:
            self.assertEqual(spec["Period"], 60)
            self.assertEqual(spec["EvaluationPeriods"], 1)
            self.assertEqual(spec["DatapointsToAlarm"], 1)
            self.assertEqual(spec["Threshold"], 1.0)
            self.assertEqual(spec["ComparisonOperator"], "GreaterThanOrEqualToThreshold")
            self.assertEqual(spec["TreatMissingData"], "notBreaching")
            self.assertIs(spec["ActionsEnabled"], False)
            self.assertEqual(spec["AlarmActions"], [])
            self.assertEqual(spec["OKActions"], [])
            self.assertEqual(spec["InsufficientDataActions"], [])

    def test_name_collision_without_ownership_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "manifest.json")
            mod.save_manifest(manifest, {
                "task": "W3-08",
                "status": "COMPLETE",
                "ownershipMarker": mod.OWNERSHIP_MARKER,
                "account": ACCOUNT,
                "region": REGION,
                "dashboardName": mod.DASHBOARD_NAME,
                "alarms": [mod.DLQ_ALARM_NAME, mod.LAMBDA_ERRORS_ALARM_NAME],
                "deployedResources": {
                    "dashboard": True,
                    "alarms": [mod.DLQ_ALARM_NAME, mod.LAMBDA_ERRORS_ALARM_NAME],
                },
            })
            aws_dash = FakeAWS()
            aws_dash.dashboards[mod.DASHBOARD_NAME] = json.dumps({"widgets": []})
            with redirect_stdout(io.StringIO()):
                for phase, apply in (("preflight", False), ("deploy", True), ("cleanup", True)):
                    args = make_args(phase, apply=apply, manifest=manifest)
                    ctx = mod.inspect_base_resources(args, session=aws_dash.session())
                    fn = {"preflight": mod.run_preflight, "deploy": mod.run_deploy, "cleanup": mod.run_cleanup}[phase]
                    with self.assertRaisesRegex(RuntimeError, "Va chạm tên Dashboard"):
                        fn(args, ctx)
            self.assertEqual(aws_dash.mutations, [])

            aws_alarm = FakeAWS()
            foreign_arn = f"arn:aws:cloudwatch:{REGION}:{ACCOUNT}:alarm:{mod.DLQ_ALARM_NAME}"
            aws_alarm.alarms[mod.DLQ_ALARM_NAME] = {"AlarmName": mod.DLQ_ALARM_NAME, "AlarmArn": foreign_arn}
            aws_alarm.alarm_tags[foreign_arn] = [{"Key": "Owner", "Value": "someone-else"}]
            with redirect_stdout(io.StringIO()):
                for phase, apply in (("preflight", False), ("deploy", True), ("cleanup", True)):
                    args = make_args(phase, apply=apply, manifest=manifest)
                    ctx = mod.inspect_base_resources(args, session=aws_alarm.session())
                    fn = {"preflight": mod.run_preflight, "deploy": mod.run_deploy, "cleanup": mod.run_cleanup}[phase]
                    with self.assertRaisesRegex(RuntimeError, "Va chạm tên Alarm"):
                        fn(args, ctx)
            self.assertEqual(aws_alarm.mutations, [])

    def test_verify_detects_misconfigurations_and_preserves_none_for_missing_datapoints(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "manifest.json")
            aws = FakeAWS()
            aws.metric_stats = {
                ("OrderProcessing", "OrdersReceived"): [{"Sum": 12.0}],
                ("OrderProcessing", "OrdersProcessed"): [{"Sum": 7.0}],
                ("OrderProcessing", "DuplicateOrders"): [{"Sum": 3.0}],
                ("OrderProcessing", "OrderErrors"): [{"Sum": 2.0}],
                ("OrderProcessing", "OrderRetries"): [{"Sum": 2.0}],
                ("OrderProcessing", "ProcessingDuration"): [{"SampleCount": 12.0, "Sum": 4057.82, "Average": 338.15}],
            }
            with redirect_stdout(io.StringIO()):
                d_args = make_args("deploy", apply=True, manifest=manifest)
                mod.run_deploy(d_args, mod.inspect_base_resources(d_args, session=aws.session()))

            buf = io.StringIO()
            with redirect_stdout(buf):
                v_args = make_args("verify", apply=False)
                mod.run_verify(
                    v_args,
                    mod.inspect_base_resources(v_args, session=aws.session()),
                    now_dt=datetime(2026, 12, 20, 14, 0, tzinfo=timezone.utc),
                )
            self.assertIn("W3-08 VERIFY PASS", buf.getvalue())
            self.assertIn('"OrderProcessing/OrderConflicts": null', buf.getvalue())

            # Kiểm tra phát hiện dimension bị cấm trong Dashboard.
            bad_body = mod.build_dashboard_body(REGION, ACCOUNT)
            bad_body["widgets"][1]["properties"]["metrics"][0] = [
                "OrderProcessing", "OrdersReceived", "service", "order-processing", "orderId", "ORD-1"
            ]
            aws.dashboards[mod.DASHBOARD_NAME] = json.dumps(bad_body)
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "dimension high-cardinality"):
                    mod.run_verify(v_args, mod.inspect_base_resources(v_args, session=aws.session()))

            # Khôi phục Dashboard hợp lệ và kiểm tra phát hiện sai cấu hình Alarm.
            aws.dashboards[mod.DASHBOARD_NAME] = json.dumps(mod.build_dashboard_body(REGION, ACCOUNT))
            aws.alarms[mod.DLQ_ALARM_NAME]["Threshold"] = 5.0
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "sai trường Threshold"):
                    mod.run_verify(v_args, mod.inspect_base_resources(v_args, session=aws.session()))

            aws.alarms[mod.DLQ_ALARM_NAME]["Threshold"] = 1.0
            aws.alarms[mod.DLQ_ALARM_NAME]["AlarmActions"] = ["arn:aws:sns:us-east-1:507796976785:bad"]
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "AlarmActions"):
                    mod.run_verify(v_args, mod.inspect_base_resources(v_args, session=aws.session()))

            aws.alarms[mod.DLQ_ALARM_NAME]["AlarmActions"] = []
            aws.alarms[mod.DLQ_ALARM_NAME]["TreatMissingData"] = "breaching"
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "sai trường TreatMissingData"):
                    mod.run_verify(v_args, mod.inspect_base_resources(v_args, session=aws.session()))

    def test_distinguishes_access_denied_from_other_api_errors(self):
        aws_denied = FakeAWS(cw_error_on="put_dashboard", cw_error_code="AccessDeniedException")
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "manifest.json")
            buf = io.StringIO()
            with redirect_stdout(buf):
                args = make_args("deploy", apply=True, manifest=manifest)
                ctx = mod.inspect_base_resources(args, session=aws_denied.session())
                with self.assertRaises(mod.MonitoringAccessDeniedError):
                    mod.run_deploy(args, ctx)
            self.assertIn("W3-08 BLOCKED (Learner Lab)", buf.getvalue())

            aws_other = FakeAWS(cw_error_on="put_dashboard", cw_error_code="InvalidParameterValue")
            with redirect_stdout(io.StringIO()):
                ctx2 = mod.inspect_base_resources(args, session=aws_other.session())
                with self.assertRaises(RuntimeError) as cm:
                    mod.run_deploy(args, ctx2)
            self.assertNotIsInstance(cm.exception, mod.MonitoringAccessDeniedError)
            self.assertIn("Lỗi AWS API hoặc cấu hình", str(cm.exception))

    def test_cleanup_requires_apply_and_deletes_only_monitoring_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "manifest.json")
            aws = FakeAWS()
            with redirect_stdout(io.StringIO()):
                d_args = make_args("deploy", apply=True, manifest=manifest)
                mod.run_deploy(d_args, mod.inspect_base_resources(d_args, session=aws.session()))

            aws.mutations.clear()
            dry_buf = io.StringIO()
            with redirect_stdout(dry_buf):
                c_dry = make_args("cleanup", apply=False, manifest=manifest)
                mod.run_cleanup(c_dry, mod.inspect_base_resources(c_dry, session=aws.session()))
            self.assertIn("W3-08 CLEANUP DRY-RUN", dry_buf.getvalue())
            self.assertEqual(aws.mutations, [])

            apply_buf = io.StringIO()
            with redirect_stdout(apply_buf):
                c_apply = make_args("cleanup", apply=True, manifest=manifest)
                mod.run_cleanup(c_apply, mod.inspect_base_resources(c_apply, session=aws.session()))
            self.assertIn("W3-08 CLEANUP PASS", apply_buf.getvalue())
            self.assertEqual(
                aws.mutations,
                [
                    ("delete_dashboards", (mod.DASHBOARD_NAME,)),
                    ("delete_alarms", (mod.DLQ_ALARM_NAME, mod.LAMBDA_ERRORS_ALARM_NAME)),
                ],
            )
            self.assertEqual(aws.dashboards, {})
            self.assertEqual(aws.alarms, {})

    def test_partial_deploy_persists_manifest_and_cleanup_removes_only_created_resources(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Lỗi ngay ở put_dashboard khi chưa tạo tài nguyên nào -> không ghi manifest rỗng.
            empty_manifest = str(Path(tmp) / "empty-manifest.json")
            aws_empty = FakeAWS(cw_error_on="put_dashboard", cw_error_code="AccessDeniedException")
            with redirect_stdout(io.StringIO()):
                args_empty = make_args("deploy", apply=True, manifest=empty_manifest)
                with self.assertRaises(mod.MonitoringAccessDeniedError):
                    mod.run_deploy(args_empty, mod.inspect_base_resources(args_empty, session=aws_empty.session()))
            self.assertFalse(Path(empty_manifest).exists())

            # Trường hợp 1: Dashboard tạo xong, Alarm 1 lỗi AccessDeniedException.
            m1 = str(Path(tmp) / "partial-1.json")
            aws1 = FakeAWS(
                cw_error_on="put_metric_alarm",
                cw_error_code="AccessDeniedException",
                cw_error_target=mod.DLQ_ALARM_NAME,
            )
            buf1 = io.StringIO()
            with redirect_stdout(buf1):
                args1 = make_args("deploy", apply=True, manifest=m1)
                with self.assertRaises(mod.MonitoringAccessDeniedError):
                    mod.run_deploy(args1, mod.inspect_base_resources(args1, session=aws1.session()))
            self.assertIn("W3-08 PARTIAL DEPLOY", buf1.getvalue())
            saved1 = json.loads(Path(m1).read_text(encoding="utf-8"))
            self.assertEqual(saved1["status"], "PARTIAL")
            self.assertEqual(saved1["failedStep"], f"alarm:{mod.DLQ_ALARM_NAME}")
            self.assertEqual(saved1["deployedResources"], {"dashboard": True, "alarms": []})

            aws1.cw_error_on = None
            aws1.mutations.clear()
            with redirect_stdout(io.StringIO()):
                c1 = make_args("cleanup", apply=True, manifest=m1)
                mod.run_cleanup(c1, mod.inspect_base_resources(c1, session=aws1.session()))
            self.assertEqual(aws1.mutations, [("delete_dashboards", (mod.DASHBOARD_NAME,))])
            self.assertEqual(aws1.dashboards, {})
            self.assertEqual(aws1.alarms, {})
            self.assertEqual(json.loads(Path(m1).read_text(encoding="utf-8"))["status"], "CLEANED")

            # Chạy cleanup lần hai trên manifest CLEANED phải idempotent (0 mutation).
            aws1.mutations.clear()
            with redirect_stdout(io.StringIO()):
                mod.run_cleanup(c1, mod.inspect_base_resources(c1, session=aws1.session()))
            self.assertEqual(aws1.mutations, [])

            # Trường hợp 2: Dashboard + Alarm 1 tạo xong, Alarm 2 lỗi API.
            m2 = str(Path(tmp) / "partial-2.json")
            aws2 = FakeAWS(
                cw_error_on="put_metric_alarm",
                cw_error_code="ServiceUnavailable",
                cw_error_target=mod.LAMBDA_ERRORS_ALARM_NAME,
            )
            with redirect_stdout(io.StringIO()):
                args2 = make_args("deploy", apply=True, manifest=m2)
                with self.assertRaisesRegex(RuntimeError, "Lỗi AWS API hoặc cấu hình"):
                    mod.run_deploy(args2, mod.inspect_base_resources(args2, session=aws2.session()))
            saved2 = json.loads(Path(m2).read_text(encoding="utf-8"))
            self.assertEqual(saved2["status"], "PARTIAL")
            self.assertEqual(saved2["failedStep"], f"alarm:{mod.LAMBDA_ERRORS_ALARM_NAME}")
            self.assertEqual(
                saved2["deployedResources"],
                {"dashboard": True, "alarms": [mod.DLQ_ALARM_NAME]},
            )

            aws2.cw_error_on = None
            aws2.mutations.clear()
            with redirect_stdout(io.StringIO()):
                c2 = make_args("cleanup", apply=True, manifest=m2)
                mod.run_cleanup(c2, mod.inspect_base_resources(c2, session=aws2.session()))
            self.assertEqual(
                aws2.mutations,
                [
                    ("delete_dashboards", (mod.DASHBOARD_NAME,)),
                    ("delete_alarms", (mod.DLQ_ALARM_NAME,)),
                ],
            )
            self.assertEqual(aws2.dashboards, {})
            self.assertEqual(aws2.alarms, {})

    def test_partial_deploy_can_resume_idempotently_with_deploy_apply(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "resume.json")
            aws = FakeAWS(
                cw_error_on="put_metric_alarm",
                cw_error_code="InternalServiceError",
                cw_error_target=mod.LAMBDA_ERRORS_ALARM_NAME,
            )
            d_args = make_args("deploy", apply=True, manifest=manifest)
            with redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(RuntimeError, "Lỗi AWS API hoặc cấu hình"):
                    mod.run_deploy(d_args, mod.inspect_base_resources(d_args, session=aws.session()))
            self.assertEqual(json.loads(Path(manifest).read_text(encoding="utf-8"))["status"], "PARTIAL")

            aws.cw_error_on = None
            aws.cw_error_target = None
            aws.alarm_put_calls.clear()
            with redirect_stdout(io.StringIO()):
                mod.run_deploy(d_args, mod.inspect_base_resources(d_args, session=aws.session()))
            self.assertEqual(json.loads(Path(manifest).read_text(encoding="utf-8"))["status"], "COMPLETE")
            self.assertEqual(
                aws.alarm_put_calls,
                [
                    (mod.DLQ_ALARM_NAME, False),
                    (mod.LAMBDA_ERRORS_ALARM_NAME, True),
                ],
            )
            with redirect_stdout(io.StringIO()):
                v_args = make_args("verify", apply=False)
                mod.run_verify(v_args, mod.inspect_base_resources(v_args, session=aws.session()))

    def test_partial_deploy_cleanup_refuses_when_foreign_collision_exists(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = str(Path(tmp) / "collision.json")
            aws = FakeAWS(
                cw_error_on="put_metric_alarm",
                cw_error_code="ServiceUnavailable",
                cw_error_target=mod.LAMBDA_ERRORS_ALARM_NAME,
            )
            d_args = make_args("deploy", apply=True, manifest=manifest)
            with redirect_stdout(io.StringIO()):
                with self.assertRaises(RuntimeError):
                    mod.run_deploy(d_args, mod.inspect_base_resources(d_args, session=aws.session()))

            foreign_arn = f"arn:aws:cloudwatch:{REGION}:{ACCOUNT}:alarm:{mod.LAMBDA_ERRORS_ALARM_NAME}"
            aws.alarms[mod.LAMBDA_ERRORS_ALARM_NAME] = {
                "AlarmName": mod.LAMBDA_ERRORS_ALARM_NAME,
                "AlarmArn": foreign_arn,
            }
            aws.alarm_tags[foreign_arn] = [{"Key": "Owner", "Value": "foreign"}]
            aws.mutations.clear()
            with redirect_stdout(io.StringIO()):
                c_args = make_args("cleanup", apply=True, manifest=manifest)
                with self.assertRaisesRegex(RuntimeError, "Va chạm tên Alarm"):
                    mod.run_cleanup(c_args, mod.inspect_base_resources(c_args, session=aws.session()))
            self.assertEqual(aws.mutations, [])
            self.assertIn(mod.DASHBOARD_NAME, aws.dashboards)
            self.assertIn(mod.DLQ_ALARM_NAME, aws.alarms)

    def test_dashboard_ownership_rejects_account_prefix_or_wrong_region_and_period(self):
        body = mod.build_dashboard_body(REGION, ACCOUNT)
        self.assertTrue(mod.dashboard_has_ownership(body, ACCOUNT, REGION))

        spoofed_account = json.loads(json.dumps(body))
        spoofed_account["widgets"][0]["properties"]["markdown"] = (
            spoofed_account["widgets"][0]["properties"]["markdown"].replace(
                f"- Account: {ACCOUNT}", f"- Account: {ACCOUNT}9"
            )
        )
        self.assertFalse(mod.dashboard_has_ownership(spoofed_account, ACCOUNT, REGION))

        wrong_md_region = json.loads(json.dumps(body))
        wrong_md_region["widgets"][0]["properties"]["markdown"] = (
            wrong_md_region["widgets"][0]["properties"]["markdown"].replace(
                f"- Region: {REGION}", "- Region: us-west-2"
            )
        )
        self.assertFalse(mod.dashboard_has_ownership(wrong_md_region, ACCOUNT, REGION))

        wrong_widget_region = json.loads(json.dumps(body))
        wrong_widget_region["widgets"][1]["properties"]["region"] = "us-west-2"
        with self.assertRaisesRegex(RuntimeError, "sai region"):
            mod.validate_dashboard_body(wrong_widget_region, ACCOUNT, REGION)

        wrong_period = json.loads(json.dumps(body))
        wrong_period["widgets"][1]["properties"]["period"] = 300
        with self.assertRaisesRegex(RuntimeError, "sai period"):
            mod.validate_dashboard_body(wrong_period, ACCOUNT, REGION)

    def test_get_metric_statistics_aligns_utc_minutes_chunks_1440_dedups_and_keeps_none(self):
        aws = FakeAWS()
        end_dt = datetime(2026, 12, 20, 14, 5, 37, 123456, tzinfo=timezone.utc)
        start_dt = end_dt - mod.timedelta(hours=50)
        boundary_1 = datetime(2026, 12, 19, 12, 5, 0, tzinfo=timezone.utc)
        point_early = datetime(2026, 12, 18, 12, 10, 0, tzinfo=timezone.utc)
        point_late = datetime(2026, 12, 20, 14, 0, 0, tzinfo=timezone.utc)

        def sum_points(chunk_start, chunk_end):
            rows = []
            if chunk_start <= point_early < chunk_end:
                rows.append({"Timestamp": point_early, "Sum": 4.0})
            if chunk_start <= boundary_1 <= chunk_end:
                rows.append({"Timestamp": boundary_1, "Sum": 7.0})
            if chunk_start <= point_late < chunk_end:
                rows.append({"Timestamp": point_late, "Sum": 5.0})
            return rows

        def max_points(chunk_start, chunk_end):
            rows = []
            if chunk_start <= point_early < chunk_end:
                rows.append({"Timestamp": point_early, "Maximum": 2.0})
            if chunk_start <= boundary_1 <= chunk_end:
                rows.append({"Timestamp": boundary_1, "Maximum": 9.0})
            if chunk_start <= point_late < chunk_end:
                rows.append({"Timestamp": point_late, "Maximum": 3.0})
            return rows

        def avg_points(chunk_start, chunk_end):
            rows = []
            if chunk_start <= point_early < chunk_end:
                rows.append({"Timestamp": point_early, "SampleCount": 2.0, "Sum": 200.0, "Average": 100.0})
            if chunk_start <= boundary_1 <= chunk_end:
                rows.append({"Timestamp": boundary_1, "SampleCount": 3.0, "Sum": 900.0, "Average": 300.0})
            if chunk_start <= point_late < chunk_end:
                rows.append({"Timestamp": point_late, "SampleCount": 5.0, "Sum": 1000.0, "Average": 200.0})
            return rows

        aws.metric_stats = {
            ("OrderProcessing", "OrdersReceived"): sum_points,
            ("AWS/SQS", "ApproximateNumberOfMessagesVisible"): max_points,
            ("OrderProcessing", "ProcessingDuration"): avg_points,
            ("OrderProcessing", "OrderConflicts"): [],
        }

        cw = aws.session().client("cloudwatch")
        custom_dims = [{"Name": "service", "Value": mod.METRICS_SERVICE_NAME}]
        res_sum = mod.query_historical_stats(cw, "OrderProcessing", "OrdersReceived", custom_dims, "Sum", start_dt, end_dt)
        self.assertEqual(res_sum, {"datapoints": 3, "Sum": 16.0})

        sum_calls = [c for c in aws.metric_stat_calls if c["MetricName"] == "OrdersReceived"]
        self.assertEqual(len(sum_calls), 3)
        durations = []
        for call in sum_calls:
            self.assertEqual(call["Period"], 60)
            self.assertEqual(call["StartTime"].tzinfo, timezone.utc)
            self.assertEqual(call["EndTime"].tzinfo, timezone.utc)
            self.assertEqual(call["StartTime"].second, 0)
            self.assertEqual(call["StartTime"].microsecond, 0)
            self.assertEqual(call["EndTime"].second, 0)
            self.assertEqual(call["EndTime"].microsecond, 0)
            minutes = int((call["EndTime"] - call["StartTime"]).total_seconds() // 60)
            self.assertLessEqual(minutes, 1440)
            durations.append(minutes)
        self.assertEqual(durations, [1440, 1440, 121])

        res_max = mod.query_historical_stats(
            cw, "AWS/SQS", "ApproximateNumberOfMessagesVisible",
            [{"Name": "QueueName", "Value": mod.DLQ_NAME}], "Maximum", start_dt, end_dt,
        )
        self.assertEqual(res_max, {"datapoints": 3, "Maximum": 9.0})

        res_avg = mod.query_historical_stats(cw, "OrderProcessing", "ProcessingDuration", custom_dims, "Average", start_dt, end_dt)
        self.assertEqual(res_avg, {"datapoints": 3, "SampleCount": 10.0, "Average": 210.0})

        res_none = mod.query_historical_stats(cw, "OrderProcessing", "OrderConflicts", custom_dims, "Sum", start_dt, end_dt)
        self.assertIsNone(res_none)

    def test_put_dashboard_validation_warnings_verifies_live_and_persists_partial_manifest(self):
        warnings = [{"DataPath": "/widgets/0", "Message": "Minor dashboard warning"}]
        with tempfile.TemporaryDirectory() as tmp:
            # Trường hợp 1: PutDashboard trả warning nhưng AWS đã tạo Dashboard thực tế.
            m1 = str(Path(tmp) / "warn-created.json")
            aws1 = FakeAWS(dashboard_validation_messages=warnings, dashboard_validation_creates=True)
            buf1 = io.StringIO()
            with redirect_stdout(buf1):
                d1 = make_args("deploy", apply=True, manifest=m1)
                with self.assertRaisesRegex(RuntimeError, "dashboardExists=True"):
                    mod.run_deploy(d1, mod.inspect_base_resources(d1, session=aws1.session()))
            self.assertGreaterEqual(len(aws1.get_dashboard_calls), 2)
            self.assertIn("W3-08 PARTIAL DEPLOY", buf1.getvalue())
            saved1 = json.loads(Path(m1).read_text(encoding="utf-8"))
            self.assertEqual(saved1["status"], "PARTIAL")
            self.assertEqual(saved1["errorType"], "DashboardValidationWarning")
            self.assertEqual(saved1["validationMessages"], warnings)
            self.assertEqual(saved1["deployedResources"], {"dashboard": True, "alarms": []})

            aws1.mutations.clear()
            with redirect_stdout(io.StringIO()):
                c1 = make_args("cleanup", apply=True, manifest=m1)
                mod.run_cleanup(c1, mod.inspect_base_resources(c1, session=aws1.session()))
            self.assertEqual(aws1.mutations, [("delete_dashboards", (mod.DASHBOARD_NAME,))])
            self.assertEqual(aws1.dashboards, {})
            self.assertEqual(json.loads(Path(m1).read_text(encoding="utf-8"))["status"], "CLEANED")

            # Trường hợp 2: PutDashboard trả warning và Dashboard không tồn tại thực tế.
            m2 = str(Path(tmp) / "warn-not-created.json")
            aws2 = FakeAWS(dashboard_validation_messages=warnings, dashboard_validation_creates=False)
            with redirect_stdout(io.StringIO()):
                d2 = make_args("deploy", apply=True, manifest=m2)
                with self.assertRaisesRegex(RuntimeError, "dashboardExists=False"):
                    mod.run_deploy(d2, mod.inspect_base_resources(d2, session=aws2.session()))
            self.assertFalse(Path(m2).exists())

    def test_save_manifest_is_atomic_and_leaves_no_temp_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            mod.save_manifest(str(path), {"version": 1})
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"version": 1})
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

            with mock.patch("scripts.manage_cloudwatch_monitoring.os.replace", side_effect=OSError("disk error")):
                with self.assertRaisesRegex(OSError, "disk error"):
                    mod.save_manifest(str(path), {"version": 2})

            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"version": 1})
            self.assertEqual(list(Path(tmp).glob("*.tmp")), [])

    def test_cleanup_handles_interrupted_in_progress_manifest_safely(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Khớp hoàn toàn với tài nguyên thực tế có ownership W3-08 -> cleanup thành công.
            m_ok = str(Path(tmp) / "in-progress-ok.json")
            aws_ok = FakeAWS()
            aws_ok.dashboards[mod.DASHBOARD_NAME] = json.dumps(mod.build_dashboard_body(REGION, ACCOUNT))
            mod.save_manifest(
                m_ok,
                mod.build_manifest(make_args("deploy", apply=True, manifest=m_ok), "IN_PROGRESS", True, []),
            )
            buf = io.StringIO()
            with redirect_stdout(buf):
                c_ok = make_args("cleanup", apply=True, manifest=m_ok)
                mod.run_cleanup(c_ok, mod.inspect_base_resources(c_ok, session=aws_ok.session()))
            self.assertIn("IN_PROGRESS", buf.getvalue())
            self.assertEqual(aws_ok.mutations, [("delete_dashboards", (mod.DASHBOARD_NAME,))])
            self.assertEqual(json.loads(Path(m_ok).read_text(encoding="utf-8"))["status"], "CLEANED")

            # Lệch thực tế (Alarm 1 tồn tại nhưng chưa kịp ghi vào manifest IN_PROGRESS) -> dừng, 0 mutation.
            m_drift = str(Path(tmp) / "in-progress-drift.json")
            aws_drift = FakeAWS()
            aws_drift.dashboards[mod.DASHBOARD_NAME] = json.dumps(mod.build_dashboard_body(REGION, ACCOUNT))
            dlq_spec = mod.build_alarm_specs()[0]
            dlq_arn = f"arn:aws:cloudwatch:{REGION}:{ACCOUNT}:alarm:{mod.DLQ_ALARM_NAME}"
            aws_drift.alarms[mod.DLQ_ALARM_NAME] = {**dlq_spec, "AlarmArn": dlq_arn}
            aws_drift.alarm_tags[dlq_arn] = [{"Key": k, "Value": v} for k, v in mod.ALARM_TAGS.items()]
            mod.save_manifest(
                m_drift,
                mod.build_manifest(make_args("deploy", apply=True, manifest=m_drift), "IN_PROGRESS", True, []),
            )
            with redirect_stdout(io.StringIO()):
                c_drift = make_args("cleanup", apply=True, manifest=m_drift)
                with self.assertRaisesRegex(RuntimeError, "Recovery:"):
                    mod.run_cleanup(c_drift, mod.inspect_base_resources(c_drift, session=aws_drift.session()))
            self.assertEqual(aws_drift.mutations, [])
            self.assertIn(mod.DASHBOARD_NAME, aws_drift.dashboards)
            self.assertIn(mod.DLQ_ALARM_NAME, aws_drift.alarms)

    def test_cleanup_stops_on_inconsistent_manifest_and_never_deletes_outside_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            def seed_all(aws):
                aws.dashboards[mod.DASHBOARD_NAME] = json.dumps(mod.build_dashboard_body(REGION, ACCOUNT))
                for spec in mod.build_alarm_specs():
                    name = spec["AlarmName"]
                    arn = f"arn:aws:cloudwatch:{REGION}:{ACCOUNT}:alarm:{name}"
                    aws.alarms[name] = {**spec, "AlarmArn": arn}
                    aws.alarm_tags[arn] = [{"Key": k, "Value": v} for k, v in mod.ALARM_TAGS.items()]

            # 1. PARTIAL chỉ ghi [DLQ], nhưng AWS có thêm LAMBDA_ERRORS_ALARM_NAME.
            m1 = str(Path(tmp) / "untracked-alarm.json")
            aws1 = FakeAWS()
            seed_all(aws1)
            mod.save_manifest(
                m1,
                mod.build_manifest(make_args("deploy", apply=True, manifest=m1), "PARTIAL", True, [mod.DLQ_ALARM_NAME]),
            )
            with redirect_stdout(io.StringIO()):
                c1 = make_args("cleanup", apply=True, manifest=m1)
                with self.assertRaisesRegex(RuntimeError, "không nhất quán.*Recovery:"):
                    mod.run_cleanup(c1, mod.inspect_base_resources(c1, session=aws1.session()))
            self.assertEqual(aws1.mutations, [])

            # 2. COMPLETE nhưng thực tế mất DLQ alarm.
            m2 = str(Path(tmp) / "missing-alarm.json")
            aws2 = FakeAWS()
            seed_all(aws2)
            aws2.alarms.pop(mod.DLQ_ALARM_NAME)
            mod.save_manifest(
                m2,
                mod.build_manifest(
                    make_args("deploy", apply=True, manifest=m2),
                    "COMPLETE",
                    True,
                    [mod.DLQ_ALARM_NAME, mod.LAMBDA_ERRORS_ALARM_NAME],
                ),
            )
            with redirect_stdout(io.StringIO()):
                c2 = make_args("cleanup", apply=True, manifest=m2)
                with self.assertRaisesRegex(RuntimeError, "không nhất quán.*Recovery:"):
                    mod.run_cleanup(c2, mod.inspect_base_resources(c2, session=aws2.session()))
            self.assertEqual(aws2.mutations, [])

            # 3. CLEANED nhưng thực tế vẫn còn Dashboard.
            m3 = str(Path(tmp) / "cleaned-with-live-dashboard.json")
            aws3 = FakeAWS()
            aws3.dashboards[mod.DASHBOARD_NAME] = json.dumps(mod.build_dashboard_body(REGION, ACCOUNT))
            mod.save_manifest(m3, mod.build_manifest(make_args("deploy", apply=True, manifest=m3), "CLEANED", False, []))
            with redirect_stdout(io.StringIO()):
                c3 = make_args("cleanup", apply=True, manifest=m3)
                with self.assertRaisesRegex(RuntimeError, "không nhất quán.*Recovery:"):
                    mod.run_cleanup(c3, mod.inspect_base_resources(c3, session=aws3.session()))
            self.assertEqual(aws3.mutations, [])

            # 4. Cleanup lỗi giữa chừng (xóa Dashboard xong, xóa Alarms lỗi) -> lưu PARTIAL -> chạy lại về CLEANED.
            m4 = str(Path(tmp) / "partial-cleanup.json")
            aws4 = FakeAWS(cw_error_on="delete_alarms", cw_error_code="ServiceUnavailable")
            seed_all(aws4)
            mod.save_manifest(
                m4,
                mod.build_manifest(
                    make_args("deploy", apply=True, manifest=m4),
                    "COMPLETE",
                    True,
                    [mod.DLQ_ALARM_NAME, mod.LAMBDA_ERRORS_ALARM_NAME],
                ),
            )
            with redirect_stdout(io.StringIO()):
                c4 = make_args("cleanup", apply=True, manifest=m4)
                with self.assertRaisesRegex(RuntimeError, "Lỗi AWS API hoặc cấu hình"):
                    mod.run_cleanup(c4, mod.inspect_base_resources(c4, session=aws4.session()))
            saved4 = json.loads(Path(m4).read_text(encoding="utf-8"))
            self.assertEqual(saved4["status"], "PARTIAL")
            self.assertEqual(
                saved4["deployedResources"],
                {"dashboard": False, "alarms": [mod.DLQ_ALARM_NAME, mod.LAMBDA_ERRORS_ALARM_NAME]},
            )

            aws4.cw_error_on = None
            aws4.mutations.clear()
            with redirect_stdout(io.StringIO()):
                mod.run_cleanup(c4, mod.inspect_base_resources(c4, session=aws4.session()))
            self.assertEqual(
                aws4.mutations,
                [("delete_alarms", (mod.DLQ_ALARM_NAME, mod.LAMBDA_ERRORS_ALARM_NAME))],
            )
            self.assertEqual(json.loads(Path(m4).read_text(encoding="utf-8"))["status"], "CLEANED")


if __name__ == "__main__":
    unittest.main()
