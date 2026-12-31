"""Compare literature-inspired baselines and graph extensions on paired predictions."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from experiment_comparisons import compare, paired_rows  # noqa: E402

from config import stage_data  # noqa: E402

INPUT = stage_data("07_prediction") / "temporal_predictions.csv"
OUT = stage_data("08_competitor_benchmark")

# Feature-family adaptations, not reproductions of the original published models.
METHODS = (
    ("Bhattarai 2022 / GitScholar 2026", "GH", "GH+G"),
    ("Scientific history baseline", "S", "S+G"),
    ("GitScholar-inspired", "GH+S", "GH+S+G"),
    ("Topic-adjusted baseline", "GH+S+TOPIC", "GH+S+TOPIC+G"),
)


def evaluate(frame, repeats=200):
    summaries, years = [], []
    for (target, model), part in frame.groupby(["target", "model"]):
        for method, baseline, extended in METHODS:
            left = part[part.features.eq(extended)]
            right = part[part.features.eq(baseline)]
            if left.empty or right.empty:
                continue
            paired = paired_rows(left, right)
            if paired.empty:
                continue
            result, _ = compare(left, right, repeats=repeats)
            if result is None:
                continue
            identity = {"method": method, "target": target, "model": model,
                        "baseline": baseline, "extended": extended}
            fold_rows = []
            for year, fold in paired.groupby("fold"):
                y = fold.actual_left
                if not y.sum():
                    continue
                a = average_precision_score(y, fold.score_right)
                b = average_precision_score(y, fold.score_left)
                fold_rows.append({**identity, "year": year, "n": len(y), "positives": int(y.sum()),
                                  "baseline_ap": a, "extended_ap": b, "ap_delta": b-a})
            if fold_rows:
                summaries.append({**identity, **result,
                                  "baseline_ap": np.mean([r["baseline_ap"] for r in fold_rows]),
                                  "extended_ap": np.mean([r["extended_ap"] for r in fold_rows])})
                years.extend(fold_rows)
    return pd.DataFrame(summaries), pd.DataFrame(years)


def main():
    import os

    frame = pd.read_csv(INPUT, dtype={"repo_id": str, "fold": str})
    summary, years = evaluate(frame, repeats=int(os.environ.get("PAUK_BOOTSTRAP_REPEATS", "200")))
    OUT.mkdir(parents=True, exist_ok=True)
    summary.to_csv(OUT / "literature_graph_comparison.csv", index=False)
    years.to_csv(OUT / "literature_graph_by_year.csv", index=False)


if __name__ == "__main__":
    main()
