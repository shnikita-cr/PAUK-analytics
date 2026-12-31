"""Test the pairwise target association on shared known rows."""
import unittest

import pandas as pd
from target_correlation import correlate


class CorrelationTests(unittest.TestCase):
    def test_known_rows_and_phi(self):
        frame = pd.DataFrame({
            "target_one": [1, 1, 0, 0, None],
            "target_two": [1, 1, 0, 0, 1],
            "target_three": [1, 0, 1, 0, 0],
            "target_constant": [1, 1, 1, 1, 1],
        })
        rows = correlate(frame, "basis")

        def pair(first, second):
            return rows[(rows["first"] == first) & (rows["second"] == second)].iloc[0]

        identical = pair("target_one", "target_two")
        self.assertEqual(identical.known, 4)
        self.assertEqual(identical.both_positive, 2)
        self.assertAlmostEqual(identical.jaccard, 1.0)
        self.assertAlmostEqual(identical.phi, 1.0)
        crossed = pair("target_one", "target_three")
        self.assertAlmostEqual(crossed.jaccard, 1 / 3)
        self.assertAlmostEqual(crossed.phi, 0.0)
        self.assertTrue(pd.isna(pair("target_one", "target_constant").phi))


if __name__ == "__main__":
    unittest.main()
