"""Report topic coverage and temporal model quality within dominant fields."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import stage_data  # noqa: E402

INPUT = stage_data("07_prediction")
OUT = stage_data("08_competitor_benchmark")


def main():
    frame = pd.read_csv(INPUT / "temporal_dataset.csv", dtype={"repo_id": str})
    shares = []
    dominant = []
    for row in frame.itertuples():
        profile = json.loads(row.topic_profile) if isinstance(row.topic_profile, str) else {}
        for topic, share in profile.items():
            shares.append({"repo_id": row.repo_id, "year": row.year, "topic": topic, "share": share})
        dominant.append(max(sorted(profile), key=profile.get) if profile else None)
    OUT.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(shares, columns=["repo_id", "year", "topic", "share"]).to_csv(
        OUT / "topic_shares.csv", index=False)
    frame["topic"] = dominant
    frame["year"] = frame.year.astype(str)
    predictions = pd.read_csv(INPUT / "temporal_predictions.csv", dtype={"repo_id": str, "fold": str})
    predictions = predictions.merge(frame[["repo_id", "year", "topic"]], left_on=["repo_id", "fold"],
                                    right_on=["repo_id", "year"], validate="many_to_one")
    rows = []
    for key, part in predictions.groupby(["target", "fold", "topic", "model", "features"], dropna=False):
        y = part.actual
        rows.append(dict(zip(["target", "fold", "topic", "model", "features"], key, strict=True)) | {
            "n": len(y), "positives": int(y.sum()), "prevalence": y.mean(),
            "average_precision": average_precision_score(y, part.score) if y.sum() else np.nan,
            "roc_auc": roc_auc_score(y, part.score) if y.nunique() == 2 else np.nan})
    pd.DataFrame(rows).to_csv(OUT / "topic_metrics.csv", index=False)


if __name__ == "__main__":
    main()
