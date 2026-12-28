"""Test coverage, temporal boundaries and feature comparisons."""
import unittest
from datetime import date
from unittest.mock import patch

import pandas as pd
from feature_matrix import build
from matrix_sources import signal_records
from model_evaluation import feature_sets
from temporal_multitarget import historical_rows


def fixture():
    return {
        "repositories": [{"id": "a", "created_at": "2020-01-01", "url": "https://github.com/o/a"},
                         {"id": "b", "created_at": "2020-01-01", "url": "https://github.com/o/b"}],
        "ownership": [], "selection": {"a"},
        "fork_lists": [{"repo_id": "a", "api_status": 200, "api_forks": 1,
                        "forks": [{"id": 1, "owner": "x", "name": "a", "created_at": "2022-01-01"}]}],
        "classified": [{"repo_id": "a", "status": 200, "is_modified": True, "is_derivative": True,
                        "first_own_commit": "2022-02-01"}],
        "comparisons": [{"repo_id": "a", "fork_owner": "x", "fork_name": "a", "status": 200,
                         "total_commits": 1, "commits": [{"login": "x", "date": "2022-02-01"}]}],
        "downstream": [], "mentions": [], "implements": [{"repo_id": "a", "publication_id": "p"}],
        "citations": [], "publications": [{"id": "p", "year": 2021, "title": "A paper"}],
        "authored": [{"publication_id": "p", "person_id": "x"}], "corpus": [], "stars": [],
    }


class MatrixTests(unittest.TestCase):
    def test_full_matrix_and_unknowns(self):
        data = fixture()
        signals = signal_records(data)
        self.assertEqual(signals["a"][0]["modified_fork"], 1)
        self.assertIsNone(signals["b"][0]["fork"])
        self.assertIsNone(signals["b"][0]["citation"])
        frame = build(data, {}, date(2024, 12, 31))
        self.assertEqual(frame.selected.tolist(), [1, 0])
        self.assertEqual(len(frame), 2)

    def test_temporal_boundary(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory

        with (TemporaryDirectory() as tmp, patch("temporal_multitarget.STAGE", Path(tmp)),
              patch("matrix_sources.STAGE", Path(tmp))):
            frame = historical_rows(fixture(), date(2023, 12, 31))
        a = frame[frame.repo_id.eq("a")].set_index("year")
        self.assertEqual(a.loc[2021, "target_fork"], 1)
        self.assertEqual(a.loc[2020, "publication_count"], 0)
        self.assertEqual(a.loc[2021, "publication_count"], 1)
        self.assertNotIn(2023, a.index)
        self.assertTrue(pd.isna(frame[frame.repo_id.eq("b")].target_fork).all())

    def test_group_ablation(self):
        sets = dict(feature_sets({"a": ["x"], "b": ["y"]}))
        self.assertEqual(sets["only_a"], ["x"])
        self.assertEqual(sets["without_a"], ["y"])


if __name__ == "__main__":
    unittest.main()
