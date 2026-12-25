"""Run the research stage in dependency order."""
import argparse
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from stage_runner import run  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed-through", type=date.fromisoformat, required=True)
    options = parser.parse_args()
    run(HERE / "dataset.py")
    run(HERE / "temporal.py", "--observed-through", options.observed_through.isoformat())


if __name__ == "__main__":
    main()
