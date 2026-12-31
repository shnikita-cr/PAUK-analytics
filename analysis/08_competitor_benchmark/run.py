"""Run comparisons on the outputs of stages 04 and 07."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from metric_percentages import write_percentages  # noqa: E402
from stage_runner import run  # noqa: E402

from config import stage_data  # noqa: E402

if __name__ == "__main__":
    run(HERE / "benchmark.py")
    run(HERE / "experiment_comparisons.py")
    run(HERE / "literature_comparison.py")
    run(HERE / "topic_comparison.py")
    run(HERE / "citation_benchmark.py")
    run(HERE / "citation_graph.py")
    run(HERE / "software_metrics_benchmark.py")
    run(HERE / "candidate_benchmark.py")
    write_percentages(stage_data("08_competitor_benchmark"), ("experiment_intervals", "experiment_fold_deltas",
                      "topic_metrics", "software_metrics_benchmark"))
