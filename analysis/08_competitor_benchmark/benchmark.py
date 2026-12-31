"""Compare dated baselines and feature groups on the same targets and folds."""
import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import stage_data  # noqa: E402

OUT = stage_data("08_competitor_benchmark")
INPUT = stage_data("07_prediction")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    results = []
    for basis in ("temporal", "snapshot"):
        path = INPUT / f"{basis}_metrics.csv"
        if not path.exists():
            raise FileNotFoundError(path)
        frame = pd.read_csv(path)
        if frame.empty:
            continue
        frame["basis"] = basis
        results.append(frame)
    if results:
        scores = pd.concat(results, ignore_index=True)
        scores.to_csv(OUT / "fold_metrics.csv", index=False)
        keys = ["basis", "target", "fold"]
        baseline = scores[scores.features.eq("baseline")][keys + ["model", "average_precision"]]
        baseline = baseline.rename(columns={"model": "baseline", "average_precision": "baseline_ap"})
        model = scores[scores.features.isin(["all", "ALL"])]
        comparison = model.merge(baseline, on=keys, validate="many_to_many")
        comparison["ap_delta"] = comparison.average_precision - comparison.baseline_ap
        comparison.to_csv(OUT / "paired_comparison.csv", index=False)
        scores[scores.features.str.startswith(("only_", "without_"))].to_csv(OUT / "ablation.csv", index=False)
    else:
        for name in ("fold_metrics.csv", "paired_comparison.csv", "ablation.csv"):
            (OUT / name).unlink(missing_ok=True)
    labels = stage_data("04_reuse_comparison") / "benchmark_labels.csv"
    status = {"candidate_annotation": "missing", "comparison": "adapted feature families on common PAUK targets"}
    if labels.exists():
        frame = pd.read_csv(labels, keep_default_na=False)
        status["candidate_annotation"] = ("complete" if len(frame) and frame.label.isin(["yes", "no", "uncertain"]).all()
                                          else "incomplete")
        status["annotated"] = int(frame.label.isin(["yes", "no", "uncertain"]).sum())
        status["sample_size"] = len(frame)
    metrics = stage_data("04_reuse_comparison") / "benchmark_metrics.csv"
    if status["candidate_annotation"] == "complete" and metrics.exists():
        pd.read_csv(metrics).to_csv(OUT / "candidate_rule_metrics.csv", index=False)
    else:
        (OUT / "candidate_rule_metrics.csv").unlink(missing_ok=True)
    (OUT / "status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    print(json.dumps(status))


if __name__ == "__main__":
    main()
