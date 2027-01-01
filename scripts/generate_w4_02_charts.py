"""Tạo bảng tổng hợp số liệu (CSV/JSON), ước tính/mô phỏng chi phí và 5 biểu đồ PNG học thuật cho W4-02 & W4-03.

Đọc trực tiếp từ raw JSON/CSV trong evidence/week-04/W4-01/raw (hoặc từ archive .tar.gz
có kiểm tra SHA256). Không thay giá trị thiếu (None) bằng 0, không cộng peak concurrency
của API Lambda và Consumer Lambda, và không sửa đổi evidence gốc.
"""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import tarfile

try:
    from PIL import Image, ImageDraw, ImageFont
    HAS_PIL = True
except ImportError:  # Cho phép chạy các bài kiểm tra dữ liệu/chi phí trên CI chưa cài Pillow.
    Image = ImageDraw = ImageFont = None
    HAS_PIL = False

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_EVIDENCE_DIR = REPO_ROOT / "evidence" / "week-04" / "W4-01" / "raw"
DEFAULT_OUT_DIR = REPO_ROOT / "evidence" / "week-04" / "W4-02"
BENCHMARK_ORDER = ("baseline-10", "improved-10", "baseline-100", "improved-100")

# Đơn giá chính thức AWS us-east-1 (tra cứu 2026-12-25, trước Free Tier).
PRICING_US_EAST_1 = {
    "currency": "USD",
    "region": "us-east-1",
    "lookupDate": "2026-12-25",
    "beforeFreeTier": True,
    "lambdaRequestPerMillion": 0.20,
    "lambdaGbSecondX86": 0.0000166667,
    "apiGatewayHttpPerMillion": 1.00,
    "sqsStandardPerMillion": 0.40,
    "dynamodbWruPerMillion": 0.625,
    "dynamodbRruPerMillion": 0.125,
    "dynamodbStoragePerGbMonth": 0.25,
    "cloudwatchLogsIngestPerGb": 0.50,
    "cloudwatchLogsStoragePerGbMonth": 0.03,
    "cloudwatchCustomMetricPerMonth": 0.30,
    "cloudwatchDashboardPerMonth": 3.00,
    "cloudwatchStandardAlarmPerMonth": 0.10,
}

# Tham số đo từ gói *-resource-backup/ trong W4-01-final-evidence.tar.gz (11 tệp ngoại tuyến),
# dùng làm giá trị dự phòng khi chạy offline không truyền --archive.
OBSERVED_BACKUP_MEASUREMENTS = {
    "baseline-10": {
        "apiBilledMs": 1741,
        "apiColdStarts": 2,
        "apiLogBytes": 3038,
        "consumerBilledMs": 3548,
        "consumerLogBytes": 5244,
        "consumerMaxMemMb": 97,
    },
    "baseline-100": {
        "apiBilledMs": 3792,
        "apiColdStarts": 2,
        "apiLogBytes": 26776,
        "consumerBilledMs": 4694,
        "consumerLogBytes": 45243,
        "consumerMaxMemMb": 100,
        "apiWarmBilledMeanMs": 21.70,
        "consumerWarmBilledMeanMs": 14.14,
    },
    "improved-10": {
        "apiBilledMs": 1726,
        "apiColdStarts": 2,
        "apiLogBytes": 3038,
        "consumerBilledMs": 6966,
        "consumerLogBytes": 17918,
        "consumerMaxMemMb": 101,
    },
    "improved-100": {
        "apiBilledMs": 1864,
        "apiColdStarts": 0,
        "apiLogBytes": 26326,
        "consumerBilledMs": 4540,
        "consumerLogBytes": 140366,
        "consumerMaxMemMb": 102,
        "apiWarmBilledMeanMs": 18.64,
        "consumerWarmBilledMeanMs": 45.40,
    },
    "avgOrdersItemBytes": 374.5,
    "avgIdempotencyItemBytes": 613.3,
}

# Bảng màu học thuật dễ phân biệt (colorblind-friendly).
PALETTE = {
    "bg": "#FFFFFF",
    "panel": "#F8FAFC",
    "grid": "#E2E8F0",
    "axis": "#475569",
    "text": "#0F172A",
    "muted": "#64748B",
    "baseline": "#2563EB",
    "baseline_light": "#93C5FD",
    "improved": "#059669",
    "improved_light": "#6EE7B7",
    "warning": "#D97706",
    "danger": "#DC2626",
    "purple": "#7C3AED",
    "slate": "#64748B",
    "teal": "#0D9488",
}

REPORT_LINE_RE = re.compile(
    r"REPORT RequestId:\s+(\S+)\s+Duration:\s+([0-9.]+)\s+ms\s+Billed Duration:\s+(\d+)\s+ms"
    r"\s+Memory Size:\s+(\d+)\s+MB(?:\s+Max Memory Used:\s+(\d+)\s+MB)?(?:\s+Init Duration:\s+([0-9.]+)\s+ms)?"
)


def _load_font(size, bold=False, italic=False):
    """Tìm font TrueType hỗ trợ tiếng Việt đa nền tảng (Linux, Windows, macOS)."""
    search_dirs = []
    env_font_dir = os.environ.get("W4_CHART_FONT_DIR")
    if env_font_dir:
        search_dirs.append(Path(env_font_dir))
    search_dirs.extend([
        # Linux (Debian/Ubuntu, RHEL/Fedora, Arch, Alpine)
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts/truetype/liberation"),
        Path("/usr/share/fonts/truetype/noto"),
        Path("/usr/share/fonts/opentype/noto"),
        Path("/usr/share/fonts/truetype/freefont"),
        Path("/usr/share/fonts/dejavu"),
        Path("/usr/share/fonts/liberation"),
        Path("/usr/share/fonts/TTF"),
        # Windows
        Path(r"C:\Windows\Fonts"),
        # macOS
        Path("/System/Library/Fonts/Supplemental"),
        Path("/System/Library/Fonts"),
        Path("/Library/Fonts"),
    ])

    if bold:
        names = [
            "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "NotoSans-Bold.ttf",
            "FreeSansBold.ttf", "segoeuib.ttf", "arialbd.ttf", "tahomabd.ttf", "Arial Bold.ttf",
        ]
    elif italic:
        names = [
            "DejaVuSans-Oblique.ttf", "LiberationSans-Italic.ttf", "NotoSans-Italic.ttf",
            "FreeSansOblique.ttf", "segoeuii.ttf", "ariali.ttf", "segoeui.ttf", "Arial Italic.ttf",
        ]
    else:
        names = [
            "DejaVuSans.ttf", "LiberationSans-Regular.ttf", "NotoSans-Regular.ttf",
            "FreeSans.ttf", "segoeui.ttf", "arial.ttf", "tahoma.ttf", "Arial.ttf",
        ]

    for directory in search_dirs:
        for fname in names:
            cand = directory / fname
            if cand.is_file():
                try:
                    return ImageFont.truetype(str(cand), size=size)
                except OSError:
                    continue

    # Thử tìm qua fontconfig/FreeType mặc định theo tên file
    for fname in names[:4]:
        try:
            return ImageFont.truetype(fname, size=size)
        except OSError:
            continue

    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _text_size(draw, text, font):
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _fmt_num(val, decimals=1):
    if val is None:
        return "N/A"
    if isinstance(val, int) or (isinstance(val, float) and float(val).is_integer() and decimals == 0):
        return f"{int(round(val)):,}"
    if isinstance(val, float) and float(val).is_integer() and abs(val) >= 100:
        return f"{int(round(val)):,}"
    return f"{val:,.{decimals}f}"


