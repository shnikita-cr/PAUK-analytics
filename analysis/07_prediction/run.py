"""Run the research stage in dependency order."""
import importlib.util
import json
import os
import sys
from datetime import date
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from metric_percentages import write_percentages  # noqa: E402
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
    run(HERE / "text_sensitivity.py")
    from config import stage_data

    out = stage_data("07_prediction")
    if importlib.util.find_spec("torch") is not None:
        run(HERE / "gnn_experiment.py")
    else:
        for name in ("gnn_metrics.csv", "gnn_predictions.csv"):
            (out / name).unlink(missing_ok=True)
        (out / "gnn_status.json").write_text(json.dumps({
            "status": "requires_gnn_extra", "command": "uv run --extra gnn python analysis/run_stage.py 07"
        }, indent=2), encoding="utf-8")

    write_percentages(out, ("temporal_metrics", "snapshot_metrics", "gnn_metrics", "text_sensitivity"))


if __name__ == "__main__":
    main()
