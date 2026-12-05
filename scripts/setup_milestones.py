#!/usr/bin/env python3
"""Idempotently create four repository milestones and attach existing task issues.
Requires an authenticated gh CLI with issues write permission. No AWS access.
"""
import json
import os
import re
import subprocess

REPO = "y0unglewis/aws-lambda-powertools-order-processing"
TITLES = ["Week 1 - Foundation", "Week 2 - Baseline",
          "Week 3 - Reliability", "Week 4 - Evaluation and Submission"]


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
    for week, title in enumerate(TITLES, 1):
        if title not in milestones:
            milestones[title] = api(f"{prefix}/milestones", "--method", "POST",
                                    "-f", f"title={title}",
                                    "-f", "description=Phase 1; due date pending lecturer confirmation")
        numbers[week] = milestones[title]["number"]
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
    print(f"Verified/assigned {count} task issues to four milestones")
    if count != 32:
        raise SystemExit("Expected 32 task issues; review repository")


if __name__ == "__main__":
    main()