def _extract_backup_metrics_from_archive(archive_path, expected_sha256=None):
    raw_bytes = archive_path.read_bytes()
    actual_sha = hashlib.sha256(raw_bytes).hexdigest()
    if expected_sha256 and actual_sha.lower() != expected_sha256.lower():
        raise RuntimeError(f"Archive SHA256 mismatch: {actual_sha} != {expected_sha256}")

    out = {}
    with tarfile.open(archive_path, "r:gz") as tf:
        members = {m.name: m for m in tf.getmembers() if m.isfile()}

        def read_json(name):
            with tf.extractfile(members[name]) as fh:
                return json.loads(fh.read().decode("utf-8"))

        def read_csv_req_ids(name):
            with tf.extractfile(members[name]) as fh:
                lines = fh.read().decode("utf-8").splitlines()
                return {r["requestId"] for r in csv.DictReader(lines)}

        for variant, api_f, con_f, runs in (
            (
                "baseline",
                "evidence/baseline-resource-backup/api-cloudwatch-full.json",
                "evidence/baseline-resource-backup/consumer-cloudwatch-full.json",
                ("baseline-10", "baseline-100"),
            ),
            (
                "improved",
                "evidence/improved-resource-backup/api-cloudwatch-full.json",
                "evidence/improved-resource-backup/consumer-cloudwatch-full.json",
                ("improved-10", "improved-100"),
            ),
        ):
            if api_f not in members or con_f not in members:
                continue
            api_evs = read_json(api_f).get("events", [])
            con_evs = read_json(con_f).get("events", [])
            for rname in runs:
                m = read_json(f"evidence/{rname}/manifest.json")
                req_ids = read_csv_req_ids(f"evidence/{rname}/invocations.csv")
                a_win = [e for e in api_evs if m["startedAtEpochMs"] - 2000 <= e["timestamp"] <= m["finishedAtEpochMs"] + 5000]
                a_billed, a_warm, a_cold = [], [], 0
                for e in a_win:
                    mr = REPORT_LINE_RE.search(e.get("message", ""))
                    if mr:
                        bms = int(mr.group(3))
                        a_billed.append(bms)
                        if mr.group(6):
                            a_cold += 1
                        else:
                            a_warm.append(bms)
                c_billed, c_warm, c_mem = [], [], []
                for e in con_evs:
                    mr = REPORT_LINE_RE.search(e.get("message", ""))
                    if mr and mr.group(1) in req_ids:
                        bms = int(mr.group(3))
                        c_billed.append(bms)
                        if mr.group(5):
                            c_mem.append(int(mr.group(5)))
                        if not mr.group(6):
                            c_warm.append(bms)
                t0 = m["startedAtEpochMs"] - 5000
                t1 = m["finishedAtEpochMs"] + 65000
                c_win = [e for e in con_evs if t0 <= e["timestamp"] <= t1]
                entry = {
                    "apiBilledMs": sum(a_billed),
                    "apiColdStarts": a_cold,
                    "apiLogBytes": sum(len(e.get("message", "").encode("utf-8")) for e in a_win),
                    "consumerBilledMs": sum(c_billed),
                    "consumerLogBytes": sum(len(e.get("message", "").encode("utf-8")) for e in c_win),
                    "consumerMaxMemMb": max(c_mem) if c_mem else None,
                }
                if a_warm:
                    entry["apiWarmBilledMeanMs"] = round(sum(a_warm) / len(a_warm), 2)
                if c_warm:
                    entry["consumerWarmBilledMeanMs"] = round(sum(c_warm) / len(c_warm), 2)
                out[rname] = entry

        b_orders = read_json("evidence/baseline-resource-backup/orders-full.json").get("Items", [])
        i_orders = read_json("evidence/improved-resource-backup/orders-full.json").get("Items", [])
        i_idem = read_json("evidence/improved-resource-backup/idempotency-full.json").get("Items", [])
        all_o = b_orders + i_orders
        if all_o:
            out["avgOrdersItemBytes"] = round(sum(len(json.dumps(it).encode("utf-8")) for it in all_o) / len(all_o), 1)
        if i_idem:
            out["avgIdempotencyItemBytes"] = round(sum(len(json.dumps(it).encode("utf-8")) for it in i_idem) / len(i_idem), 1)
    return out


def _cw_val(summary, role_key, metric_name):
    return (((summary.get("cloudWatchMetrics") or {}).get(role_key) or {}).get(metric_name) or {}).get("value")


def load_benchmark_rows(evidence_dir):
    rows = []
    summaries = {}
    for key in BENCHMARK_ORDER:
        summary_path = evidence_dir / key / "summary.json"
        s = json.loads(summary_path.read_text(encoding="utf-8"))
        summaries[key] = s
        c = s["counts"]
        lat = s["latenciesMs"]
        cfg = s["configSnapshot"]
        emf = c.get("emfTotals") or {}
        st = c.get("structured") or {}
        b_stats = c.get("baselineLogStats") or {}
        is_imp = s["variant"] == "improved"

        errors_val = st.get("failed") if is_imp else b_stats.get("failedLogLinesInWindow")
        retries_val = st.get("retries") if is_imp else None

        rows.append({
            "group": key,
            "variant": s["variant"],
            "events": s["workload"]["events"],
            "runId": s["runId"],
            "gitSha": s["gitSha"],
            "apiCodeSha256": s["apiCodeSha256"],
            "consumerCodeSha256": s["consumerCodeSha256"],
            "verifiedAtUtc": s["verifiedAtUtc"],
            "totalInputRequests": c["totalInputRequests"],
            "acceptedRequests202": c["acceptedRequests202"],
            "failedRequests": c["failedRequests"],
            "uniqueOrders": c["uniqueAcceptedOrders"],
            "processingAttempts": c["recordAttempts"],
            "successfulProcessedLogLines": c["successfulProcessedLogLines"],
            "persistedOrders": c["persistedOrders"],
            "businessSideEffects": c["businessSideEffects"],
            "duplicateSideEffects": c["duplicateSideEffects"],
            "ordersWithProcessingCountGt1": c["ordersWithProcessingCountGt1"],
            "lambdaInvocations": c["lambdaInvocations"],
            "lambdaColdStarts": c["lambdaColdStarts"],
            "errors": errors_val,
            "retries": retries_val,
            "emfOrderErrors": emf.get("OrderErrors") if is_imp else None,
            "emfOrderRetries": emf.get("OrderRetries") if is_imp else None,
            "emfOrderConflicts": emf.get("OrderConflicts") if is_imp else None,
            "dlqVisible": c["dlqMessages"]["ApproximateNumberOfMessages"],
            "apiThrottles": _cw_val(s, "api", "Throttles"),
            "consumerThrottles": _cw_val(s, "consumer", "Throttles"),
            "apiLatencyMeanMs": lat["apiResponseAll"]["mean"],
            "apiLatencyP95Ms": lat["apiResponseAll"]["p95"],
            "consumerDurationMeanMs": lat["lambdaReportDuration"]["mean"],
            "consumerDurationP95Ms": lat["lambdaReportDuration"]["p95"],
            "emfProcessingDurationMeanMs": (lat.get("processingDurationEmf") or {}).get("mean"),
            "emfProcessingDurationP95Ms": (lat.get("processingDurationEmf") or {}).get("p95"),
            "endToEndMeanMs": lat["endToEnd"]["mean"],
            "endToEndP95Ms": lat["endToEnd"]["p95"],
            "apiReservedConcurrency": cfg["apiReservedConcurrency"],
            "apiObservedMaxConcurrency": _cw_val(s, "api", "ConcurrentExecutions"),
            "consumerReservedConcurrency": cfg["consumerReservedConcurrency"],
            "consumerObservedMaxConcurrency": _cw_val(s, "consumer", "ConcurrentExecutions"),
            "stageThrottleBurst": cfg["stageThrottleBurst"],
            "stageThrottleRate": cfg["stageThrottleRate"],
            "hasIdempotencyTable": cfg["hasIdempotencyTable"],
            "esmFunctionResponseTypes": ",".join(cfg["esmFunctionResponseTypes"] or []),
            "runCompleted": s["completeness"]["runCompleted"],
            "evidenceComplete": s["completeness"]["evidenceComplete"],
        })
    comp_10 = json.loads((evidence_dir / "compare-10" / "comparison.json").read_text(encoding="utf-8"))
    comp_100 = json.loads((evidence_dir / "compare-100" / "comparison.json").read_text(encoding="utf-8"))
    return rows, summaries, {"compare-10": comp_10, "compare-100": comp_100}


