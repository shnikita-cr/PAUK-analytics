"""Exercise weighted metrics and blind candidate sampling."""
import tempfile
import unittest
from pathlib import Path

import pandas as pd
from benchmark import RULES, evaluate, refresh_labels, sample


class BenchmarkTests(unittest.TestCase):
    def test_refresh_labels_keeps_matching_annotations(self):
        selected = pd.DataFrame({
            "candidate_id": ["a", "b"],
            "source_repo": ["x/a", "x/b"],
            "target_type": ["repository", "publication"],
            "target": ["y/a", "W1"],
        })
        old = pd.DataFrame({
            "candidate_id": ["a", "c"],
            "source_repo": ["x/a", "x/c"],
            "target_type": ["repository", "repository"],
            "target": ["y/a", "y/c"],
            "label": ["yes", ""],
            "reference": ["https://example.org/a", ""],
            "note": ["kept", ""],
        })
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "labels.csv"
            old.to_csv(path, index=False)
            labels = refresh_labels(selected, path)
            self.assertEqual(labels.candidate_id.tolist(), ["a", "b"])
            self.assertEqual(labels.loc[labels.candidate_id == "a", "label"].iloc[0], "yes")
            self.assertEqual(labels.loc[labels.candidate_id == "b", "label"].iloc[0], "")
            self.assertEqual(labels.target_url.tolist(), ["https://github.com/y/a", "https://openalex.org/W1"])
            self.assertEqual(pd.read_csv(path).candidate_id.tolist(), ["a", "b"])

    def test_stratified_weighted_metrics(self):
        records = [
            {"candidate_id": str(i), "target_type": "repository", "stratum": str(i // 2),
             **dict.fromkeys(RULES["repository"], 0)}
            for i in range(4)
        ]
        for row in records[:2]:
            row["fork"] = 1
        frame = pd.DataFrame(records)
        selected = sample(frame, 1, 42)
        self.assertEqual(selected.sample_weight.tolist(), [2, 2])
        labels = selected[["candidate_id"]].assign(label="yes")
        metrics = evaluate(selected, labels)
        fork = metrics[metrics.rule.eq("fork")].iloc[0]
        self.assertEqual(fork.precision, 1)
        self.assertEqual(fork.conditional_recall, .5)


if __name__ == "__main__":
    unittest.main()
