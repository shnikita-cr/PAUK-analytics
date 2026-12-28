"""Check the calendar boundary, source coverage and feature ablation."""
import unittest
from collections import Counter
from datetime import date

import pandas as pd
from temporal import TARGET, build_rows, evaluate, observations, science_by_year


class TemporalTests(unittest.TestCase):
    def test_coverage_and_dated_commits(self):
        upstream = {"repo_id": "r", "api_status": 200, "created_at": "2019-01-01", "api_forks": 1,
                    "forks": [{"id": 1, "name": "p", "owner": "a", "created_at": "2020-01-01"}]}
        compare = {"repo_id": "r", "fork_name": "p", "fork_owner": "a", "status": 200,
                   "total_commits": 2, "commits": [
                       {"login": "a", "date": "2019-12-31"},
                       {"login": "a", "date": "2021-02-01"}]}
        accepted, _ = observations(["r"], [upstream], [compare], date(2022, 12, 31))
        self.assertEqual(accepted["r"][2], Counter({2021: 1}))
        compare["total_commits"] = 3
        accepted, reasons = observations(["r"], [upstream], [compare], date(2022, 12, 31))
        self.assertFalse(accepted)
        self.assertEqual(reasons[0]["reason"], "incomplete_comparison")

    def test_no_future_coauthors_or_censored_outcomes(self):
        pubs = [{"id": "p", "year": 2020}, {"id": "q", "year": 2021}]
        authored = [{"publication_id": p, "person_id": a}
                    for p, a in [("p", "a"), ("p", "b"), ("q", "a"), ("q", "c")]]
        science = science_by_year({"r"}, pubs, authored, [{"repo_id": "r", "publication_id": "p"}],
                                  {2020, 2021, 2022})
        self.assertEqual(science["r", 2020]["mean_author_degree"], 1)
        self.assertEqual(science["r", 2021]["mean_author_degree"], 1.5)
        cohort = {"r": (date(2020, 1, 1), Counter({2020: 1}), Counter({2021: 1}))}
        frame = build_rows(cohort, {}, science, date(2022, 6, 1))
        self.assertEqual(frame.year.tolist(), [2020])
        self.assertEqual(frame[TARGET].tolist(), [1])
        self.assertEqual(frame.owner_commit_forks_to_year.tolist(), [0])

    def test_paired_folds(self):
        frame = pd.DataFrame([{
            "repo_id": str(i), "year": year, "age_years": year - 2018,
            "forks_to_year": i, "forks_in_year": i % 2, "owner_commit_forks_to_year": i % 2,
            "owner_commit_forks_in_year": i % 2, "stars_to_year": i, "stars_in_year": i,
            "papers_to_year": i, "authors_to_year": i, "mean_author_degree": i, TARGET: i % 2,
        } for year in (2020, 2021, 2022) for i in range(12)])
        metrics, predictions = evaluate(frame)
        self.assertEqual(set(metrics.test_year), {2021, 2022})
        self.assertEqual(set(metrics.test_rows), {12})
        self.assertEqual(len(predictions), len(metrics) * 12)


if __name__ == "__main__":
    unittest.main()
