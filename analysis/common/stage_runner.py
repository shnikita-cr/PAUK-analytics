"""Execute stage scripts with the active interpreter and repository working directory."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def stage_code(folder: Path) -> str:
    """Short stage code: 07_prediction gives 07, 07_5_graph_visualization gives 07.5."""
    number, _, rest = folder.name.partition("_")
    sub, _, _ = rest.partition("_")
    return f"{number}.{sub}" if sub.isdigit() else number


def run(script: Path, *args: str) -> None:
    print(f"Running {script.relative_to(ROOT)}", flush=True)
    subprocess.run([sys.executable, str(script), *args], cwd=ROOT, check=True)
