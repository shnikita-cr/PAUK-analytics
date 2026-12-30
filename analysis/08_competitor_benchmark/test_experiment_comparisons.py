"""Check paired comparisons and citation windows."""
import sys
import unittest
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from citation_benchmark import dataset
from experiment_comparisons import compare


class ComparisonTests(unittest.TestCase):
    def test_paired_bootstrap(self):
        left = pd.DataFrame([{"repo_id": str(i), "fold": str(year), "target": "fork",
                              "actual": i % 2, "score": float(i % 2)}
                             for year in (2020, 2021) for i in range(6)])
        right = left.assign(score=.5)
        summary, folds = compare(left, right, repeats=30)
        self.assertEqual(len(folds), 2)
        self.assertAlmostEqual(summary["mean_ap_delta"], .5)
        self.assertGreater(summary["bootstrap_valid"], 0)

    def test_citation_window(self):
        data = {"publications": [{"id": "p", "year": 2020}],
                "authored": [{"publication_id": "p", "person_id": "a"}],
                "implements": [{"publication_id": "p", "repo_id": "r"}],
                "citations": [{"source": "p", "citing_id": "c", "year": 2021},
                              {"source": "p", "citing_id": "d", "year": 2022}]}
        temporal = pd.DataFrame([{"repo_id": "r", "year": 2020, "stars_to_year": 3,
                                  "forks_to_year": 1, "commits_to_year": 2}])
        self.assertTrue(dataset(data, temporal, []).empty)
        frame = dataset(data, temporal, [{"source": "p", "dated_complete": True, "captured_at": "2022-01-01"}])
        self.assertEqual(frame.iloc[0].next_year_citations, 1)
        self.assertEqual(frame.iloc[0].gh_stars, 3)


if __name__ == "__main__":
    unittest.main()
