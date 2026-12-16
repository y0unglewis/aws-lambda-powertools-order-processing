#!/usr/bin/env python3
"""Cập nhật bốn mốc tiến độ hiện có và kiểm tra liên kết Issue, không tạo trùng.
Cần gh CLI đã đăng nhập với quyền ghi Issue. Không truy cập AWS.
"""
import json
import os
import re
import subprocess

REPO = "y0unglewis/aws-lambda-powertools-order-processing"
TITLES = ["Tuần 1 - Nền tảng", "Tuần 2 - Baseline và Powertools",
          "Tuần 3 - Độ tin cậy", "Tuần 4 - Đánh giá và nộp bài"]
OLD_TITLES = ["Week 1 - Foundation", "Week 2 - Baseline",
              "Week 3 - Reliability", "Week 4 - Evaluation and Submission"]
# GitHub chuẩn hóa hạn mốc tiến độ về ngày UTC; không phải giờ đóng form.
DUE_DATES = ["2026-12-11T00:00:00Z", "2026-12-18T00:00:00Z",
             "2026-12-25T00:00:00Z", "2027-01-01T00:00:00Z"]


def api(path, *args):
    result = subprocess.run(["gh", "api", path, *args], check=True,
                            capture_output=True, text=True)
    return json.loads(result.stdout) if result.stdout.strip() else None


def pages(path):
    return [item for page in api(path, "--paginate", "--slurp") for item in page]


def main():
    if os.environ.get("GITHUB_REPOSITORY", REPO) != REPO:
        raise SystemExit("Unexpected repository; refusing to modify metadata")
    prefix = f"repos/{REPO}"
    milestones = {m["title"]: m for m in pages(f"{prefix}/milestones?state=all&per_page=100")}
    numbers = {}
    # Tên tiếng Việt trước khi điều chỉnh kế hoạch tuần 2.
    prior_titles = {2: "Tuần 2 - Phiên bản cơ sở"}
    for week, (title, old_title, due_date) in enumerate(zip(TITLES, OLD_TITLES, DUE_DATES), 1):
        aliases = {title, old_title, prior_titles.get(week)}
        matches = [milestones[name] for name in aliases if name in milestones]
        if len(matches) > 1:
            raise SystemExit("Trùng mốc tiến độ; cần kiểm tra thủ công")
        milestone = matches[0] if matches else None
        if not milestone:
            raise SystemExit("Thiếu mốc tiến độ; không tự tạo thêm")
        number = milestone["number"]
        if number != week:
            raise SystemExit("Mã mốc tiến độ không khớp; cần kiểm tra thủ công")
        description = "Hạn báo cáo tuần theo lịch giảng viên; giờ đóng form chưa xác nhận."
        if milestone["title"] != title or (milestone.get("due_on") or "")[:10] != due_date[:10] or milestone.get("description") != description:
            api(f"{prefix}/milestones/{number}", "--method", "PATCH",
                "-f", f"title={title}", "-f", f"due_on={due_date}",
                "-f", f"description={description}")
        updated = api(f"{prefix}/milestones/{number}")
        if updated["title"] != title or (updated.get("due_on") or "")[:10] != due_date[:10]:
            raise SystemExit("Không xác minh được mốc tiến độ")
        numbers[week] = number
    issues = pages(f"{prefix}/issues?state=all&per_page=100")
    count = 0
    for issue in issues:
        match = re.match(r"^\[W([1-4])-\d{2}\]", issue["title"])
        if "pull_request" in issue or not match:
            continue
        desired = numbers[int(match[1])]
        current = (issue.get("milestone") or {}).get("number")
        if current is not None and current != desired:
            raise SystemExit(f"Issue #{issue['number']} has a different milestone; review manually")
        if current != desired:
            api(f"{prefix}/issues/{issue['number']}", "--method", "PATCH", "-F", f"milestone={desired}")
        count += 1
    print(f"Đã xác minh {count} nhiệm vụ thuộc bốn mốc tiến độ")
    if count != 35:
        raise SystemExit("Expected 35 task issues; review repository")


if __name__ == "__main__":
    main()