def _compute_run_cost(row, backup_meta, pricing):
    is_imp = row["variant"] == "improved"
    mem_gb = 256.0 / 1024.0
    api_reqs = row["totalInputRequests"]
    con_reqs = row["lambdaInvocations"]
    api_gb_s = (backup_meta["apiBilledMs"] / 1000.0) * mem_gb
    con_gb_s = (backup_meta["consumerBilledMs"] / 1000.0) * mem_gb

    lambda_req_cost = ((api_reqs + con_reqs) / 1e6) * pricing["lambdaRequestPerMillion"]
    lambda_dur_cost = (api_gb_s + con_gb_s) * pricing["lambdaGbSecondX86"]
    apigw_cost = (api_reqs / 1e6) * pricing["apiGatewayHttpPerMillion"]

    # Tối thiểu 3 SQS request / message (Send + Receive + Delete) — giả định KHÔNG batching;
    # +2 requests mỗi lần retry là ước tính, không phải số request billing thực tế từ AWS.
    sqs_reqs = row["acceptedRequests202"] * 3 + (row["retries"] or 0) * 2
    sqs_cost = (sqs_reqs / 1e6) * pricing["sqsStandardPerMillion"]

    # DynamoDB On-Demand us-east-1 (< 1 KB item):
    # - Baseline: 1 WRU / record xử lý.
    # - Improved (@aws-lambda-powertools/idempotency@2.37.0, DynamoDBPersistenceLayer.js:164-199):
    #   PutItemCommand dùng ConditionExpression kèm ReturnValuesOnConditionCheckFailure='ALL_OLD'.
    #   + Unique order: 1 WRU (Idempotency INPROGRESS) + 1 WRU (Orders) + 1 WRU (Idempotency COMPLETED) = 3 WRUs.
    #   + Duplicate cache hit: failed conditional PutItem vẫn tốn 1 WRU và trả COMPLETED qua error.Item (0 RRU).
    #   + Retry (IdempotencyAlreadyInProgressError): +1 WRU cho conditional PutItem nhận INPROGRESS qua ALL_OLD.
    unique_n = row["uniqueOrders"]
    dup_n = row["acceptedRequests202"] - unique_n
    if is_imp:
        ddb_wrus = unique_n * 3 + dup_n + (row["retries"] or 0)
        ddb_rrus = 0
    else:
        ddb_wrus = row["businessSideEffects"]
        ddb_rrus = 0
    ddb_cost = (ddb_wrus / 1e6) * pricing["dynamodbWruPerMillion"] + (ddb_rrus / 1e6) * pricing["dynamodbRruPerMillion"]

    log_bytes = backup_meta["apiLogBytes"] + backup_meta["consumerLogBytes"]
    log_gb = log_bytes / (1024 ** 3)
    cw_logs_cost = log_gb * pricing["cloudwatchLogsIngestPerGb"]

    total_variable = lambda_req_cost + lambda_dur_cost + apigw_cost + sqs_cost + ddb_cost + cw_logs_cost
    return {
        "group": row["group"],
        "variant": row["variant"],
        "events": row["events"],
        "apiBilledMs": backup_meta["apiBilledMs"],
        "consumerBilledMs": backup_meta["consumerBilledMs"],
        "totalGbSeconds": round(api_gb_s + con_gb_s, 6),
        "sqsRequestsEstimated": sqs_reqs,
        "dynamodbWrusEstimated": ddb_wrus,
        "dynamodbRrusEstimated": ddb_rrus,
        "cloudwatchLogBytes": log_bytes,
        "lambdaRequestsUsd": round(lambda_req_cost, 8),
        "lambdaDurationUsd": round(lambda_dur_cost, 8),
        "apiGatewayUsd": round(apigw_cost, 8),
        "sqsUsd": round(sqs_cost, 8),
        "dynamodbUsd": round(ddb_cost, 8),
        "cloudwatchLogsUsd": round(cw_logs_cost, 8),
        "variableTotalUsd": round(total_variable, 8),
    }


