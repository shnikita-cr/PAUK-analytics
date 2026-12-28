"""Compare single-signal rules and a combined model on independently labelled candidates."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, precision_score, recall_score
from sklearn.model_selection import GroupKFold

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import stage_data  # noqa: E402

INPUT = stage_data("04_reuse_comparison")
OUT = stage_data("08_competitor_benchmark")
SIGNALS = {"repository": ["fork", "modified_fork", "derivative", "import_hit", "dependency_hit"],
           "publication": ["mention", "citation"]}


def compare(sample, labels):
    """Hold out source repositories and use the sampling weights for all methods."""
    frame = sample.merge(labels[["candidate_id", "label"]], on="candidate_id", validate="one_to_one")
    frame = frame[frame.label.isin(["yes", "no"])].copy()
    rows = []
    for kind, fields in SIGNALS.items():
        part = frame[frame.target_type.eq(kind)].reset_index(drop=True)
        y = part.label.eq("yes").astype(int)
        groups = part.repo_id
        if y.nunique() < 2 or groups.nunique() < 2:
            continue
        scores = np.full(len(part), np.nan)
        folds = GroupKFold(n_splits=min(5, groups.nunique()))
        for train, test in folds.split(part, y, groups):
            if y.iloc[train].nunique() < 2:
                continue
            model = LogisticRegression(class_weight="balanced", max_iter=1000)
            model.fit(part.iloc[train][fields], y.iloc[train], sample_weight=part.iloc[train].sample_weight)
            scores[test] = model.predict_proba(part.iloc[test][fields])[:, 1]
        # Compare every method on the same held-out candidates.
        valid = np.isfinite(scores)
        if not valid.any() or y[valid].nunique() < 2:
            continue
        truth = y[valid]
        weights = part.loc[valid, "sample_weight"]
        methods = [(field, part.loc[valid, field].to_numpy()) for field in fields]
        methods.append(("combined_logistic", scores[valid]))
        for name, score in methods:
            predicted = np.asarray(score) >= .5
            rows.append({"target_type": kind, "method": name, "n": len(truth),
                         "positives": int(truth.sum()),
                         "average_precision": average_precision_score(truth, score, sample_weight=weights),
                         "precision": precision_score(truth, predicted, sample_weight=weights, zero_division=0),
                         "recall": recall_score(truth, predicted, sample_weight=weights, zero_division=0)})
    return pd.DataFrame(rows, columns=["target_type", "method", "n", "positives", "average_precision",
                                       "precision", "recall"])


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    destination = OUT / "annotated_comparison.csv"
    destination.unlink(missing_ok=True)
    sample_path, labels_path = INPUT / "benchmark_sample.csv", INPUT / "benchmark_labels.csv"
    if not sample_path.exists() or not labels_path.exists():
        status = {"status": "missing_sample"}
    else:
        sample = pd.read_csv(sample_path, dtype={"repo_id": str})
        labels = pd.read_csv(labels_path, keep_default_na=False)
        valid = (labels.label.isin(["yes", "no", "uncertain"]) &
                 (labels.label.eq("uncertain") | labels.reference.str.strip().ne("")))
        same = (labels.candidate_id.is_unique and set(labels.candidate_id) == set(sample.candidate_id))
        status = {"status": "complete" if valid.all() and same and len(labels) else "incomplete",
                  "annotated": int(valid.sum()), "sample_size": len(sample), "ids_match": same}
        if status["status"] == "complete":
            compare(sample, labels).to_csv(destination, index=False)
    (OUT / "annotation_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
