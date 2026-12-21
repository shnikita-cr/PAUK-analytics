"""Check calendar boundaries in the daily star history."""

import unittest
from datetime import UTC, date, datetime

from history import daily_counts


class StarHistoryTest(unittest.TestCase):
    def test_new_year(self):
        start = int(datetime(2025, 12, 28, tzinfo=UTC).timestamp())
        rows = list(daily_counts([{"week": start, "days": [1, 2, 3, 4, 5, 6, 7]}]))
        self.assertEqual(rows[4], (date(2026, 1, 1), 5))
        self.assertEqual(sum(count for day, count in rows if day.year == 2025), 10)
        self.assertEqual(sum(count for day, count in rows if day.year == 2026), 18)


if __name__ == "__main__":
    unittest.main()