def _compute_monthly_simulations(backup_map, pricing, volumes=(10_000, 100_000, 1_000_000), dup_ratio=0.3):
    b100 = backup_map["baseline-100"]
    i100 = backup_map["improved-100"]
    avg_order_b = backup_map["avgOrdersItemBytes"]
    avg_idem_b = backup_map["avgIdempotencyItemBytes"]
    mem_gb = 256.0 / 1024.0

    b_api_ms = b100["apiWarmBilledMeanMs"]
    b_con_ms = b100["consumerWarmBilledMeanMs"]
    i_api_ms = i100["apiWarmBilledMeanMs"]
    i_con_ms = i100["consumerWarmBilledMeanMs"]
    b_log_b_per_ev = (b100["apiLogBytes"] + b100["consumerLogBytes"]) / 100.0
    i_log_b_per_ev = (i100["apiLogBytes"] + i100["consumerLogBytes"]) / 100.0

    cw_fixed_monthly = (
        7 * pricing["cloudwatchCustomMetricPerMonth"]
        + 1 * pricing["cloudwatchDashboardPerMonth"]
        + 2 * pricing["cloudwatchStandardAlarmPerMonth"]
    )

    sims = []
    for total in volumes:
        unique_n = int(round(total * (1.0 - dup_ratio)))
        dup_n = total - unique_n
        for variant, api_ms, con_ms, log_b_ev in (
            ("baseline", b_api_ms, b_con_ms, b_log_b_per_ev),
            ("improved", i_api_ms, i_con_ms, i_log_b_per_ev),
        ):
            is_imp = variant == "improved"
            lambda_req_usd = ((total * 2) / 1e6) * pricing["lambdaRequestPerMillion"]
            total_gb_s = total * ((api_ms + con_ms) / 1000.0) * mem_gb
            lambda_dur_usd = total_gb_s * pricing["lambdaGbSecondX86"]
            apigw_usd = (total / 1e6) * pricing["apiGatewayHttpPerMillion"]
            sqs_usd = ((total * 3) / 1e6) * pricing["sqsStandardPerMillion"]
            if is_imp:
                wrus = unique_n * 3 + dup_n
                rrus = 0
                # Orders giữ lâu dài; Idempotency TTL = 24h (~1/30 của tháng lưu trữ).
                storage_gb = (unique_n * avg_order_b + (unique_n / 30.0) * avg_idem_b) / (1024 ** 3)
            else:
                wrus = total
                rrus = 0
                storage_gb = (unique_n * avg_order_b) / (1024 ** 3)
            ddb_usd = (
                (wrus / 1e6) * pricing["dynamodbWruPerMillion"]
                + (rrus / 1e6) * pricing["dynamodbRruPerMillion"]
                + storage_gb * pricing["dynamodbStoragePerGbMonth"]
            )
            log_gb = (total * log_b_ev) / (1024 ** 3)
            cw_logs_usd = log_gb * (pricing["cloudwatchLogsIngestPerGb"] + pricing["cloudwatchLogsStoragePerGbMonth"])
            cw_fixed = cw_fixed_monthly if is_imp else 0.0
            var_usd = lambda_req_usd + lambda_dur_usd + apigw_usd + sqs_usd + ddb_usd + cw_logs_usd
            sims.append({
                "monthlyEvents": total,
                "uniqueOrders": unique_n,
                "duplicateEvents": dup_n,
                "variant": variant,
                "lambdaRequestsUsd": round(lambda_req_usd, 6),
                "lambdaDurationUsd": round(lambda_dur_usd, 6),
                "apiGatewayUsd": round(apigw_usd, 6),
                "sqsUsd": round(sqs_usd, 6),
                "dynamodbUsd": round(ddb_usd, 6),
                "cloudwatchLogsUsd": round(cw_logs_usd, 6),
                "cloudwatchFixedUsd": round(cw_fixed, 6),
                "variableTotalUsd": round(var_usd, 6),
                "grandTotalBeforeFreeTierUsd": round(var_usd + cw_fixed, 6),
            })
    return sims, round(cw_fixed_monthly, 4)


def write_csv(path, fieldnames, rows):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for r in rows:
            writer.writerow({k: ("" if r.get(k) is None else r.get(k)) for k in fieldnames})


def _require_pil():
    if not HAS_PIL:
        raise RuntimeError("Thiếu thư viện Pillow (PIL) để xuất biểu đồ PNG. Cài đặt bằng: pip install Pillow")


def _new_canvas(w=3200, h=2000):
    _require_pil()
    img = Image.new("RGB", (w, h), PALETTE["bg"])
    draw = ImageDraw.Draw(img)
    return img, draw


