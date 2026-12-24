"""Exercise weighted metrics and blind candidate sampling."""
import unittest

import pandas as pd
from benchmark import RULES, evaluate, sample


class BenchmarkTests(unittest.TestCase):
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
