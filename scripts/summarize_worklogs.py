"""Tổng hợp các phiên làm việc đã xác nhận; không truy cập mạng hoặc AWS."""
import argparse
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = re.compile(r"week-0([1-4])-([A-Za-z0-9-]+)\.md$")
HEADER = ["Mã phiên", "Ngày", "Mã nhiệm vụ", "Phút thực tế", "Công việc", "Minh chứng"]


def read_sessions(path, valid_tasks, seen):
    text = path.read_text(encoding="utf-8")
    section = re.search(r"^## Phiên làm việc\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not section:
        raise ValueError(f"{path.name}: missing Sessions section")
    rows = [line.strip().strip("|").split("|") for line in section.group(1).splitlines()
            if line.strip().startswith("|")]
    rows = [[cell.strip() for cell in row] for row in rows]
    if len(rows) < 2 or rows[0] != HEADER or len(rows[1]) != len(HEADER):
        raise ValueError(f"{path.name}: invalid Sessions header")
    for row in rows[2:]:
        if len(row) != len(HEADER):
            raise ValueError(f"{path.name}: expected six cells")
        sid, day, task_cell, minutes, work, evidence = row
        if not re.fullmatch(r"[A-Za-z0-9_-]+", sid) or sid in seen:
            raise ValueError(f"{path.name}: missing or duplicate session ID {sid!r}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
            raise ValueError(f"{path.name}: date must be YYYY-MM-DD")
        date.fromisoformat(day)
        tasks = tuple(task.strip() for task in task_cell.split(","))
        for task in tasks:
            if task not in valid_tasks:
                raise ValueError(f"{path.name}: unknown task {task!r}")
        if len(set(tasks)) != len(tasks):
            raise ValueError(f"{path.name}: duplicate task in session {sid!r}")
        if not re.fullmatch(r"[1-9][0-9]*", minutes) or int(minutes) > 1440:
            raise ValueError(f"{path.name}: invalid confirmed minutes {minutes!r}")
        if not work or not evidence:
            raise ValueError(f"{path.name}: work and evidence required")
        seen.add(sid)
        yield tasks, int(minutes)


def render(root):
    tasks = set(re.findall(r"^\| (W[1-4]-\d{2}) \|", (root / "docs/TASK_BREAKDOWN.md").read_text(encoding="utf-8"), re.M))
    if not tasks:
        raise ValueError("No valid task IDs found")
    weekly, per_task, seen = {}, defaultdict(int), set()
    logs = root / "docs/worklogs"
    for path in sorted(logs.glob("week-*.md")):
        match = FILE.fullmatch(path.name)
        if not match:
            raise ValueError(f"Invalid worklog filename: {path.name}")
        week, login = int(match[1]), match[2].lower()
        totals = weekly.setdefault(login, [0, 0, 0, 0])
        for session_tasks, minutes in read_sessions(path, tasks, seen):
            totals[week - 1] += minutes
            task = session_tasks[0] if len(session_tasks) == 1 else "MULTI-TASK"
            per_task[task, login] += minutes
    lines = ["# Tổng hợp giờ công", "",
             "Tự động tổng hợp từ các tệp nhật ký tuần. Chỉ tính phút thực tế đã xác nhận; 0 phút ghi nhận không có nghĩa là không làm việc. Mốc >=480 phút từng tuần.", "",
             "| Sinh viên | Tuần 1 | Tuần 2 | Tuần 3 | Tuần 4 | Tổng | Tuần đủ 8h |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for login, totals in sorted(weekly.items()):
        values = " | ".join(map(str, totals))
        lines.append(f"| {login} | {values} | {sum(totals)} | {sum(v >= 480 for v in totals)}/4 |")
    lines += ["", "## Theo nhiệm vụ (phút)", "",
              "MULTI-TASK gồm các phiên liên nhiệm vụ chưa có phân bổ phút. Mỗi phiên được tính một lần.",
              "", "| Mã nhiệm vụ | Sinh viên | Phút |", "|---|---|---:|"]
    for (task, login), minutes in sorted(per_task.items()):
        lines.append(f"| {task} | {login} | {minutes} |")
    lines += ["", f"Tổng phiên đã xác nhận: {len(seen)}.", "",
              "Các công việc thiếu ngày/giờ xem [mục chờ xác nhận](README.md#lưu-vết-các-mục-chờ-xác-nhận), không được cộng vào tổng.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    try:
        output = render(ROOT)
        target = ROOT / "docs/worklogs/SUMMARY.md"
        if args.write:
            target.write_text(output, encoding="utf-8")
            print("Updated", target.relative_to(ROOT))
        elif args.check:
            if target.read_text(encoding="utf-8") != output:
                parser.exit(1, "SUMMARY.md is stale; run --write\n")
            print("Worklog summary matches confirmed sessions.")
        else:
            print(output, end="")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
