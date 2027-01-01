import tempfile
import unittest
from pathlib import Path
from scripts.summarize_worklogs import render

HEADER = """## Phiên làm việc

| Mã phiên | Ngày | Mã nhiệm vụ | Phút thực tế | Công việc | Minh chứng |
|---|---|---|---:|---|---|
"""


class SummaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.logs = self.root / "docs/worklogs"
        self.logs.mkdir(parents=True)
        (self.root / "docs/TASK_BREAKDOWN.md").write_text(
            "| W1-01 | Task |\n| W1-02 | Other task |\n", encoding="utf-8"
        )

    def write(self, filename, rows=""):
        (self.logs / filename).write_text(HEADER + rows, encoding="utf-8")

    def test_empty(self):
        self.write("week-01-a.md")
        self.assertIn("| a | 0 | 0 | 0 | 0 | 0 | 0/4 |", render(self.root))

    def test_minutes_and_weeks(self):
        self.write("week-01-a.md", "| s1 | 2026-12-05 | W1-01 | 480 | Study | Notes |\n")
        self.write("week-02-a.md", "| s2 | 2026-12-12 | W1-01 | 60 | Review | PR |\n")
        self.write("week-01-b.md", "| s3 | 2026-12-05 | W1-01 | 30 | Study | Notes |\n")
        output = render(self.root)
        self.assertIn("| a | 480 | 60 | 0 | 0 | 540 | 1/4 |", output)
        self.assertIn("| b | 30 | 0 | 0 | 0 | 30 | 0/4 |", output)
        self.assertIn("| W1-01 | a | 540 |", output)

    def test_duplicate(self):
        row = "| same | 2026-12-05 | W1-01 | 60 | Study | Notes |\n"
        self.write("week-01-a.md", row)
        self.write("week-02-a.md", row)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            render(self.root)

    def test_counts_multi_task_sessions_once_without_allocating_minutes(self):
        self.write(
            "week-01-a.md",
            "| s1 | 2026-12-05 | W1-01 | 360 | Nghiên cứu | Ghi chú |\n"
            "| s2 | 2026-12-05 | W1-01, W1-02 | 60 | Rà soát | Minh chứng |\n"
            "| s3 | 2026-12-06 | W1-02,W1-01 | 60 | Kiểm thử | Nhật ký |\n",
        )
        output = render(self.root)
        self.assertIn("| a | 480 | 0 | 0 | 0 | 480 | 1/4 |", output)
        self.assertIn("| MULTI-TASK | a | 120 |", output)
        self.assertIn("| W1-01 | a | 360 |", output)
        self.assertNotIn("| W1-02 | a |", output)
        self.assertIn("Tổng phiên đã xác nhận: 3.", output)

    def test_rejects_duplicate_session_across_single_and_multi_task_rows(self):
        self.write("week-01-a.md", "| same | 2026-12-05 | W1-01 | 60 | Rà soát | Nhật ký |\n")
        self.write("week-02-a.md", "| same | 2026-12-12 | W1-01,W1-02 | 60 | Rà soát | Nhật ký |\n")
        with self.assertRaisesRegex(ValueError, "duplicate session ID"):
            render(self.root)

    def test_rejects_invalid_multi_task_lists(self):
        for tasks, error in (
            ("W1-01, W4-99", "unknown task"),
            ("W1-01,", "unknown task"),
            ("W1-01, W1-01", "duplicate task"),
        ):
            with self.subTest(tasks=tasks):
                self.write("week-01-a.md", f"| s1 | 2026-12-05 | {tasks} | 60 | Rà soát | Nhật ký |\n")
                with self.assertRaisesRegex(ValueError, error):
                    render(self.root)

    def test_unconfirmed_rejected(self):
        self.write("week-01-a.md", "| s1 | 2026-12-05 | W1-01 | TBD | Study | Notes |\n")
        with self.assertRaisesRegex(ValueError, "invalid confirmed minutes"):
            render(self.root)


if __name__ == "__main__":
    unittest.main()
