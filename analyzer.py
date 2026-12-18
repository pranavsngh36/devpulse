"""Bounded, deterministic repository analysis; never executes scanned code."""
from __future__ import annotations

import hashlib
import json
import os
import re
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

EXCLUDED_DIRS = {".git", ".github", ".venv", "venv", "node_modules", "vendor", "target", "build", "dist", "bin", "obj", "__pycache__", "coverage", ".pytest_cache", ".mypy_cache"}
SOURCE_EXTENSIONS = {".py", ".java", ".cs", ".ts", ".tsx", ".js", ".jsx"}
# Match only comment-line markers; never include their content in findings.
TODO = re.compile(r"^\s*(?:#|//|\*|/\*)\s*(?:TODO|FIXME|HACK)\b", re.I | re.M)
SAFE_PATH = re.compile(r"^[A-Za-z0-9_./@+ -]{1,185}$")
MAX_FILES = 2000
MAX_BYTES = 250_000


@dataclass(frozen=True)
class Finding:
    id: str
    rule: str
    path: str
    score: int
    title: str
    objective: str
    acceptance: tuple[str, ...]
    minutes: int = 25


def finding(rule, path, score, title, objective, acceptance, minutes=25):
    digest = hashlib.sha256(f"{rule}:{path}".encode()).hexdigest()[:14]
    return Finding(f"scan-{rule}-{digest}", rule, path, score, title, objective, tuple(acceptance), minutes)


def is_test(path: str) -> bool:
    p = PurePosixPath(path)
    stem = p.stem.lower()
    return bool(
        any(part.lower() in {"test", "tests", "__tests__"} for part in p.parts[:-1])
        or stem.startswith("test_")
        or stem.endswith(("_test", ".test", ".spec", "tests", "test"))
    )


def key(path: str) -> str:
    stem = PurePosixPath(path).stem.lower()
    return re.sub(r"(?:_?tests?|\.spec)$", "", re.sub(r"^test_", "", stem)).replace("_", "").replace("-", "")


def inventory(root: Path, max_files=MAX_FILES):
    files: list[str] = []
    truncated = False
    for directory, dirs, names in os.walk(root, followlinks=False):
        base = Path(directory)
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in EXCLUDED_DIRS and not (base / d).is_symlink())
        for name in sorted(names):
            p = base / name
            rel = p.relative_to(root).as_posix()
            if name.startswith(".") or not SAFE_PATH.fullmatch(rel) or p.is_symlink() or not p.is_file():
                continue
            files.append(rel)
            if len(files) >= max_files:
                return files, True
    return files, truncated


def read_source(root: Path, rel: str) -> str | None:
    p = root / rel
    try:
        if p.is_symlink() or p.stat().st_size > MAX_BYTES:
            return None
        with p.open("rb") as handle:
            raw = handle.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES or b"\0" in raw:
            return None
        return raw.decode("utf-8")
    except (OSError, UnicodeError):
        return None


def has_regular_file(root: Path, rel: str) -> bool:
    p = root
    for part in PurePosixPath(rel).parts:
        p = p / part
        if p.is_symlink():
            return False
    return p.is_file()


