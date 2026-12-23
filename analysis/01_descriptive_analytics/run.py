"""Prepare local descriptive tables before notebook execution."""

import subprocess
import sys
from pathlib import Path

from department_topics import save_stage_one

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
from scientific_data import save_scientific_tables  # noqa: E402

from neo4j_client import snapshot_directory  # noqa: E402


def main():
    for name in ("extract.py", "extract_people.py", "itmo_repos.py", "openalex_people.py"):
        print(name, flush=True)
        subprocess.run([sys.executable, str(HERE / name)], check=True)
    save_stage_one(snapshot_directory())
    save_scientific_tables()


if __name__ == "__main__":
    main()
