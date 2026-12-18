import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from devpulse import GitHub, choose_task, load_tasks, marker, render_issue


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.tasks = load_tasks()

    def test_first_task(self):
        self.assertEqual(choose_task(self.tasks, [])[0], self.tasks[0])

    def test_existing_open_task_prevents_backlog(self):
        self.assertIsNone(choose_task(self.tasks, [{"body": marker(self.tasks[0].id), "state": "open"}])[0])

    def test_closed_task_moves_forward(self):
        self.assertEqual(choose_task(self.tasks, [{"body": marker(self.tasks[0].id), "state": "closed"}])[0], self.tasks[1])

    def test_pull_requests_and_unrelated_issues_ignored(self):
        issues = [{"body": "Other issue", "state": "open"}, {"body": marker(self.tasks[0].id), "state": "open", "pull_request": {}}]
        self.assertEqual(choose_task(self.tasks, issues)[0], self.tasks[0])

    def test_exhaustion_is_noop(self):
        self.assertIsNone(choose_task(self.tasks, [{"body": marker(t.id), "state": "closed"} for t in self.tasks])[0])

    def test_issue_render_has_marker_and_each_criterion(self):
        title, body = render_issue(self.tasks[0], "2026-12-18")
        self.assertIn("[DevPulse]", title)
        self.assertIn(marker(self.tasks[0].id), body)
        self.assertIn("2026-12-18", body)
        for item in self.tasks[0].acceptance:
            self.assertIn(item, body)

    def test_invalid_catalog(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tasks.json"
            path.write_text("[]")
            with self.assertRaises(ValueError):
                load_tasks(path)

    def test_issue_pagination(self):
        api = GitHub("test/repo", "dummy")
        with patch.object(api, "request", side_effect=[[{"number": i} for i in range(100)], [{"number": 100}]]) as request:
            self.assertEqual(len(api.issues()), 101)
            self.assertEqual(request.call_count, 2)

    def test_create_issue_posts_expected_data(self):
        api = GitHub("test/repo", "dummy")
        with patch.object(api, "request", return_value={"number": 1}) as request:
            self.assertEqual(api.create_issue("Title", "Body")["number"], 1)
            request.assert_called_once_with("/issues", {"title": "Title", "body": "Body"})


if __name__ == "__main__":
    unittest.main()
