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
    parser.add_argument("--collect", action="store_true", help="Allow external API acquisition")
    options = parser.parse_args()
    if options.collect:
        for name in ("forks.py", "owners.py", "compare.py", "prs.py"):
            run(HERE / name)
    run(HERE / "classify.py", "--observed-through", options.observed_through.isoformat())
    run(HERE / "history.py", *([] if options.collect else ["--offline"]))
    if options.collect:
        for name in ("openalex_citations.py", "corpus.py", "imports_deps/01_pypi_names.py",
                     "imports_deps/02_downstream.py", "fedot/01_family.py", "fedot/02_dependents.py"):
            run(HERE / name)


if __name__ == "__main__":
    main()
