import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from analyzer import scan_repository, as_tasks, report_json, inventory, read_source
from devpulse import choose_task, marker, trusted_issues, main


class AnalyzerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)

    def write(self, path, content=""):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        return target

    def test_empty_repo(self):
        self.assertEqual(scan_repository(self.root)["findings"], [])

    def test_missing_test_and_ci_and_readme(self):
        self.write("src/service.py", "def run(): pass")
        report = scan_repository(self.root)
        rules = [f["rule"] for f in report["findings"]]
        self.assertIn("readme", rules)
        self.assertIn("ci", rules)
        self.assertEqual(rules[0], "test-gap")

    def test_matching_tests_and_existing_docs(self):
        self.write("src/service.py", "def run(): pass")
        self.write("tests/test_service.py")
        self.write("README.md")
        self.write(".github/workflows/ci.yml")
        self.write(".github/pull_request_template.md")
        self.assertEqual(scan_repository(self.root)["findings"], [])

    def test_todo_marker_does_not_disclose_content(self):
        self.write("file.py", "# TODO secret-example-123\nvalue = 'TODO not a comment'\n")
        findings = scan_repository(self.root)["findings"]
        task = next(f for f in findings if f["rule"] == "todo")
        self.assertIn("1 TODO", task["objective"])
        self.assertNotIn("secret-example-123", report_json({"findings": findings}))

    def test_ignores_hidden_generated_symlink_and_binary_files(self):
        self.write("src/main.py")
        self.write("node_modules/example.js", "// TODO ignored")
        self.write(".private/secret.py")
        self.write("file.py").write_bytes(b"\0binary")
        (self.root / "outside.py").symlink_to(self.root / "src/main.py")
        files, _ = inventory(self.root)
        self.assertNotIn("outside.py", files)
        self.assertNotIn("node_modules/example.js", files)
        self.assertNotIn(".private/secret.py", files)
        self.assertIsNone(read_source(self.root, "file.py"))
        self.assertEqual(scan_repository(self.root)["source_content_skipped"], 1)

    def test_javascript_lockfile_and_monorepo_root(self):
        self.write("packages/app/package.json", "{}")
        self.assertIn("lockfile", [f["rule"] for f in scan_repository(self.root)["findings"]])
        self.write("pnpm-lock.yaml")
        self.assertNotIn("lockfile", [f["rule"] for f in scan_repository(self.root)["findings"]])

    def test_bounded_inventory(self):
        for i in range(5):
            self.write(f"{i}.py")
        files, truncated = inventory(self.root, max_files=2)
        self.assertEqual(len(files), 2)
        self.assertTrue(truncated)

    def test_stable_ids_and_deduplication(self):
        self.write("foo.py")
        first = as_tasks(scan_repository(self.root))
        second = as_tasks(scan_repository(self.root))
        self.assertEqual([t.id for t in first], [t.id for t in second])
        completed = [{"body": marker(first[0].id), "state": "closed"}]
        self.assertNotEqual(choose_task(second, completed)[0].id, first[0].id)

    def test_untrusted_public_issue_cannot_block(self):
        self.write("foo.py")
        task = as_tasks(scan_repository(self.root))[0]
        issues = [{"body": marker(task.id), "state": "open", "user": {"login": "random-user"}}]
        self.assertEqual(trusted_issues(issues), [])
        issues[0]["user"]["login"] = "github-actions[bot]"
        self.assertIsNone(choose_task([task], trusted_issues(issues))[0])

    def test_report_never_publishes(self):
        self.write("foo.py")
        with patch("devpulse.GitHub") as github, patch("builtins.print") as output:
            self.assertEqual(main(["--report", "--root", str(self.root)]), 0)
            github.assert_not_called()
            report = json.loads(output.call_args.args[0])
            self.assertGreater(len(report["findings"]), 0)


if __name__ == "__main__":
    unittest.main()