def scan_repository(root: Path) -> dict:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Repository root must be a directory.")
    files, truncated = inventory(root)
    source = [p for p in files if PurePosixPath(p).suffix.lower() in SOURCE_EXTENSIONS and not is_test(p) and not p.endswith(".d.ts")]
    tests = [p for p in files if PurePosixPath(p).suffix.lower() in SOURCE_EXTENSIONS and is_test(p)]
    found: list[Finding] = []
    unmatched = []
    unreadable = 0

    if source and not any(p.lower() in {"readme.md", "readme.rst", "readme.txt", "readme"} for p in files):
        found.append(finding("readme", ".", 70, "Add a project README", "No recognized root README was found. Document the project's purpose and reproducible setup.", ["Explain the purpose and prerequisites.", "Provide working run and test commands."]))

    workflows = root / ".github/workflows"
    has_workflow = (
        not (root / ".github").is_symlink() and not workflows.is_symlink() and workflows.is_dir()
        and any(p.suffix in {".yml", ".yaml"} and p.is_file() and not p.is_symlink() for p in workflows.iterdir())
    )
    if source and not has_workflow:
        found.append(finding("ci", ".github/workflows", 80, "Review automated build and test coverage", "No GitHub Actions workflow was found. Check for alternative CI before adding a minimal build/test workflow.", ["Identify the existing CI setup, if any.", "Add or document a reproducible automated test command.", "Verify a failing test fails the check."], 35))

    test_keys = {key(t) for t in tests}
    if not truncated:
        for rel in source:
            stem = PurePosixPath(rel).stem.lower()
            if stem in {"__init__", "__main__", "index", "main", "program", "setup", "conftest"} or ".config." in rel:
                continue
            if key(rel) not in test_keys:
                unmatched.append(rel)
                found.append(finding("test-gap", rel, 85, f"Review test coverage for {rel}", f"No similarly named test file was detected for {rel}. Inspect existing integration coverage before adding focused tests.", ["Confirm whether existing tests already cover this code.", "Add a meaningful missing test, or document existing coverage.", "Run the relevant test suite."], 30))

    for rel in source:
        contents = read_source(root, rel)
        if contents is None:
            unreadable += 1
            continue
        count = len(TODO.findall(contents))
        if count:
            found.append(finding("todo", rel, 45, f"Triage maintenance markers in {rel}", f"Detected {count} TODO/FIXME/HACK comment marker(s) in {rel}. Review their relevance; no source contents were copied.", ["Inspect the markers.", "Resolve one actionable item or document why it should remain.", "Add a relevant test if behavior changes."]))

    if not truncated:
        file_set = set(files)
        for rel in files:
            if PurePosixPath(rel).name != "package.json":
                continue
            parent = PurePosixPath(rel).parent
            lockfiles = [str(parent / f) for f in ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb")]
            # Monorepo/workspace lockfiles may intentionally live at root.
            if not any(p in file_set for p in lockfiles) and not any(n in file_set for n in ("package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "bun.lockb")):
                found.append(finding("lockfile", rel, 60, f"Review reproducible dependency installs for {rel}", "No supported JavaScript lockfile was detected alongside the manifest or at root. Check whether a workspace or intentional library policy explains this.", ["Identify the intended package manager and workspace setup.", "Add or document the appropriate lockfile policy.", "Verify the documented install procedure."]))

    if source and not any(has_regular_file(root, p) for p in (".github/pull_request_template.md", ".github/PULL_REQUEST_TEMPLATE.md", "pull_request_template.md", "docs/pull_request_template.md")) and not (root / ".github/PULL_REQUEST_TEMPLATE").exists():
        found.append(finding("pr-template", ".github/pull_request_template.md", 35, "Add a pull request review checklist", "No standard pull request template was detected. A short checklist would make tests and design decisions easier to review.", ["Include summary, test evidence and trade-offs.", "Keep the checklist concise.", "Verify the template appears for new pull requests."]))

    found.sort(key=lambda f: (-f.score, f.id))
    return {
        "files_scanned": len(files),
        "source_files": len(source),
        "test_files_detected": len(tests),
        "unmatched_source_files": len(unmatched),
        "source_content_skipped": unreadable,
        "inventory_truncated": truncated,
        "findings": [asdict(f) for f in found],
        "disclaimer": "Heuristic findings are review candidates, not proven missing tests, vulnerabilities or measured coverage.",
    }


def as_tasks(report: dict):
    # Import lazily to avoid coupling the scanner to the planner at import time.
    from devpulse import Task
    return [
        Task(id=f["id"], category=f"Repository analysis / priority {f['score']}", title=f["title"],
             minutes=f["minutes"], objective=f["objective"], acceptance=tuple(f["acceptance"]))
        for f in report["findings"]
    ]


def report_json(report: dict) -> str:
    return json.dumps(report, indent=2, ensure_ascii=False)
