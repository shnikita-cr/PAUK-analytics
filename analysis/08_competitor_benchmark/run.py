"""Run comparisons on the outputs of stages 04 and 07."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from stage_runner import run  # noqa: E402


if __name__ == "__main__":
    run(HERE / "benchmark.py")
