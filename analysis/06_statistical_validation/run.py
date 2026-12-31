"""Run the research stage in dependency order."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from stage_runner import run  # noqa: E402


def main() -> None:
    run(HERE / "sensitivity.py")
    run(HERE / "reuse_sensitivity.py")


if __name__ == "__main__":
    main()
