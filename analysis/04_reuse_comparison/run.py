"""Run the research stage in dependency order."""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from stage_runner import run  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate-labels", action="store_true")
    options = parser.parse_args()
    run(HERE / "split.py")
    run(HERE / "reuse_matrix.py")
    run(HERE / "benchmark.py", *(["--evaluate"] if options.evaluate_labels else []))


if __name__ == "__main__":
    main()
