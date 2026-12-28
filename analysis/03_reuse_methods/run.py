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
    collect = os.environ.get("PAUK_COLLECT") == "1"
    if collect:
        for name in ("forks.py", "owners.py", "compare.py", "prs.py"):
            run(HERE / name)
    run(HERE / "classify.py", "--observed-through", observed_through)
    run(HERE / "history.py", *([] if collect else ["--offline"]))
    if collect:
        run(HERE / "repository_events.py", "--refresh")
        for name in ("openalex_citations.py", "corpus.py", "imports_deps/pypi_names.py",
                     "imports_deps/downstream.py", "fedot/family.py", "fedot/dependents.py"):
            run(HERE / name)


if __name__ == "__main__":
    main()
