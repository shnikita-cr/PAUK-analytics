"""Run the research stage in dependency order."""
import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from stage_runner import run  # noqa: E402


def main() -> None:
    raw = os.environ.get("PAUK_OBSERVED_THROUGH")
    if raw is None:
        raise SystemExit("Set PAUK_OBSERVED_THROUGH or pass --observed-through to analysis/run_stage.py")
    observed_through = date.fromisoformat(raw).isoformat()
    run(HERE / "feature_matrix.py")
    run(HERE / "data_quality.py")
    run(HERE / "model_evaluation.py")
    run(HERE / "temporal_multitarget.py", "--observed-through", observed_through)
    run(HERE / "target_correlation.py")


if __name__ == "__main__":
    main()
