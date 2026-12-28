"""Run the research stage in dependency order."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from stage_runner import run  # noqa: E402

from config import ROOT  # noqa: E402


def main() -> None:
    run(ROOT / "export_data.py", "--source", "neo4j", "--stage", "05_social_analytics")
    run(HERE / "contact_analysis.py")


if __name__ == "__main__":
    main()
