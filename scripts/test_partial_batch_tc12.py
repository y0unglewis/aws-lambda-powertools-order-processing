"""TC12 trên Learner Lab: kiểm thử Partial Batch Failure (ReportBatchItemFailures).

Mặc định chạy PREFLIGHT chỉ đọc, không gửi message. Chỉ gửi batch hỗn hợp gồm
2 đơn hợp lệ (OK1, OK2) và 1 đơn lỗi persistent (FAULT) khi truyền cờ --apply.
Không deploy, không tự đổi cấu hình Lambda/Event Source Mapping, không purge queue.
Nếu AWS chia nhỏ các record sang nhiều Lambda invocation khác nhau, script dừng
và không kết luận TC12 PASS.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time

try:
    import boto3
    from botocore.config import Config
except ImportError:  # Cho phép chạy unit/regression test mock cục bộ khi không cài boto3.
    boto3 = None
    Config = None

PREFIX = "lambda-powertools-baseline"
CONSUMER = PREFIX + "-consumer"
TABLE = PREFIX + "-orders"
IDEMPOTENCY_TABLE = "lambda-powertools-improved-idempotency"
TAGS = {"Project": "lambda-powertools-order-processing", "Owner": "y0unglewis"}


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def is_exact_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def parse_log(raw):
    # Hỗ trợ JSON Logger thuần và JSON bọc bởi Lambda runtime.
    for candidate in (raw.strip(), raw.split("\t", 3)[-1].strip()):
        try:
            data = json.loads(candidate)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        if "outcome" in data:
            return data
        nested = data.get("message")
        if isinstance(nested, str):
            try:
                nested = json.loads(nested)
            except ValueError:
                continue
        if isinstance(nested, dict) and "outcome" in nested:
            return nested
    return None


def queue_counts(sqs, url):
    names = [
        "ApproximateNumberOfMessages",
        "ApproximateNumberOfMessagesNotVisible",
        "ApproximateNumberOfMessagesDelayed",
    ]
    attrs = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=names)["Attributes"]
    return {name: int(attrs[name]) for name in names}


def owned(tags):
    return all(tags.get(key) == value for key, value in TAGS.items())


def target_order_ids(run_id):
    return {
        "ok1": f"{run_id}-OK1",
        "fault": f"{run_id}-FAULT",
        "ok2": f"{run_id}-OK2",
    }


def read_order(ddb, order_id):
    return ddb.get_item(TableName=TABLE, Key={"orderId": {"S": order_id}},
                        ConsistentRead=True).get("Item")


def peek_single_dlq_message(sqs, dlq_url, expected_order_id, expected_message_id, sleep_fn=time.sleep):
    # Dùng ở cuối TC12 để xác minh message lỗi trong DLQ; ReceiveMessage với
    # VisibilityTimeout=0 không xóa/ẩn message nhưng vẫn làm tăng ApproximateReceiveCount.
    for _ in range(5):
        resp = sqs.receive_message(
            QueueUrl=dlq_url,
            MaxNumberOfMessages=1,
            VisibilityTimeout=0,
            WaitTimeSeconds=2,
            AttributeNames=["ApproximateReceiveCount", "SentTimestamp"],
        )
        messages = resp.get("Messages", [])
        if not messages:
            sleep_fn(2)
            continue
        msg = messages[0]
        try:
            body = json.loads(msg["Body"])
        except ValueError as exc:
            raise RuntimeError("Message trong DLQ không phải JSON hợp lệ") from exc
        require(body.get("orderId") == expected_order_id,
                f"Message trong DLQ không khớp orderId lỗi mục tiêu: {body.get('orderId')}")
        require(msg["MessageId"] == expected_message_id,
                f"MessageId trong DLQ ({msg['MessageId']}) không khớp message lỗi đã gửi ({expected_message_id})")
        return msg, body
    raise RuntimeError("Không đọc được message trong DLQ để xác minh TC12")


def verify_same_invocation(seen_rows, orders):
    """Chứng minh cả 3 record của batch hỗn hợp chạy trong cùng một Lambda invocation.

    Trả về (shared_request_id, batch_size) khi đã có đủ bằng chứng ở attempt=1.
    Trả về None nếu chưa đủ dữ liệu log cho cả 3 record.
    Ném RuntimeError ngay lập tức nếu phát hiện batch bị chia tách sang nhiều
    invocation khác nhau hoặc batchSize < 3.
    """
    first_attempt_by_order = {}
    for _, row in seen_rows:
        oid = row["orderId"]
        if oid not in (orders["ok1"], orders["fault"], orders["ok2"]):
            continue
        if row["attempt"] != 1:
            continue
        expected_outcome = "FAILED" if oid == orders["fault"] else "SUCCESS"
        if row["outcome"] != expected_outcome:
            continue
        req_id = row.get("requestId")
        bsize = row.get("batchSize")
        require(isinstance(req_id, str) and bool(req_id.strip()),
                f"Thiếu requestId trong log của {oid}; không thể chứng minh cùng Lambda invocation")
        require(is_exact_int(bsize) and bsize >= 1,
                f"Thiếu batchSize hợp lệ trong log của {oid}: {bsize}")
        require(bsize >= 3,
                f"TC12 CHƯA ĐẠT (BATCH BỊ CHIA TÁCH): {oid} chạy với batchSize={bsize} < 3; không kết luận PASS")
        prev = first_attempt_by_order.get(oid)
        if prev is not None:
            require(prev == (req_id, bsize),
                    f"TC12 lỗi: {oid} xuất hiện nhiều invocation khác nhau ở attempt 1 ({prev} vs {(req_id, bsize)})")
        first_attempt_by_order[oid] = (req_id, bsize)

    if len(first_attempt_by_order) < 3:
        # Phát hiện sớm nếu 2 record đã có nhưng khác requestId.
        request_ids = {pair[0] for pair in first_attempt_by_order.values()}
        if len(request_ids) > 1:
            raise RuntimeError(
                "TC12 CHƯA ĐẠT (BATCH BỊ CHIA TÁCH): các record chạy ở nhiều Lambda invocation khác nhau "
                f"({sorted(request_ids)}); không kết luận PASS"
            )
        return None

    request_ids = {pair[0] for pair in first_attempt_by_order.values()}
    batch_sizes = {pair[1] for pair in first_attempt_by_order.values()}
    require(len(request_ids) == 1,
            "TC12 CHƯA ĐẠT (BATCH BỊ CHIA TÁCH): 3 record không thuộc cùng một Lambda invocation "
            f"({sorted(request_ids)}); không kết luận PASS")
    require(len(batch_sizes) == 1,
            f"TC12 lỗi: batchSize không đồng nhất trong cùng invocation ({sorted(batch_sizes)})")
    return next(iter(request_ids)), next(iter(batch_sizes))


def check_common(args, session=None):
    require(re.fullmatch(r"\d{12}", args.account), "Account ID không hợp lệ")
    require(re.fullmatch(r"W305-\d{14}", args.run_id), "Run ID không hợp lệ (cần dạng W305-yyyyMMddHHmmss)")
    require(re.fullmatch(r"[0-9a-f]{40}", args.git_sha), "Git SHA không hợp lệ")
    require(re.fullmatch(r"[A-Za-z0-9+/]{43}=", args.zip_sha256_base64),
            "Code SHA256 base64 không hợp lệ")

    orders = target_order_ids(args.run_id)
    if session is None:
        require(boto3 is not None and Config is not None, "Thiếu thư viện boto3/botocore để gọi AWS")
        session = boto3.Session(region_name=args.region)
        config = Config(retries={"total_max_attempts": 1})
    else:
        config = None

    def make_client(service):
        return session.client(service, config=config) if config is not None else session.client(service)

    sts = make_client("sts")
    require(sts.get_caller_identity()["Account"] == args.account, "Sai AWS Account")

    mode_label = f"APPLY ({args.phase})" if args.apply else "PREFLIGHT (chỉ đọc)"
    print("Time:", datetime.now(timezone.utc).isoformat(), flush=True)
    print("Account ID:", args.account)
    print("Region:", args.region)
    print("Git SHA:", args.git_sha)
    print("Run ID:", args.run_id)
    print("Mode:", mode_label, flush=True)

    lam = make_client("lambda")
    sqs = make_client("sqs")
    logs = make_client("logs")
    ddb = make_client("dynamodb")

    fn = lam.get_function_configuration(FunctionName=CONSUMER)
    require(fn["FunctionArn"] == f"arn:aws:lambda:{args.region}:{args.account}:function:{CONSUMER}",
            "Sai Consumer ARN")
    require(owned(lam.list_tags(Resource=fn["FunctionArn"])["Tags"]), "Sai tags Consumer")
    require(fn["CodeSha256"] == args.zip_sha256_base64, "Sai ZIP đã triển khai")
    require(fn["State"] == "Active" and fn["LastUpdateStatus"] == "Successful",
            "Lambda chưa sẵn sàng")
    require(fn["Role"] == f"arn:aws:iam::{args.account}:role/LabRole", "Sai LabRole")
    require(fn["Runtime"] == "nodejs22.x" and fn["Timeout"] == 10, "Sai runtime/timeout")
    env = fn["Environment"]["Variables"]
    require(env.get("ORDERS_TABLE_NAME") == TABLE
            and env.get("IDEMPOTENCY_TABLE_NAME") == IDEMPOTENCY_TABLE, "Sai bảng dữ liệu")
    require(env.get("POWERTOOLS_LOG_LEVEL", "INFO") == "INFO", "Sai cấu hình logger")
    require(env.get("ORDER_TEST_FAULT_MODE") == "persistent"
            and env.get("ORDER_TEST_FAULT_ORDER_ID") == orders["fault"],
            "TC12 yêu cầu ORDER_TEST_FAULT_MODE=persistent và ORDER_TEST_FAULT_ORDER_ID=" + orders["fault"])
    print("CodeSHA256:", fn["CodeSha256"])
    print("Fault mode: persistent; target:", orders["fault"])

    for name in (TABLE, IDEMPOTENCY_TABLE):
        table = ddb.describe_table(TableName=name)["Table"]
        require(table["TableStatus"] == "ACTIVE", "Bảng chưa sẵn sàng")
        tags = ddb.list_tags_of_resource(ResourceArn=table["TableArn"])["Tags"]
        require(owned({tag["Key"]: tag["Value"] for tag in tags}), "Sai tags bảng " + name)

    queue_url = sqs.get_queue_url(QueueName=PREFIX + "-queue")["QueueUrl"]
    dlq_url = sqs.get_queue_url(QueueName=PREFIX + "-dlq")["QueueUrl"]
    queue_arn = f"arn:aws:sqs:{args.region}:{args.account}:{PREFIX}-queue"
    dlq_arn = f"arn:aws:sqs:{args.region}:{args.account}:{PREFIX}-dlq"
    source = None
    for url, arn in ((queue_url, queue_arn), (dlq_url, dlq_arn)):
        require(owned(sqs.list_queue_tags(QueueUrl=url).get("Tags", {})), "Sai tags queue")
        attrs = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]
        require(attrs["QueueArn"] == arn and attrs.get("FifoQueue", "false") == "false",
                "Sai queue ARN hoặc loại queue")
        require(attrs.get("SqsManagedSseEnabled") == "true" or attrs.get("KmsMasterKeyId"),
                "Queue chưa xác minh encryption")
        if arn == queue_arn:
            source = attrs

    policy = json.loads(source["RedrivePolicy"])
    max_receive_count = int(policy["maxReceiveCount"])
    require(policy["deadLetterTargetArn"] == dlq_arn and max_receive_count == 5,
            "Sai redrive policy")

    mappings = [mapping for page in lam.get_paginator("list_event_source_mappings").paginate(
        FunctionName=CONSUMER) for mapping in page["EventSourceMappings"]]
    require(len(mappings) == 1, "Số mapping không đúng")
    mapping = mappings[0]
    response_types = mapping.get("FunctionResponseTypes") or []
    require(mapping["EventSourceArn"] == queue_arn
            and mapping["FunctionArn"] == fn["FunctionArn"]
            and "ReportBatchItemFailures" in response_types
            and mapping["BatchSize"] == 5
            and mapping["MaximumBatchingWindowInSeconds"] == 0,
            "Sai mapping TC12: cần bật ReportBatchItemFailures, BatchSize=5, BatchingWindow=0")
    require(int(source["VisibilityTimeout"]) >= 6 * fn["Timeout"] + mapping["MaximumBatchingWindowInSeconds"],
            "Visibility timeout không đủ")
    require(mapping.get("ScalingConfig", {}).get("MaximumConcurrency") == 5
            and lam.get_function_concurrency(FunctionName=CONSUMER).get("ReservedConcurrentExecutions") == 5
            and lam.get_function_concurrency(FunctionName=PREFIX + "-api").get("ReservedConcurrentExecutions") == 2,
            "Sai concurrency so với giới hạn Lab")
    require(mapping["State"] in ("Enabled", "Disabled"), "Mapping đang chuyển trạng thái")
    print("Mapping:", mapping["UUID"], mapping["State"])
    print("VisibilityTimeout:", source["VisibilityTimeout"], "maxReceiveCount:", max_receive_count)
    print("BatchSize:", mapping["BatchSize"], "FunctionResponseTypes:", response_types)

    return {
        "orders": orders,
        "env": env,
        "mapping": mapping,
        "max_receive_count": max_receive_count,
        "queue_url": queue_url,
        "dlq_url": dlq_url,
        "queue_arn": queue_arn,
        "dlq_arn": dlq_arn,
        "sqs": sqs,
        "logs": logs,
        "ddb": ddb,
    }


def send_mixed_batch(sqs, queue_url, orders, time_fn=time.time):
    now_iso = datetime.now(timezone.utc).isoformat()
    start_ms = int(time_fn() * 1000)
    entries = [
        {
            "Id": "ok1",
            "MessageBody": json.dumps({
                "orderId": orders["ok1"],
                "productId": "PROD-001",
                "quantity": 2,
                "unitPrice": 150000,
                "schemaVersion": 1,
                "submittedAt": now_iso,
            }),
        },
        {
            "Id": "fault",
            "MessageBody": json.dumps({
                "orderId": orders["fault"],
                "productId": "PROD-001",
                "quantity": 2,
                "unitPrice": 150000,
                "schemaVersion": 1,
                "submittedAt": now_iso,
            }),
        },
        {
            "Id": "ok2",
            "MessageBody": json.dumps({
                "orderId": orders["ok2"],
                "productId": "PROD-002",
                "quantity": 1,
                "unitPrice": 200000,
                "schemaVersion": 1,
                "submittedAt": now_iso,
            }),
        },
    ]
    resp = sqs.send_message_batch(QueueUrl=queue_url, Entries=entries)
    failed = resp.get("Failed", [])
    require(not failed, f"SendMessageBatch thất bại một phần: {failed}")
    by_entry = {item["Id"]: item["MessageId"] for item in resp.get("Successful", [])}
    require(set(by_entry) == {"ok1", "fault", "ok2"},
            f"SendMessageBatch không trả đủ 3 MessageId: {by_entry}")
    sent_ids = {
        orders["ok1"]: by_entry["ok1"],
        orders["fault"]: by_entry["fault"],
        orders["ok2"]: by_entry["ok2"],
    }
    print("Sent mixed batch (3 messages):", json.dumps(sent_ids), flush=True)
    return start_ms, sent_ids


def run_tc12(args, ctx, sleep_fn=time.sleep, monotonic_fn=time.monotonic, time_fn=time.time,
             timeout_seconds=720, check_interval_seconds=10):
    orders = ctx["orders"]
    sqs = ctx["sqs"]
    logs = ctx["logs"]
    ddb = ctx["ddb"]
    max_receive_count = ctx.get("max_receive_count", 5)
    expected_fault_attempts = set(range(1, max_receive_count + 1))

    if args.phase != "verify":
        for oid in (orders["ok1"], orders["fault"], orders["ok2"]):
            require(read_order(ddb, oid) is None, f"Order ID đã tồn tại ({oid}); không dùng lại Run ID cũ")
        for label, url in (("Orders", ctx["queue_url"]), ("DLQ", ctx["dlq_url"])):
            counts = queue_counts(sqs, url)
            print(label, "initial", counts, flush=True)
            require(not any(counts.values()), "Queue chưa rỗng; dừng để kiểm tra")

    if not args.apply:
        print("TC12 PREFLIGHT PASS — đã xác minh ReportBatchItemFailures và phạm vi, chưa gửi message")
        return

    if args.phase == "enqueue":
        require(ctx["mapping"]["State"] == "Disabled",
                "Pha enqueue yêu cầu Event Source Mapping đang Disabled để gom đủ 3 message trước khi bật")
        require(bool(args.state_file), "Pha enqueue yêu cầu --state-file để lưu danh sách MessageId cho pha verify")
        start_ms, sent_ids = send_mixed_batch(sqs, ctx["queue_url"], orders, time_fn=time_fn)
        Path(args.state_file).write_text(
            json.dumps({"runId": args.run_id, "startMs": start_ms, "sentIds": sent_ids}, indent=2),
            encoding="utf-8",
        )
        print("TC12 ENQUEUE PASS — đã gửi 3 message và lưu state; bật mapping rồi chạy --phase verify --apply", flush=True)
        return

    require(ctx["mapping"]["State"] == "Enabled", "Phải bật đúng mapping mới được kiểm thử/xác minh TC12")

    if args.phase == "verify":
        require(bool(args.state_file), "Pha verify yêu cầu --state-file đã tạo ở pha enqueue")
        state = json.loads(Path(args.state_file).read_text(encoding="utf-8"))
        require(state.get("runId") == args.run_id, "State file không khớp Run ID")
        start_ms = state["startMs"]
        sent_ids = state["sentIds"]
        require(set(sent_ids) == {orders["ok1"], orders["fault"], orders["ok2"]},
                "State file thiếu MessageId của 3 đơn mục tiêu")
    else:
        start_ms, sent_ids = send_mixed_batch(sqs, ctx["queue_url"], orders, time_fn=time_fn)

    deadline = monotonic_fn() + timeout_seconds
    seen = {}
    dlq_ready_checks = 0
    next_check = 0
    shared_invocation = None

    while monotonic_fn() < deadline:
        for page in logs.get_paginator("filter_log_events").paginate(
                logGroupName=f"/aws/lambda/{CONSUMER}", startTime=start_ms):
            for entry in page.get("events", []):
                if entry["timestamp"] < start_ms:
                    continue
                row = parse_log(entry["message"])
                if not row or row.get("orderId") not in sent_ids:
                    continue
                oid = row["orderId"]
                require(row.get("runId") == args.run_id,
                        f"Lỗi tương quan TC12: runId không khớp ({row.get('runId')} != {args.run_id})")
                require(row.get("messageId") == sent_ids[oid],
                        f"Lỗi tương quan TC12: messageId không khớp cho {oid} ({row.get('messageId')} != {sent_ids[oid]})")
                if entry["eventId"] in seen:
                    continue
                safe = {key: row.get(key) for key in (
                    "orderId", "messageId", "runId", "attempt", "requestId",
                    "batchSize", "outcome", "errorType", "processingCount")}
                seen[entry["eventId"]] = (entry["timestamp"], safe)
                print("CloudWatch", datetime.fromtimestamp(entry["timestamp"] / 1000, timezone.utc).isoformat(),
                      json.dumps(safe), flush=True)

        rows = list(seen.values())
        shared_invocation = verify_same_invocation(rows, orders)

        fault_attempts = set()
        valid_executed = set()
        valid_success = set()
        for _, row in rows:
            oid = row["orderId"]
            if oid == orders["fault"]:
                require(row["outcome"] not in ("EXECUTED", "SUCCESS"),
                        "Lỗi TC12: đơn lỗi persistent lại được ghi thành công")
                if row["outcome"] == "FAILED":
                    require(row["errorType"] == "SimulatedPersistentError",
                            f"Lỗi TC12: đơn lỗi có errorType không đúng ({row['errorType']})")
                    attempt = row["attempt"]
                    require(is_exact_int(attempt) and attempt in expected_fault_attempts,
                            f"Lỗi TC12: attempt của đơn lỗi ngoài phạm vi 1..{max_receive_count} ({attempt})")
                    fault_attempts.add(attempt)
            else:
                require(row["outcome"] != "FAILED",
                        f"Lỗi TC12: đơn hợp lệ {oid} bị thất bại ({row.get('errorType')})")
                require(row["attempt"] == 1,
                        f"Lỗi TC12: đơn hợp lệ {oid} bị retry ở attempt={row['attempt']} (kỳ vọng chỉ attempt=1)")
                if row["outcome"] == "EXECUTED":
                    require(row["processingCount"] == 1, f"Lỗi TC12: {oid} EXECUTED processingCount != 1")
                    valid_executed.add(oid)
                elif row["outcome"] == "SUCCESS":
                    require(row["processingCount"] == 1, f"Lỗi TC12: {oid} SUCCESS processingCount != 1")
                    valid_success.add(oid)

        require(read_order(ddb, orders["fault"]) is None,
                "Lỗi TC12: đơn lỗi persistent đã xuất hiện trong bảng Orders")

        valid_ready = (
            valid_executed == {orders["ok1"], orders["ok2"]}
            and valid_success == {orders["ok1"], orders["ok2"]}
        )

        if shared_invocation is not None and valid_ready and fault_attempts == expected_fault_attempts:
            ok1_item = read_order(ddb, orders["ok1"])
            ok2_item = read_order(ddb, orders["ok2"])
            if ok1_item and ok2_item and monotonic_fn() >= next_check:
                require(ok1_item["processingCount"]["N"] == "1"
                        and ok1_item["totalAmount"]["N"] == "300000"
                        and ok1_item["status"]["S"] == "PROCESSED", "Sai kết quả DynamoDB cho OK1")
                require(ok2_item["processingCount"]["N"] == "1"
                        and ok2_item["totalAmount"]["N"] == "200000"
                        and ok2_item["status"]["S"] == "PROCESSED", "Sai kết quả DynamoDB cho OK2")
                src_counts = queue_counts(sqs, ctx["queue_url"])
                dlq_counts = queue_counts(sqs, ctx["dlq_url"])
                print("Queue counts:", {"Orders": src_counts, "DLQ": dlq_counts}, flush=True)
                is_in_dlq = (
                    not any(src_counts.values())
                    and dlq_counts["ApproximateNumberOfMessages"] == 1
                    and dlq_counts["ApproximateNumberOfMessagesNotVisible"] == 0
                    and dlq_counts["ApproximateNumberOfMessagesDelayed"] == 0
                )
                dlq_ready_checks = dlq_ready_checks + 1 if is_in_dlq else 0
                next_check = monotonic_fn() + check_interval_seconds

            if dlq_ready_checks >= 2:
                dlq_msg, _ = peek_single_dlq_message(
                    sqs, ctx["dlq_url"], orders["fault"], sent_ids[orders["fault"]], sleep_fn=sleep_fn
                )
                require(read_order(ddb, orders["fault"]) is None,
                        "Lỗi TC12: đơn lỗi persistent không được tồn tại trong Orders")
                times = {}
                for ts, row in sorted(rows, key=lambda pair: pair[0]):
                    if row["orderId"] == orders["fault"] and row["outcome"] == "FAILED" and is_exact_int(row["attempt"]):
                        times.setdefault(row["attempt"], ts)
                attempts = sorted(times)
                require(attempts == list(range(1, max_receive_count + 1)),
                        f"Lỗi TC12: danh sách attempt của đơn lỗi {attempts} không khớp [1..{max_receive_count}]")
                req_id, bsize = shared_invocation
                print("Shared Lambda invocation:", json.dumps({"requestId": req_id, "batchSize": bsize}))
                print("Fault observed receives:", attempts)
                print("Fault observed intervals (seconds):",
                      [(a, b, (times[b] - times[a]) / 1000) for a, b in zip(attempts, attempts[1:])])
                print("DLQ verified fault message:", json.dumps({
                    "messageId": dlq_msg["MessageId"],
                    "orderId": orders["fault"],
                    "dlqReceiveCount": dlq_msg.get("Attributes", {}).get("ApproximateReceiveCount"),
                }))
                print("Orders OK1:", json.dumps({key: ok1_item[key] for key in
                      ("orderId", "processingCount", "totalAmount", "status")}))
                print("Orders OK2:", json.dumps({key: ok2_item[key] for key in
                      ("orderId", "processingCount", "totalAmount", "status")}))
                print("Orders FAULT:", None)
                print(
                    "TC12 PASS — xác minh partial batch cùng Lambda invocation, "
                    "chỉ record lỗi retry vào DLQ, record hợp lệ processingCount=1",
                    flush=True,
                )
                return

        sleep_fn(8)

    raise RuntimeError(f"TC12 chưa đủ minh chứng sau {timeout_seconds}s; không tự gửi thêm. Kiểm tra logs/SQS/DLQ.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--account", required=True)
    parser.add_argument("--region", choices=["us-east-1", "us-west-2"], default="us-east-1")
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--git-sha", required=True)
    parser.add_argument("--zip-sha256-base64", required=True)
    parser.add_argument("--phase", choices=["all", "enqueue", "verify"], default="all")
    parser.add_argument("--state-file", help="Đường dẫn file JSON lưu MessageId giữa pha enqueue và verify.")
    parser.add_argument("--apply", action="store_true",
                        help="Cho phép gửi batch hỗn hợp 3 message; mặc định PREFLIGHT chỉ đọc.")
    args = parser.parse_args()

    ctx = check_common(args)
    run_tc12(args, ctx)


if __name__ == "__main__":
    main()
