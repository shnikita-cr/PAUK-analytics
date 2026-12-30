"""Collect the current comparison and coverage tables for the paper."""
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import stage_data  # noqa: E402

OUT = stage_data("09_research_paper")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for stage, names in {
        "07_prediction": ("target_coverage.csv", "feature_coverage.csv", "temporal_coverage.csv", "snapshot_coverage.csv",
                          "temporal_metrics.csv", "temporal_feature_coverage.csv", "snapshot_metrics.csv", "gnn_metrics.csv", "gnn_status.json", "text_sensitivity.csv"),
        "08_competitor_benchmark": ("fold_metrics.csv", "paired_comparison.csv", "experiment_intervals.csv", "experiment_fold_deltas.csv", "topic_metrics.csv", "topic_shares.csv", "citation_benchmark.csv", "citation_status.json", "software_metrics_benchmark.csv", "software_metrics_status.json", "ablation.csv", "candidate_rule_metrics.csv", "annotated_comparison.csv", "annotation_status.json", "status.json"),
    }.items():
        for name in names:
            source = stage_data(stage) / name
            destination = OUT / name
            if source.exists():
                shutil.copyfile(source, destination)
            else:
                destination.unlink(missing_ok=True)
    print(OUT)


if __name__ == "__main__":
    main()
