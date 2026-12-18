#!/usr/bin/env python3
"""DevPulse: a small, auditable engineering-task planner."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

MARKER = "<!-- devpulse:"
IST = ZoneInfo("Asia/Kolkata")
ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Task:
    id: str
    category: str
    title: str
    minutes: int
    objective: str
    acceptance: tuple[str, ...]


def load_tasks(path: Path = ROOT / "tasks.json") -> list[Task]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    tasks = [Task(**{**row, "acceptance": tuple(row["acceptance"])}) for row in rows]
    if not tasks or len({t.id for t in tasks}) != len(tasks):
        raise ValueError("Task IDs must be unique and the catalog must not be empty.")
    for t in tasks:
        if not re.fullmatch(r"[a-z0-9-]+", t.id) or not t.acceptance or t.minutes <= 0:
            raise ValueError(f"Invalid task: {t.id}")
    return tasks


def marker(task_id: str) -> str:
    return f"{MARKER}{task_id} -->"


def choose_task(tasks: list[Task], issues: list[dict]) -> tuple[Task | None, str]:
    """One active DevPulse issue at a time; never regenerate a completed task."""
    seen: set[str] = set()
    for issue in issues:
        if "pull_request" in issue:
            continue
        body = issue.get("body") or ""
        match = re.search(r"<!-- devpulse:([a-z0-9-]+) -->", body)
        if not match:
            continue
        if issue.get("state") == "open":
            return None, "An existing DevPulse task is still open; finish or close it first."
        seen.add(match.group(1))
    for task in tasks:
        if task.id not in seen:
            return task, "Next unissued task from the catalog."
    return None, "All catalog tasks were issued. Add reviewed tasks to tasks.json."


def render_issue(task: Task, day: str) -> tuple[str, str]:
    criteria = "\n".join(f"- [ ] {item}" for item in task.acceptance)
    title = f"[DevPulse] {task.title}"
    body = (
        f"{marker(task.id)}\n"
        f"**Category:** {task.category} · **Estimated effort:** {task.minutes} min\n"
        f"**Planned:** {day} (IST)\n\n"
        f"## Objective\n{task.objective}\n\n"
        f"## Acceptance criteria\n{criteria}\n\n"
        "## Review\n"
        "- [ ] Run the relevant tests.\n"
        "- [ ] Explain one design choice or trade-off in the PR.\n"
        "- [ ] Link the reviewed change and close this issue when done.\n\n"
        "_Automatically prepared by DevPulse. Implementation and approval are human-led._"
    )
    return title, body


class GitHub:
    def __init__(self, repo: str, token: str):
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise ValueError("Expected an owner/repository name.")
        if not token:
            raise ValueError("GITHUB_TOKEN is required in publish mode.")
        self.base = f"https://api.github.com/repos/{repo}"
        self.token = token

    def request(self, path: str, data: dict | None = None):
        request = Request(
            self.base + path,
            data=None if data is None else json.dumps(data).encode(),
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "DevPulse/1.0",
            },
            method="GET" if data is None else "POST",
        )
        with urlopen(request, timeout=30) as response:
            return json.load(response)

    def issues(self) -> list[dict]:
        result = []
        page = 1
        while True:
            batch = self.request(f"/issues?state=all&per_page=100&page={page}")
            result.extend(batch)
            if len(batch) < 100:
                return result
            page += 1

    def create_issue(self, title: str, body: str) -> dict:
        return self.request("/issues", {"title": title, "body": body})


def trusted_issues(issues: list[dict]) -> list[dict]:
    """Only the GitHub Actions bot's issues can control the public planner."""
    return [i for i in issues if (i.get("user") or {}).get("login") == "github-actions[bot]"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Create one real GitHub issue if eligible.")
    parser.add_argument("--tasks", type=Path, default=ROOT / "tasks.json")
    parser.add_argument("--scan", action="store_true", help="Prioritize repository findings before catalog tasks.")
    parser.add_argument("--report", action="store_true", help="Print a JSON repository report without publishing.")
    parser.add_argument("--root", type=Path, default=ROOT, help="Local repository root for scan mode.")
    args = parser.parse_args(argv)
    if args.report and args.publish:
        parser.error("--report cannot publish issues.")
    try:
        tasks = load_tasks(args.tasks)
        if args.scan or args.report:
            from analyzer import scan_repository, as_tasks, report_json
            report = scan_repository(args.root)
            if args.report:
                print(report_json(report))
                return 0
            # Reserve scan-* IDs so static catalog items cannot shadow findings.
            if any(task.id.startswith("scan-") for task in tasks):
                raise ValueError("Static catalog task IDs must not start with scan-.")
            tasks = as_tasks(report) + tasks
        client = GitHub(os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_TOKEN", "")) if args.publish else None
        task, reason = choose_task(tasks, trusted_issues(client.issues()) if client else [])
        print(reason)
        if not task:
            return 0
        title, body = render_issue(task, datetime.now(IST).date().isoformat())
        if client:
            issue = client.create_issue(title, body)
            print(f"Created issue: {issue['html_url']}")
        else:
            print(f"\n{title}\n\n{body}")
        return 0
    except HTTPError as exc:
        print(f"GitHub API request failed: HTTP {exc.code} ({exc.reason})", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError) as exc:
        print(f"DevPulse failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
