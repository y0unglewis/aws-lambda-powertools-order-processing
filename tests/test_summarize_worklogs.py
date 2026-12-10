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
        (self.root / "docs/TASK_BREAKDOWN.md").write_text("| W1-01 | Task |\n", encoding="utf-8")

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

    def test_unconfirmed_rejected(self):
        self.write("week-01-a.md", "| s1 | 2026-12-05 | W1-01 | TBD | Study | Notes |\n")
        with self.assertRaisesRegex(ValueError, "invalid confirmed minutes"):
            render(self.root)


if __name__ == "__main__":
    unittest.main()
