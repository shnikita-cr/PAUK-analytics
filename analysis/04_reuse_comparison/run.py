"""Run the research stage in dependency order."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from stage_runner import run  # noqa: E402


def main() -> None:
    evaluate = os.environ.get("PAUK_EVALUATE_LABELS") == "1"
    run(HERE / "split.py")
    run(HERE / "reuse_matrix.py")
    run(HERE / "benchmark.py", *(["--evaluate"] if evaluate else []))


if __name__ == "__main__":
    main()
