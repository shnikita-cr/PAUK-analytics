"""Run the scripts and notebooks of one or more analysis stage folders."""

import argparse
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "common"))
from stage_runner import run, stage_code  # noqa: E402


def stage_folders() -> list[Path]:
    return sorted(p for p in ROOT.iterdir()
                  if p.is_dir() and p.name[:2].isdigit() and (p / "run.py").is_file())


def resolve_stage(token: str, available: list[Path]) -> Path:
    candidate = ROOT.parent / token
    for folder in available:
        if token in (folder.name, stage_code(folder)) or candidate.resolve() == folder.resolve():
            return folder
    raise SystemExit(f"Unknown stage: {token}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stages", nargs="*", help="Stage numbers or folder paths; all stages by default")
    parser.add_argument("--scripts-only", action="store_true", help="Run only run.py of each stage")
    parser.add_argument("--notebooks-only", action="store_true", help="Run only notebooks of each stage")
    parser.add_argument("--observed-through", type=date.fromisoformat)
    parser.add_argument("--collect", action="store_true", help="Allow external API acquisition in stage 03")
    parser.add_argument("--evaluate-labels", action="store_true")
    args = parser.parse_args()
    run_scripts = not args.notebooks_only or args.scripts_only
    run_notebooks = not args.scripts_only or args.notebooks_only

    for key, value in dotenv_values(ROOT.parent / ".env").items():
        if value is not None:
            os.environ.setdefault(key, value)
    if args.observed_through:
        os.environ["PAUK_OBSERVED_THROUGH"] = args.observed_through.isoformat()
    if args.collect:
        os.environ["PAUK_COLLECT"] = "1"
    if args.evaluate_labels:
        os.environ["PAUK_EVALUATE_LABELS"] = "1"

    available = stage_folders()
    selected = [resolve_stage(token, available) for token in args.stages] if args.stages else available
    for folder in selected:
        if run_scripts:
            run(folder / "run.py")
        if run_notebooks:
            for notebook in sorted(folder.glob("*.ipynb")):
                print(f"Executing {notebook.relative_to(ROOT.parent)}", flush=True)
                subprocess.run([sys.executable, "-m", "jupyter", "execute", str(notebook), "--inplace"],
                               cwd=ROOT.parent, check=True)


if __name__ == "__main__":
    main()
