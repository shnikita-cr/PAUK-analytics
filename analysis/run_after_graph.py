"""Run local post-graph research stages without collecting new API records."""
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def run(path, *args):
    print(f"Running {path}", flush=True)
    subprocess.run([sys.executable, str(ROOT / path), *args], cwd=ROOT.parent, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed-through", type=date.fromisoformat, required=True)
    parser.add_argument("--evaluate-labels", action="store_true")
    args = parser.parse_args()
    run("03_reuse_methods/classify.py", "--observed-through", args.observed_through.isoformat())
    run("04_reuse_comparison/split.py")
    run("04_reuse_comparison/reuse_matrix.py")
    run("04_reuse_comparison/benchmark.py", *(["--evaluate"] if args.evaluate_labels else []))
    run("06_statistical_validation/sensitivity.py")
    run("06_statistical_validation/reuse_sensitivity.py")
    run("07_prediction/dataset.py")
    run("07_prediction/temporal.py", "--observed-through", args.observed_through.isoformat())
    run("05_social_analytics/contact_analysis.py")
    run("08_research_paper/research_tables.py")


if __name__ == "__main__":
    main()
