"""Check capture auditing and fork comparison boundaries."""
import unittest

from full_fork_signals import classify_comparison
from repository_events import event_record, next_link


class EventTests(unittest.TestCase):
    def test_fork_date(self):
        result = event_record("fork", {"id": 3, "created_at": "2023-04-05T00:00:00Z"})
        self.assertEqual(result["created_at"], "2023-04-05T00:00:00Z")

    def test_next_link_reads_cursor(self):
        header = '<https://api.github.com/repos/o/r/issues?after=abc>; rel="next", <https://x>; rel="last"'
        self.assertEqual(next_link(header), "https://api.github.com/repos/o/r/issues?after=abc")
        self.assertIsNone(next_link('<https://x>; rel="last"'))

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

    def test_owner_commits_before_fork_stay_complete(self):
        fork = {"owner": "alice", "created_at": "2024-01-01"}
        page = {"total_commits": 2, "ahead_by": 2, "commits": [
            {"author": {"login": "alice"}, "commit": {"author": {"date": "2022-01-01"}}},
            {"author": {"login": "alice"}, "commit": {"author": {"date": "2024-02-01"}}}],
            "files": [{"filename": "src/main.py", "status": "added", "additions": 5}]}
        result = classify_comparison(fork, [(200, page)])
        self.assertTrue(result["complete"])
        self.assertEqual(result["first_own_commit"], "2024-02-01")


if __name__ == "__main__":
    unittest.main()
