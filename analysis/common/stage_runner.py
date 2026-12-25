"""Execute stage scripts with the active interpreter and repository working directory."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def run(script: Path, *args: str) -> None:
    print(f"Running {script.relative_to(ROOT)}", flush=True)
    subprocess.run([sys.executable, str(script), *args], cwd=ROOT, check=True)
