import unittest

import pandas as pd
from literature_comparison import evaluate


class LiteratureComparisonTests(unittest.TestCase):
    def test_pairs_use_same_repositories(self):
        rows = []
        for year in (2021, 2022):
            for i in range(6):
                for feature in ("GH", "GH+G"):
                    rows.append({"repo_id": str(i), "fold": str(year), "target": "fork",
                                 "model": "logistic", "features": feature, "actual": i % 2,
                                 "score": float(i % 2) if feature == "GH+G" else .5})
        summary, years = evaluate(pd.DataFrame(rows), repeats=20)
        self.assertEqual(len(summary), 1)
        self.assertEqual(len(years), 2)
        self.assertAlmostEqual(summary.iloc[0].mean_ap_delta, .5)
