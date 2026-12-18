"""Save every graph query result to JSONL before the EDA notebooks are run.

The notebooks read these files instead of connecting to Neo4j, so a later run
needs no live graph and the tables keep the date of the underlying dump.
"""

from __future__ import annotations

import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import graph_report  # noqa: E402

GRAPH = sys.argv[1] if len(sys.argv) > 1 else "pauk"


def main() -> None:
    profile = graph_report.load_profile(GRAPH)
    paths = sorted(profile.cypher_dir.rglob("*.cypher"))
    driver = graph_report.connect(profile)
    try:
        results_by_path = {path: graph_report.run_file(driver, profile, path) for path in paths}
    finally:
        driver.close()
    graph_report.save_results(profile, results_by_path, datetime.now(UTC).isoformat())
    rows = sum(len(result.frame) for results in results_by_path.values() for result in results)
    print(f"{profile.name}: {len(paths)} files, {rows} rows -> {graph_report.query_dir(profile)}")


if __name__ == "__main__":
    main()
