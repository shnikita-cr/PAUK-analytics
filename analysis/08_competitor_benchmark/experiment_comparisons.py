"""Compare matched temporal predictions with a repository cluster bootstrap."""
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import stage_data  # noqa: E402

INPUT = stage_data("07_prediction")
OUT = stage_data("08_competitor_benchmark")
PAIRS = (("G", "GH"), ("GH+G", "GH"), ("S+G", "S"), ("GH+S+G", "GH+S"),
         ("GH+S+TOPIC+G", "GH+S+TOPIC"), ("GH+S+TOPIC", "GH+S"),
         ("ALL", "without_G"), ("ALL", "without_T"), ("ALL", "without_TOPIC"),
         ("ALL", "without_A"), ("ALL", "without_S"), ("ALL", "without_GH"))


def paired_rows(left, right):
    keys = ["repo_id", "fold", "target"]
    part = left.merge(right, on=keys, suffixes=("_left", "_right"), validate="one_to_one")
    if not part.actual_left.eq(part.actual_right).all():
        raise ValueError("Paired targets differ")
    return part


def differences(part, weights=None):
    values = []
    for _, fold in part.groupby("fold", sort=True):
        w = None if weights is None else fold.repo_id.map(weights).to_numpy()
        y = fold.actual_left.to_numpy()
        if w is not None:
            valid = w > 0
            y, w = y[valid], w[valid]
            fold = fold.iloc[np.flatnonzero(valid)]
        if len(y) and y.sum() and (len(y) if w is None else w.sum()) > 0:
            values.append(average_precision_score(y, fold.score_left, sample_weight=w)
                          - average_precision_score(y, fold.score_right, sample_weight=w))
    return values


def compare(left, right, *, repeats=200, seed=42):
    part = paired_rows(left, right)
    if part.empty:
        return None, []
    folds = differences(part)
    if not folds:
        return None, []
    repos = part.repo_id.unique()
    rng = np.random.default_rng(seed)
    draws = []
    for _ in range(repeats):
        counts = rng.multinomial(len(repos), np.repeat(1 / len(repos), len(repos)))
        delta = differences(part, dict(zip(repos, counts, strict=True)))
        if len(delta) == len(folds):
            draws.append(np.mean(delta))
    low, high = np.quantile(draws, [.025, .975]) if draws else (np.nan, np.nan)
    rows = []
    for year, fold in part.groupby("fold", sort=True):
        delta = differences(fold)
        rows.append({"fold": year, "n": len(fold), "ap_delta": delta[0] if delta else np.nan})
    return {"mean_ap_delta": np.mean(folds), "ci_low": low, "ci_high": high,
            "folds": len(folds), "repositories": len(repos), "bootstrap_valid": len(draws),
            "paired_rows": len(part), "left_rows": len(left), "right_rows": len(right)}, rows


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    frame = pd.read_csv(INPUT / "temporal_predictions.csv", dtype={"repo_id": str, "fold": str})
    summaries, folds = [], []
    repeats = int(os.environ.get("PAUK_BOOTSTRAP_REPEATS", "200"))
    for (target, model), group in frame.groupby(["target", "model"]):
        for left, right in PAIRS:
            result, rows = compare(group[group.features.eq(left)], group[group.features.eq(right)], repeats=repeats)
            if result is not None:
                identity = {"target": target, "model": model, "left": left, "right": right}
                summaries.append({**identity, **result})
                folds.extend({**identity, **row} for row in rows)
    gnn_path = INPUT / "gnn_predictions.csv"
    if gnn_path.exists():
        gnn = pd.read_csv(gnn_path, dtype={"repo_id": str, "fold": str})
        matching = {"GNN-G": "G", "GNN-G+A+S": "G+A+S", "GNN-G+GH+A+S": "G+GH+A+S"}
        for (target, seed_model, variant), left in gnn.groupby(["target", "model", "features"]):
            for model in ("logistic", "random_forest", "gradient_boosting"):
                for features in (matching[variant], "ALL"):
                    right = frame[(frame.target == target) & (frame.model == model)
                                  & (frame.features == features)]
                    result, rows = compare(left, right, repeats=repeats)
                    if result is not None:
                        identity = {"target": target, "model": seed_model, "left": variant,
                                    "right": f"{model}:{features}"}
                        summaries.append({**identity, **result})
                        folds.extend({**identity, **row} for row in rows)
    pd.DataFrame(summaries).to_csv(OUT / "experiment_intervals.csv", index=False)
    pd.DataFrame(folds).to_csv(OUT / "experiment_fold_deltas.csv", index=False)


if __name__ == "__main__":
    main()
