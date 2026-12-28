"""Check capture auditing and fork comparison boundaries."""
import unittest

from full_fork_signals import classify_comparison
from repository_events import event_record


class EventTests(unittest.TestCase):
    def test_star_date(self):
        result = event_record("star", {"user": {"id": 3}, "starred_at": "2023-04-05T00:00:00Z"})
        self.assertEqual(result["created_at"], "2023-04-05T00:00:00Z")

    def test_incomplete_diff_does_not_establish_negative(self):
        fork = {"owner": "alice", "created_at": "2022-01-01"}
        page = {"total_commits": 1, "ahead_by": 1, "commits": [
            {"author": {"login": "alice"}, "commit": {"author": {"date": "2023-01-01"}}}],
            "files": [{"filename": "src/main.py", "status": "added", "additions": 20}]}
        result = classify_comparison(fork, [(200, page)])
        self.assertTrue(result["complete"])
        self.assertTrue(result["derivative"])
        page["total_commits"] = 2
        self.assertFalse(classify_comparison(fork, [(200, page)])["complete"])


if __name__ == "__main__":
    unittest.main()
