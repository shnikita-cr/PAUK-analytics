"""Check pairing and rendering without research data."""

import unittest
from itertools import product
from pathlib import Path
from unittest.mock import patch

import matplotlib.pyplot as plt
import model_visuals as plots
import pandas as pd


def example():
    return pd.DataFrame([
        {"target": "target_fork", "model": model, "features": features, "fold": str(year),
         "average_precision": score + (year - 2012) * .01, "roc_auc": .7, "f1": .6}
        for year, model, (features, score) in product(
            range(2012, 2015), ["logistic", "random_forest"],
            [("ALL", .7), ("without_G", .6), ("without_GH", .5), ("G", .4)])
    ])


class ModelVisualsTest(unittest.TestCase):
    def test_pairing_uses_only_common_folds(self):
        frame = example()
        frame = frame[~((frame.features == "without_G") & (frame.fold == "2012"))]
        paired = plots.paired_scores(frame)
        self.assertEqual(len(paired), 4)
        self.assertTrue(paired.delta.round(5).eq(10).all())

    def test_missing_scores_do_not_become_zero(self):
        self.assertTrue(plots.paired_scores(pd.DataFrame()).empty)
        self.assertTrue(plots.read_table(Path("missing-file.csv")).empty)

    def test_render(self):
        def draw(fig):
            fig.canvas.draw()
            plt.close(fig)

        with patch.object(plots, "finish", side_effect=draw):
            plots.report(example(), temporal=True)


if __name__ == "__main__":
    unittest.main()
