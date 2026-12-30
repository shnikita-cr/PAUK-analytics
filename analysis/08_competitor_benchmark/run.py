"""Run comparisons on the outputs of stages 04 and 07."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from stage_runner import run  # noqa: E402

if __name__ == "__main__":
    run(HERE / "benchmark.py")
    run(HERE / "experiment_comparisons.py")
    run(HERE / "topic_comparison.py")
    run(HERE / "citation_benchmark.py")
    run(HERE / "software_metrics_benchmark.py")
    run(HERE / "candidate_benchmark.py")
