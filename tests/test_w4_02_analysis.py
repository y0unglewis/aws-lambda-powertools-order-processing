"""Kiểm thử local cho scripts/generate_w4_02_charts.py (không gọi AWS thật)."""
import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from scripts import generate_w4_02_charts as gen

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class W402AnalysisTests(unittest.TestCase):
    def test_load_benchmark_rows_preserves_none_and_real_values(self):
        self.assertTrue(gen.DEFAULT_EVIDENCE_DIR.is_dir(), "Thiếu evidence/week-04/W4-01/raw")
        rows, _, comps = gen.load_benchmark_rows(gen.DEFAULT_EVIDENCE_DIR)
        self.assertEqual([r["group"] for r in rows], list(gen.BENCHMARK_ORDER))
        by_g = {r["group"]: r for r in rows}

        # Baseline recordAttempts PHẢI giữ None, không thay bằng 0.
        self.assertIsNone(by_g["baseline-10"]["processingAttempts"])
        self.assertIsNone(by_g["baseline-100"]["processingAttempts"])
        self.assertIsNone(by_g["baseline-10"]["emfProcessingDurationMeanMs"])
        self.assertIsNone(by_g["improved-100"]["emfOrderErrors"])

        # Side effects thực tế & duplicate reduction 100%.
        self.assertEqual(by_g["baseline-10"]["duplicateSideEffects"], 3)
        self.assertEqual(by_g["improved-10"]["duplicateSideEffects"], 0)
        self.assertEqual(by_g["baseline-100"]["duplicateSideEffects"], 30)
        self.assertEqual(by_g["improved-100"]["duplicateSideEffects"], 0)
        self.assertEqual(by_g["improved-10"]["errors"], 1)
        self.assertEqual(by_g["improved-10"]["retries"], 1)

        # Compare eligibility và tách biệt diffs.
        self.assertTrue(comps["compare-10"]["improvementRatioEligible"])
        self.assertTrue(comps["compare-100"]["improvementRatioEligible"])
        self.assertEqual(comps["compare-100"]["unintendedConfigDiffs"], [])

    def test_cost_formulas_and_artifact_generation(self):
        rows, _, _ = gen.load_benchmark_rows(gen.DEFAULT_EVIDENCE_DIR)
        by_g = {r["group"]: r for r in rows}
        c_b100 = gen._compute_run_cost(by_g["baseline-100"], gen.OBSERVED_BACKUP_MEASUREMENTS["baseline-100"], gen.PRICING_US_EAST_1)
        c_i10 = gen._compute_run_cost(by_g["improved-10"], gen.OBSERVED_BACKUP_MEASUREMENTS["improved-10"], gen.PRICING_US_EAST_1)
        c_i100 = gen._compute_run_cost(by_g["improved-100"], gen.OBSERVED_BACKUP_MEASUREMENTS["improved-100"], gen.PRICING_US_EAST_1)

        # Theo DynamoDBPersistenceLayer.js:164-199 (ReturnValuesOnConditionCheckFailure='ALL_OLD'):
        # duplicate cache hit vẫn tốn 1 WRU cho conditional PutItem thất bại và trả bản ghi qua error.Item (0 RRU).
        self.assertEqual(c_b100["dynamodbWrusEstimated"], 100)
        self.assertEqual(c_b100["dynamodbRrusEstimated"], 0)
        self.assertEqual(c_i10["dynamodbWrusEstimated"], 25)
        self.assertEqual(c_i10["dynamodbRrusEstimated"], 0)
        self.assertEqual(c_i100["dynamodbWrusEstimated"], 240)
        self.assertEqual(c_i100["dynamodbRrusEstimated"], 0)
        self.assertGreater(c_i100["cloudwatchLogBytes"], c_b100["cloudwatchLogBytes"])
        self.assertGreater(c_i100["variableTotalUsd"], c_b100["variableTotalUsd"])

        sims, cw_fixed = gen._compute_monthly_simulations(gen.OBSERVED_BACKUP_MEASUREMENTS, gen.PRICING_US_EAST_1)
        self.assertAlmostEqual(cw_fixed, 5.30, places=2)
        self.assertEqual(len(sims), 6)
        imp_1m = next(s for s in sims if s["monthlyEvents"] == 1_000_000 and s["variant"] == "improved")
        expected_storage_gb = (
            700_000 * gen.OBSERVED_BACKUP_MEASUREMENTS["avgOrdersItemBytes"]
            + (700_000 / 30.0) * gen.OBSERVED_BACKUP_MEASUREMENTS["avgIdempotencyItemBytes"]
        ) / (1024 ** 3)
        expected_ddb_1m = (2_400_000 / 1e6) * gen.PRICING_US_EAST_1["dynamodbWruPerMillion"] + expected_storage_gb * gen.PRICING_US_EAST_1["dynamodbStoragePerGbMonth"]
        self.assertAlmostEqual(imp_1m["dynamodbUsd"], round(expected_ddb_1m, 6), places=6)

        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            gen.write_csv(out / "benchmark_summary.csv", list(rows[0].keys()), rows)
            with open(out / "benchmark_summary.csv", encoding="utf-8") as fh:
                parsed = list(csv.DictReader(fh))
            self.assertEqual(len(parsed), 4)
            # Đảm bảo Baseline processingAttempts để trống chứ KHÔNG ghi "0".
            self.assertEqual(parsed[0]["processingAttempts"], "")
            self.assertEqual(parsed[2]["processingAttempts"], "")

            if gen.HAS_PIL:
                chart_paths = [
                    out / "chart_01_side_effects_comparison.png",
                    out / "chart_02_latency_mean_p95.png",
                    out / "chart_03_attempts_errors_retries.png",
                    out / "chart_04_concurrency_reserved_vs_observed.png",
                    out / "chart_05_cost_breakdown_and_scaling.png",
                ]
                gen.render_chart_01_side_effects(rows, chart_paths[0])
                gen.render_chart_02_latencies(rows, chart_paths[1])
                gen.render_chart_03_attempts_errors_retries(rows, chart_paths[2])
                gen.render_chart_04_concurrency(rows, chart_paths[3])
                gen.render_chart_05_costs([c_b100, c_i100], sims, cw_fixed, chart_paths[4])
                for cp in chart_paths:
                    self.assertTrue(cp.is_file())
                    data = cp.read_bytes()
                    self.assertTrue(data.startswith(PNG_MAGIC))
                    self.assertGreater(len(data), 10_000)

    def test_cross_platform_font_loader_without_windows_fonts(self):
        if not gen.HAS_PIL:
            self.skipTest("Pillow chưa được cài đặt")
        orig_is_file = Path.is_file
        orig_truetype = gen.ImageFont.truetype

        def fake_no_win_fonts(path_obj):
            if str(path_obj).lower().startswith(r"c:\windows\fonts"):
                return False
            return orig_is_file(path_obj)

        def fake_truetype(font=None, *args, **kwargs):
            # Giả lập không có system TTF (vẫn cho phép BytesIO nội bộ của Pillow load_default)
            if isinstance(font, (str, Path)):
                raise OSError("no system font")
            return orig_truetype(font, *args, **kwargs)

        with mock.patch.object(Path, "is_file", autospec=True, side_effect=fake_no_win_fonts), \
             mock.patch.object(gen.ImageFont, "truetype", side_effect=fake_truetype):
            f_reg = gen._load_font(24)
            f_bold = gen._load_font(24, bold=True)
            f_ital = gen._load_font(24, italic=True)
            self.assertIsNotNone(f_reg)
            self.assertIsNotNone(f_bold)
            self.assertIsNotNone(f_ital)

    def test_load_font_skips_unreadable_existing_font_file(self):
        if not gen.HAS_PIL:
            self.skipTest("Pillow chưa được cài đặt")
        orig_truetype = gen.ImageFont.truetype

        def fake_unreadable_file(font=None, *args, **kwargs):
            if isinstance(font, (str, Path)):
                raise OSError("unreadable font file")
            return orig_truetype(font, *args, **kwargs)

        with mock.patch.object(Path, "is_file", autospec=True, return_value=True), \
             mock.patch.object(gen.ImageFont, "truetype", side_effect=fake_unreadable_file):
            f_reg = gen._load_font(24)
            f_bold = gen._load_font(24, bold=True)
            self.assertIsNotNone(f_reg)
            self.assertIsNotNone(f_bold)

    def test_generated_summaries_have_no_personal_paths_and_updated_methodology(self):
        bench_text = (gen.DEFAULT_OUT_DIR / "benchmark_summary.json").read_text(encoding="utf-8")
        cost_text = (gen.DEFAULT_OUT_DIR / "cost_analysis_summary.json").read_text(encoding="utf-8")
        for label, txt in (("benchmark_summary.json", bench_text), ("cost_analysis_summary.json", cost_text)):
            self.assertNotIn("D:\\\\", txt, f"{label} chứa đường dẫn cá nhân")
            self.assertNotIn("C:\\Users\\", txt, f"{label} chứa đường dẫn cá nhân")

        bench_json = json.loads(bench_text)
        self.assertEqual(bench_json["sourceEvidenceDir"], "evidence/week-04/W4-01/raw")
        self.assertIn("per-invocation", bench_json["consumerDurationMetricDefinition"])

        cost_json = json.loads(cost_text)
        self.assertEqual(len(cost_json["pricingSources"]), 5)
        self.assertNotIn("$1e-8", cost_text)
        self.assertGreaterEqual(len(cost_json["methodologyNotes"]["excludedCosts"]), 4)
        self.assertIn("không batching", cost_json["methodologyNotes"]["sqs"].lower())
        self.assertIn("proxy", cost_json["methodologyNotes"]["cloudwatchLogs"].lower())
        self.assertIn("log bytes chưa nén làm proxy", cost_json["methodologyNotes"]["cloudwatchLogs"].lower())
        self.assertIn("không bảo đảm xóa tức thời", cost_json["methodologyNotes"]["dynamodb"].lower())


if __name__ == "__main__":
    unittest.main()
