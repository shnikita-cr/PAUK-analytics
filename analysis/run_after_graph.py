"""Run local post-graph research stages in numeric order."""
import argparse
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "common"))
from stage_runner import run  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed-through", type=date.fromisoformat, required=True)
    parser.add_argument("--evaluate-labels", action="store_true")
    args = parser.parse_args()
    cutoff = ("--observed-through", args.observed_through.isoformat())
    run(HERE / "03_reuse_methods/run.py", *cutoff)
    run(HERE / "04_reuse_comparison/run.py", *(["--evaluate-labels"] if args.evaluate_labels else []))
    run(HERE / "05_social_analytics/run.py")
    run(HERE / "06_statistical_validation/run.py")
    run(HERE / "07_prediction/run.py", *cutoff)
    run(HERE / "08_research_paper/run.py")


if __name__ == "__main__":
    main()