def _save_chart(img, out_path):
    final = img.resize((img.width // 2, img.height // 2), Image.Resampling.LANCZOS)
    final.save(out_path, format="PNG", dpi=(300, 300), optimize=True)


def _draw_header(draw, w, title, subtitle):
    f_title = _load_font(56, bold=True)
    f_sub = _load_font(30)
    draw.rectangle([0, 0, w, 15], fill=PALETTE["baseline"])
    draw.text((110, 52), title, fill=PALETTE["text"], font=f_title)
    draw.text((110, 128), subtitle, fill=PALETTE["muted"], font=f_sub)


def _draw_footer(draw, w, h, note):
    f_foot = _load_font(23, italic=True)
    draw.line([(110, h - 86), (w - 110, h - 86)], fill=PALETTE["grid"], width=2)
    draw.text((110, h - 68), note, fill=PALETTE["muted"], font=f_foot)


def _draw_legend(draw, x, y, items):
    f_leg = _load_font(28)
    cx = x
    for label, color in items:
        draw.rounded_rectangle([cx, y + 6, cx + 34, y + 32], radius=5, fill=color)
        draw.text((cx + 46, y + 2), label, fill=PALETTE["text"], font=f_leg)
        tw, _ = _text_size(draw, label, f_leg)
        cx += 46 + tw + 48


def _draw_grouped_bars(draw, box, categories, series_list, y_max, y_ticks=5, unit_label="", decimals=0, value_suffix=""):
    x0, y0, x1, y1 = box
    pw = x1 - x0
    ph = y1 - y0
    f_tick = _load_font(24)
    f_cat = _load_font(28, bold=True)
    f_val = _load_font(23, bold=True)
    f_unit = _load_font(25, bold=True)

    draw.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=PALETTE["panel"])
    for i in range(y_ticks + 1):
        val = y_max * i / y_ticks
        yy = y1 - (val / y_max) * ph
        draw.line([(x0, yy), (x1, yy)], fill=PALETTE["grid"], width=2)
        lbl = _fmt_num(val, decimals=decimals if y_max < 20 else 0)
        tw, th = _text_size(draw, lbl, f_tick)
        draw.text((x0 - tw - 18, yy - th / 2), lbl, fill=PALETTE["muted"], font=f_tick)

    if unit_label:
        draw.text((x0 - 20, y0 - 44), unit_label, fill=PALETTE["axis"], font=f_unit)

    draw.line([(x0, y1), (x1, y1)], fill=PALETTE["axis"], width=3)
    draw.line([(x0, y0), (x0, y1)], fill=PALETTE["axis"], width=3)

    n_cats = len(categories)
    n_ser = len(series_list)
    cat_w = pw / n_cats
    group_w = cat_w * 0.72
    gap = min(18, group_w * 0.08)
    bar_w = (group_w - gap * (n_ser - 1)) / n_ser

    for ci, cat in enumerate(categories):
        gx = x0 + ci * cat_w + (cat_w - group_w) / 2
        for si, (label, values, color) in enumerate(series_list):
            v = values[ci]
            bx0 = gx + si * (bar_w + gap)
            bx1 = bx0 + bar_w
            if v is None:
                # Hiển thị rõ N/A, KHÔNG vẽ cột 0!
                ntw, nth = _text_size(draw, "N/A", f_val)
                draw.text(((bx0 + bx1 - ntw) / 2, y1 - nth - 18), "N/A", fill=PALETTE["muted"], font=f_val)
                continue
            bh = (max(0.0, float(v)) / y_max) * ph
            by0 = y1 - bh
            if bh > 2:
                draw.rounded_rectangle([bx0, by0, bx1, y1], radius=5, fill=color)
            val_txt = _fmt_num(v, decimals=decimals) + value_suffix
            vtw, vth = _text_size(draw, val_txt, f_val)
            draw.text(((bx0 + bx1 - vtw) / 2, max(y0 + 8, by0 - vth - 18)), val_txt, fill=PALETTE["text"], font=f_val)

        # Hỗ trợ nhãn nhiều dòng.
        lines = cat.split("\n")
        for li, line in enumerate(lines):
            ctw, cth = _text_size(draw, line, f_cat)
            draw.text((x0 + ci * cat_w + (cat_w - ctw) / 2, y1 + 16 + li * 34), line, fill=PALETTE["text"], font=f_cat)


def _nice_max(vals, floor=1.0):
    clean = [float(v) for v in vals if v is not None]
    m = max(clean) if clean else floor
    if m <= 0:
        return floor
    padded = m * 1.22
    exp = math.floor(math.log10(padded))
    base = 10 ** exp
    for mult in (1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if mult * base >= padded:
            return mult * base
    return math.ceil(padded / base) * base


def render_chart_01_side_effects(rows, out_path):
    img, draw = _new_canvas(3200, 1950)
    _draw_header(
        draw, 3200,
        "Hình 1. So sánh tính đúng đắn nghiệp vụ: Side Effects và Duplicate",
        "Thực nghiệm AWS us-east-1 (25/12/2026) — cùng seed=20261223, duplicateRatio=0.30, 100% HTTP 202, 0 DLQ",
    )
    _draw_legend(draw, 110, 210, [
        ("Accepted HTTP 202", PALETTE["slate"]),
        ("Unique Orders", PALETTE["teal"]),
        ("Business Side Effects", PALETTE["baseline"]),
        ("Duplicate Side Effects", PALETTE["danger"]),
    ])
    by_g = {r["group"]: r for r in rows}

    # Left panel: 10 events
    r10 = [by_g["baseline-10"], by_g["improved-10"]]
    draw.text((190, 290), "Workload 10 events (7 unique, 3 duplicate)", fill=PALETTE["text"], font=_load_font(34, bold=True))
    _draw_grouped_bars(
        draw, (190, 390, 1520, 1690),
        ["Baseline\n(v0.1.0-baseline)", "Improved\n(v0.2.0-reliable)"],
        [
            ("Accepted", [r["acceptedRequests202"] for r in r10], PALETTE["slate"]),
            ("Unique", [r["uniqueOrders"] for r in r10], PALETTE["teal"]),
            ("Side Effects", [r["businessSideEffects"] for r in r10], PALETTE["baseline"]),
            ("Duplicates", [r["duplicateSideEffects"] for r in r10], PALETTE["danger"]),
        ],
        y_max=12, y_ticks=6, unit_label="Số lượng", decimals=0,
    )

    # Right panel: 100 events
    r100 = [by_g["baseline-100"], by_g["improved-100"]]
    draw.text((1730, 290), "Workload 100 events (70 unique, 30 duplicate)", fill=PALETTE["text"], font=_load_font(34, bold=True))
    _draw_grouped_bars(
        draw, (1730, 390, 3060, 1690),
        ["Baseline\n(v0.1.0-baseline)", "Improved\n(v0.2.0-reliable)"],
        [
            ("Accepted", [r["acceptedRequests202"] for r in r100], PALETTE["slate"]),
            ("Unique", [r["uniqueOrders"] for r in r100], PALETTE["teal"]),
            ("Side Effects", [r["businessSideEffects"] for r in r100], PALETTE["baseline"]),
            ("Duplicates", [r["duplicateSideEffects"] for r in r100], PALETTE["danger"]),
        ],
        y_max=120, y_ticks=6, unit_label="Số lượng", decimals=0,
    )

    # Highlight badges
    f_badge = _load_font(28, bold=True)
    draw.rounded_rectangle([1070, 420, 1495, 495], radius=10, fill="#ECFDF5", outline=PALETTE["improved"], width=3)
    draw.text((1095, 439), "Giảm duplicate: 3 → 0 (-100%)", fill=PALETTE["improved"], font=f_badge)
    draw.rounded_rectangle([2580, 420, 3035, 495], radius=10, fill="#ECFDF5", outline=PALETTE["improved"], width=3)
    draw.text((2605, 439), "Giảm duplicate: 30 → 0 (-100%)", fill=PALETTE["improved"], font=f_badge)

    _draw_footer(
        draw, 3200, 1950,
        "Nguồn: evidence/week-04/W4-01/raw/{baseline,improved}-{10,100}/summary.json. Không tuyên bố exactly-once tuyệt đối; không suy ra giảm 100% chi phí.",
    )
    _save_chart(img, out_path)


def render_chart_02_latencies(rows, out_path):
    img, draw = _new_canvas(3200, 2000)
    _draw_header(
        draw, 3200,
        "Hình 2. So sánh độ trễ Mean và P95 (API, Consumer Duration và End-to-End)",
        "Không che giấu trường hợp Improved chậm hơn Baseline — các yếu tố có thể ảnh hưởng: Powertools I/O, khác biệt kiến trúc và cold start",
    )
    _draw_legend(draw, 110, 210, [
        ("Baseline Mean", PALETTE["baseline"]),
        ("Baseline P95", PALETTE["baseline_light"]),
        ("Improved Mean", PALETTE["improved"]),
        ("Improved P95", PALETTE["improved_light"]),
    ])
    by_g = {r["group"]: r for r in rows}
    b10, i10, b100, i100 = by_g["baseline-10"], by_g["improved-10"], by_g["baseline-100"], by_g["improved-100"]

    # Panel 1: 10 events
    draw.text((190, 290), "Workload 10 events (Cold starts: Base 4 vs Imp 5)", fill=PALETTE["text"], font=_load_font(33, bold=True))
    _draw_grouped_bars(
        draw, (190, 390, 1520, 1730),
        ["API\nResponse", "Consumer\nDuration", "End-to-End\n(client→app)"],
        [
            ("Base Mean", [b10["apiLatencyMeanMs"], b10["consumerDurationMeanMs"], b10["endToEndMeanMs"]], PALETTE["baseline"]),
            ("Base P95", [b10["apiLatencyP95Ms"], b10["consumerDurationP95Ms"], b10["endToEndP95Ms"]], PALETTE["baseline_light"]),
            ("Imp Mean", [i10["apiLatencyMeanMs"], i10["consumerDurationMeanMs"], i10["endToEndMeanMs"]], PALETTE["improved"]),
            ("Imp P95", [i10["apiLatencyP95Ms"], i10["consumerDurationP95Ms"], i10["endToEndP95Ms"]], PALETTE["improved_light"]),
        ],
        y_max=2800, y_ticks=7, unit_label="ms", decimals=0,
    )

    # Panel 2: 100 events
    draw.text((1730, 290), "Workload 100 events (Cold starts: Base 4 vs Imp 0)", fill=PALETTE["text"], font=_load_font(33, bold=True))
    _draw_grouped_bars(
        draw, (1730, 390, 3060, 1730),
        ["API\nResponse", "Consumer\nDuration", "End-to-End\n(client→app)"],
        [
            ("Base Mean", [b100["apiLatencyMeanMs"], b100["consumerDurationMeanMs"], b100["endToEndMeanMs"]], PALETTE["baseline"]),
            ("Base P95", [b100["apiLatencyP95Ms"], b100["consumerDurationP95Ms"], b100["endToEndP95Ms"]], PALETTE["baseline_light"]),
            ("Imp Mean", [i100["apiLatencyMeanMs"], i100["consumerDurationMeanMs"], i100["endToEndMeanMs"]], PALETTE["improved"]),
            ("Imp P95", [i100["apiLatencyP95Ms"], i100["consumerDurationP95Ms"], i100["endToEndP95Ms"]], PALETTE["improved_light"]),
        ],
        y_max=500, y_ticks=5, unit_label="ms", decimals=0,
    )

    # Callout highlighting Improved slower than Baseline on Consumer Duration
    f_note = _load_font(25, bold=True)
    draw.rounded_rectangle([540, 420, 1480, 505], radius=10, fill="#FFFBEB", outline=PALETTE["warning"], width=3)
    draw.text((565, 434), "Lưu ý: Consumer Mean +108% & E2E Mean +50% (chậm hơn)", fill="#92400E", font=f_note)
    draw.text((565, 466), "có thể do Idempotency I/O, 1 retry INPROGRESS & cold start.", fill="#92400E", font=_load_font(21))

    draw.rounded_rectangle([2080, 420, 3020, 505], radius=10, fill="#FFFBEB", outline=PALETTE["warning"], width=3)
    draw.text((2105, 434), "Lưu ý: Consumer Mean +32% (P95 +83%) chậm hơn Baseline;", fill="#92400E", font=f_note)
    draw.text((2105, 466), "API/E2E thấp hơn có thể chịu ảnh hưởng từ 0 cold start & n=1.", fill="#92400E", font=_load_font(21))

    _draw_footer(
        draw, 3200, 2000,
        "Nguồn: summary.json (latenciesMs). Consumer Duration là độ trễ theo invocation; P95 nội suy tuyến tính; E2E (client→app) có thể chịu lệch đồng hồ.",
    )
    _save_chart(img, out_path)


def render_chart_03_attempts_errors_retries(rows, out_path):
    img, draw = _new_canvas(3200, 1950)
    _draw_header(
        draw, 3200,
        "Hình 3. Lambda Invocations, Processing Attempts, Cold Starts, Errors, Retries và DLQ",
        "Giá trị thiếu (Baseline recordAttempts) giữ nguyên N/A thay vì 0; Improved-10 phát sinh 1 retry IdempotencyAlreadyInProgressError",
    )
    _draw_legend(draw, 110, 210, [
        ("Lambda Invocations", PALETTE["baseline"]),
        ("Record Attempts (EMF)", PALETTE["improved"]),
        ("Cold Starts", PALETTE["purple"]),
        ("Errors", PALETTE["danger"]),
        ("Retries", PALETTE["warning"]),
        ("DLQ Visible", PALETTE["slate"]),
    ])
    _draw_grouped_bars(
        draw, (190, 340, 3060, 1680),
        [
            "Baseline 10\n(recordAttempts = N/A)",
            "Improved 10\n(1 retry phục hồi)",
            "Baseline 100\n(recordAttempts = N/A)",
            "Improved 100\n(0 error, 0 retry)",
        ],
        [
            ("Invocations", [r["lambdaInvocations"] for r in rows], PALETTE["baseline"]),
            ("Attempts", [r["processingAttempts"] for r in rows], PALETTE["improved"]),
            ("Cold Starts", [r["lambdaColdStarts"] for r in rows], PALETTE["purple"]),
            ("Errors", [r["errors"] for r in rows], PALETTE["danger"]),
            ("Retries", [r["retries"] for r in rows], PALETTE["warning"]),
            ("DLQ", [r["dlqVisible"] for r in rows], PALETTE["slate"]),
        ],
        y_max=120, y_ticks=6, unit_label="Số lượng", decimals=0,
    )

    f_note = _load_font(25, bold=True)
    draw.rounded_rectangle([870, 370, 1630, 455], radius=10, fill="#FEF3C7", outline=PALETTE["warning"], width=3)
    draw.text((895, 384), "Improved 10: 1 lỗi IdempotencyAlreadyInProgressError", fill="#92400E", font=f_note)
    draw.text((895, 417), "→ SQS tự retry thành công ở attempt 2 (0 duplicate, 0 DLQ).", fill="#92400E", font=_load_font(21))

    _draw_footer(
        draw, 3200, 1950,
        "Nguồn: summary.json & improved-10/consumer-diagnostics.json. Baseline không phát EMF và log lỗi không có orderId nên recordAttempts = null (N/A).",
    )
    _save_chart(img, out_path)


def render_chart_04_concurrency(rows, out_path):
    img, draw = _new_canvas(3200, 1950)
    _draw_header(
        draw, 3200,
        "Hình 4. Reserved Concurrency so với Observed Peak Concurrency (CloudWatch)",
        "Tách riêng API Lambda và Consumer Lambda — tuyệt đối KHÔNG cộng hai giá trị Maximum thành peak toàn hệ thống",
    )
    _draw_legend(draw, 110, 210, [
        ("API Reserved (2)", PALETTE["baseline_light"]),
        ("API Observed Max", PALETTE["baseline"]),
        ("Consumer Reserved (5)", PALETTE["improved_light"]),
        ("Consumer Observed Max", PALETTE["improved"]),
    ])
    _draw_grouped_bars(
        draw, (190, 350, 3060, 1660),
        ["Baseline 10", "Improved 10", "Baseline 100", "Improved 100"],
        [
            ("API Res", [r["apiReservedConcurrency"] for r in rows], PALETTE["baseline_light"]),
            ("API Max", [r["apiObservedMaxConcurrency"] for r in rows], PALETTE["baseline"]),
            ("Con Res", [r["consumerReservedConcurrency"] for r in rows], PALETTE["improved_light"]),
            ("Con Max", [r["consumerObservedMaxConcurrency"] for r in rows], PALETTE["improved"]),
        ],
        y_max=6, y_ticks=6, unit_label="Executions", decimals=0,
    )

    # Dashed Learner Lab total cap annotation note (total reserved = 7 <= 10)
    draw.rounded_rectangle([1940, 380, 3020, 470], radius=10, fill="#EFF6FF", outline=PALETTE["baseline"], width=3)
    draw.text((1968, 394), "Tổng Reserved Concurrency dự án: 2 + 5 = 7 (giới hạn Lab: 10)", fill=PALETTE["baseline"], font=_load_font(26, bold=True))
    draw.text((1968, 429), "Throttles quan sát trên cả 4 lượt benchmark: API = 0, Consumer = 0.", fill=PALETTE["axis"], font=_load_font(22))

    _draw_footer(
        draw, 3200, 1950,
        "Nguồn: cloudwatch_metrics.json (AWS/Lambda ConcurrentExecutions, Statistic=Maximum, Period=60s). Hai giá trị Maximum có thể xảy ra ở thời điểm khác nhau.",
    )
    _save_chart(img, out_path)


def render_chart_05_costs(run_costs, sims, cw_fixed_monthly, out_path):
    img, draw = _new_canvas(3200, 2000)
    _draw_header(
        draw, 3200,
        "Hình 5. Ước tính chi phí AWS (us-east-1) và mô phỏng theo quy mô tháng",
        "Đơn giá chính thức AWS us-east-1 tra cứu 25/12/2026 (trước Free Tier) — KHÔNG phải hóa đơn thực tế Cost Explorer",
    )

    # Panel left: Stacked bar for 100-event variable cost (in micro-dollars / cents? Use milli-dollars: 1 mUSD = $0.001)
    by_g = {c["group"]: c for c in run_costs}
    c_b100, c_i100 = by_g["baseline-100"], by_g["improved-100"]

    draw.text((170, 240), "A. Cơ cấu biến phí ước tính cho 100 events (mUSD)", fill=PALETTE["text"], font=_load_font(33, bold=True))
    comp_defs = [
        ("Lambda (req + dur)", "lambdaRequestsUsd", "lambdaDurationUsd", PALETTE["baseline"]),
        ("API Gateway HTTP", "apiGatewayUsd", None, PALETTE["teal"]),
        ("SQS Standard", "sqsUsd", None, PALETTE["purple"]),
        ("DynamoDB On-Demand", "dynamodbUsd", None, PALETTE["warning"]),
        ("CloudWatch Logs", "cloudwatchLogsUsd", None, PALETTE["danger"]),
    ]
    _draw_legend(draw, 170, 300, [(lbl, col) for lbl, _, _, col in comp_defs[:3]])
    _draw_legend(draw, 170, 345, [(lbl, col) for lbl, _, _, col in comp_defs[3:]])

    x0, y0, x1, y1 = 200, 440, 1460, 1690
    pw, ph = x1 - x0, y1 - y0
    y_max_m = 0.60  # milli-USD ($0.0006)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=8, fill=PALETTE["panel"])
    f_tick = _load_font(24)
    for i in range(7):
        val = y_max_m * i / 6
        yy = y1 - (val / y_max_m) * ph
        draw.line([(x0, yy), (x1, yy)], fill=PALETTE["grid"], width=2)
        lbl = f"{val:.2f}"
        tw, th = _text_size(draw, lbl, f_tick)
        draw.text((x0 - tw - 16, yy - th / 2), lbl, fill=PALETTE["muted"], font=f_tick)
    draw.text((x0 - 20, y0 - 42), "mUSD ($0.001)", fill=PALETTE["axis"], font=_load_font(23, bold=True))
    draw.line([(x0, y1), (x1, y1)], fill=PALETTE["axis"], width=3)
    draw.line([(x0, y0), (x0, y1)], fill=PALETTE["axis"], width=3)

    f_val = _load_font(25, bold=True)
    f_cat = _load_font(28, bold=True)
    for ci, (cname, cobj) in enumerate((("Baseline\n100 events", c_b100), ("Improved\n100 events", c_i100))):
        bx0 = x0 + (0.28 + ci * 0.44) * pw - 135
        bx1 = bx0 + 270
        cur_y = y1
        for _, k1, k2, col in comp_defs:
            usd = cobj[k1] + (cobj[k2] if k2 else 0.0)
            m_usd = usd * 1000.0
            bh = (m_usd / y_max_m) * ph
            if bh >= 1:
                draw.rectangle([bx0, cur_y - bh, bx1, cur_y], fill=col)
                cur_y -= bh
        tot_m = cobj["variableTotalUsd"] * 1000.0
        txt = f"{tot_m:.3f} mUSD\n(${cobj['variableTotalUsd']:.6f})"
        lines = txt.split("\n")
        for li, line in enumerate(lines):
            tw, th = _text_size(draw, line, f_val)
            draw.text(((bx0 + bx1 - tw) / 2, cur_y - 72 + li * 31), line, fill=PALETTE["text"], font=f_val)
        for li, line in enumerate(cname.split("\n")):
            tw, _ = _text_size(draw, line, f_cat)
            draw.text(((bx0 + bx1 - tw) / 2, y1 + 16 + li * 34), line, fill=PALETTE["text"], font=f_cat)

    # Panel right: Monthly scaling simulation (USD)
    draw.text((1680, 240), "B. Mô phỏng chi phí tháng (30% duplicate, trước Free Tier)", fill=PALETTE["text"], font=_load_font(33, bold=True))
    _draw_legend(draw, 1680, 305, [
        ("Baseline (biến phí)", PALETTE["baseline"]),
        ("Improved (biến phí)", PALETTE["improved"]),
        ("Improved (+CW cố định $5.30)", PALETTE["warning"]),
    ])

    vols = [10_000, 100_000, 1_000_000]
    sim_map = {(s["monthlyEvents"], s["variant"]): s for s in sims}
    b_vals = [sim_map[(v, "baseline")]["variableTotalUsd"] for v in vols]
    i_var = [sim_map[(v, "improved")]["variableTotalUsd"] for v in vols]
    i_tot = [sim_map[(v, "improved")]["grandTotalBeforeFreeTierUsd"] for v in vols]

    _draw_grouped_bars(
        draw, (1710, 440, 3060, 1690),
        ["10K events\n/ tháng", "100K events\n/ tháng", "1M events\n/ tháng"],
        [
            ("Base", b_vals, PALETTE["baseline"]),
            ("Imp var", i_var, PALETTE["improved"]),
            ("Imp tot", i_tot, PALETTE["warning"]),
        ],
        y_max=_nice_max(i_tot, floor=10.0), y_ticks=5, unit_label="USD/tháng", decimals=2,
    )

    # Callout explaining CW fixed cost dominance at low volume
    draw.rounded_rectangle([1740, 470, 2600, 560], radius=10, fill="#FFFBEB", outline=PALETTE["warning"], width=3)
    draw.text((1765, 484), f"Định phí CloudWatch: ${cw_fixed_monthly:.2f}/tháng", fill="#92400E", font=_load_font(25, bold=True))
    draw.text((1765, 518), "(7 custom metrics $2.10 + 1 dashboard $3.00 + 2 alarms $0.20)", fill="#92400E", font=_load_font(21))

    _draw_footer(
        draw, 3200, 2000,
        "Lưu ý: Biến phí ước tính trước Free Tier (SQS không batching, CW log bytes là proxy; chưa gồm empty polling, truy vấn CW, data transfer và Cost Explorer).",
    )
    _save_chart(img, out_path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE_DIR)
    parser.add_argument("--archive", type=Path, default=None, help="Tùy chọn: đọc exact backup metrics từ W4-01-final-evidence.tar.gz")
    parser.add_argument("--expected-sha256", default=None)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--pricing-date", default=PRICING_US_EAST_1["lookupDate"])
    args = parser.parse_args()

    out_dir = args.out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    pricing = dict(PRICING_US_EAST_1)
    pricing["lookupDate"] = args.pricing_date

    backup_map = dict(OBSERVED_BACKUP_MEASUREMENTS)
    backup_source = "embedded_from_W4-01-final-evidence.tar.gz_resource_backups"
    if args.archive is not None:
        extracted = _extract_backup_metrics_from_archive(args.archive, expected_sha256=args.expected_sha256)
        backup_map.update(extracted)
        backup_source = f"direct_from_archive:{args.archive.name}"

    rows, summaries, comparisons = load_benchmark_rows(args.evidence_dir)
    run_costs = [_compute_run_cost(r, backup_map[r["group"]], pricing) for r in rows]
    sims, cw_fixed_monthly = _compute_monthly_simulations(backup_map, pricing)

    try:
        source_ev_display = args.evidence_dir.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        source_ev_display = args.evidence_dir.name

    bench_fields = list(rows[0].keys())
    write_csv(out_dir / "benchmark_summary.csv", bench_fields, rows)
    (out_dir / "benchmark_summary.json").write_text(
        json.dumps({
            "task": "W4-02",
            "sourceEvidenceDir": source_ev_display,
            "consumerDurationMetricDefinition": "per-invocation latency (Lambda REPORT Duration)",
            "doNotSumFunctionMaxima": True,
            "missingValuesPreservedAsNull": True,
            "groups": rows,
            "comparisons": {
                k: {
                    "improvementRatioEligible": v["improvementRatioEligible"],
                    "duplicateSideEffectReductionPct": v["duplicateSideEffectReductionPct"],
                    "intentionalArchitecturalDiffs": v["intentionalArchitecturalDiffs"],
                    "unintendedConfigDiffs": v["unintendedConfigDiffs"],
                }
                for k, v in comparisons.items()
            },
        }, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    cost_payload = {
        "task": "W4-03",
        "pricing": pricing,
        "pricingSources": [
            {
                "service": "AWS Lambda (Requests & x86_64 Duration)",
                "region": "us-east-1",
                "url": "https://aws.amazon.com/lambda/pricing/",
                "lookupDate": pricing["lookupDate"],
            },
            {
                "service": "Amazon API Gateway HTTP API",
                "region": "us-east-1",
                "url": "https://aws.amazon.com/api-gateway/pricing/",
                "lookupDate": pricing["lookupDate"],
            },
            {
                "service": "Amazon SQS Standard",
                "region": "us-east-1",
                "url": "https://aws.amazon.com/sqs/pricing/",
                "lookupDate": pricing["lookupDate"],
            },
            {
                "service": "Amazon DynamoDB On-Demand (WRU/RRU/Storage)",
                "region": "us-east-1",
                "url": "https://aws.amazon.com/dynamodb/pricing/on-demand/",
                "lookupDate": pricing["lookupDate"],
            },
            {
                "service": "Amazon CloudWatch (Logs, Custom Metrics, Dashboard, Alarms)",
                "region": "us-east-1",
                "url": "https://aws.amazon.com/cloudwatch/pricing/",
                "lookupDate": pricing["lookupDate"],
            },
        ],
        "methodologyNotes": {
            "dynamodb": (
                "Theo @aws-lambda-powertools/idempotency@2.37.0 "
                "(node_modules/@aws-lambda-powertools/idempotency/lib/cjs/persistence/DynamoDBPersistenceLayer.js:164-199), "
                "_putRecord() dùng PutItemCommand với ConditionExpression và ReturnValuesOnConditionCheckFailure='ALL_OLD'. "
                "Do đó duplicate cache hit tiêu tốn 1 WRU cho conditional PutItem thất bại và trả bản ghi COMPLETED trực tiếp "
                "từ error.Item (0 RRU ở nhánh cache hit chuẩn). Mỗi unique order tốn 3 WRUs (INPROGRESS + Orders + COMPLETED). "
                "DynamoDB TTL deletion (expiration) miễn phí ($0); fallback findById chỉ chạy khi post-write crash retry. "
                "Mô phỏng storage chỉ là kịch bản dung lượng một tháng, chưa tính tích lũy Orders qua nhiều tháng; "
                "TTL 24h là thời điểm đủ điều kiện hết hạn, không bảo đảm xóa tức thời (1/30 tháng chỉ là xấp xỉ steady-state)."
            ),
            "lambda": (
                "Dùng Billed Duration thực tế từ REPORT logs trong CloudWatch (đã bao gồm Init Duration khi xảy ra cold start). "
                "256 MB = 0.25 GB; kiến trúc x86_64."
            ),
            "sqs": (
                "Mô hình giả định 3 requests/message (Send + Receive + Delete) theo kịch bản KHÔNG batching (non-batching assumption); "
                "+2 requests mỗi retry là ước tính, không phải số request billing thực tế từ AWS."
            ),
            "cloudwatchLogs": (
                "cloudwatchLogBytes là proxy tính từ tổng độ dài UTF-8 của trường log message trong raw backup, "
                "KHÔNG phải billed ingestion bytes đã xác minh của CloudWatch Logs (chưa tính overhead đóng gói/metadata nếu có). "
                "Ước tính từng lượt benchmark chỉ tính ingestion proxy và chưa tính storage vì phụ thuộc chính sách retention và thời lượng lưu trữ thực tế. "
                "Mô phỏng tháng áp đơn giá ingestion ($0.50/GB) và 1 tháng storage ($0.03/GB-month) lên log bytes chưa nén làm proxy, "
                "KHÔNG phải dung lượng nén thực tế đã đo trên AWS."
            ),
            "excludedCosts": [
                "SQS empty-receive polling khi Event Source Mapping được giữ Enabled ở trạng thái nhàn rỗi",
                "Các truy vấn CloudWatch API (GetMetricStatistics/FilterLogEvents) và Logs Insights",
                "Các lần retry phát sinh ngoài giả định của mô hình",
                "Chi phí data transfer (nếu có)",
                "Tích lũy lưu trữ DynamoDB Orders qua nhiều tháng và độ trễ xóa nền của TTL",
            ],
        },
        "backupMetricsSource": backup_source,
        "costExplorerVerified": False,
        "observedLabBudgetStart": (
            "Used $0.1 of $50 (ghi nhận từ evidence/week-04/W4-01/01-w4-01-lab-budget.png; "
            "số lũy kế Learner Lab, đã khôi phục công khai theo xác nhận chủ repository)"
        ),
        "cloudwatchFixedMonthlyUsd": cw_fixed_monthly,
        "benchmarkRunCostEstimates": run_costs,
        "monthlySimulationsBeforeFreeTier": sims,
        "note": (
            "Chi phí ước tính trước Free Tier từ giá công bố AWS us-east-1 và số đo thực tế; "
            "KHÔNG phải hóa đơn AWS Cost Explorer. Giảm 100% duplicate side effects không đồng nghĩa giảm 100% chi phí hạ tầng."
        ),
    }
    (out_dir / "cost_analysis_summary.json").write_text(
        json.dumps(cost_payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    write_csv(out_dir / "cost_simulation.csv", list(sims[0].keys()), sims)

    render_chart_01_side_effects(rows, out_dir / "chart_01_side_effects_comparison.png")
    render_chart_02_latencies(rows, out_dir / "chart_02_latency_mean_p95.png")
    render_chart_03_attempts_errors_retries(rows, out_dir / "chart_03_attempts_errors_retries.png")
    render_chart_04_concurrency(rows, out_dir / "chart_04_concurrency_reserved_vs_observed.png")
    render_chart_05_costs(run_costs, sims, cw_fixed_monthly, out_dir / "chart_05_cost_breakdown_and_scaling.png")

    print(f"W4-02/W4-03 ARTIFACTS GENERATED: {out_dir}")
    for p in sorted(out_dir.iterdir()):
        print(f"  {p.name}: {p.stat().st_size} bytes")


if __name__ == "__main__":
    main()
