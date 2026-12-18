"""Export the authorship and department edges used to judge independence.

A fork counts as independent reuse only when its owner shares no author with
the upstream, so the person side of the graph has to be in the local files.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import json

from config import TABLES  # noqa: E402
from neo4j_client import query as graph_query

DATA = TABLES
DATA.mkdir(parents=True, exist_ok=True)



def dump(name: str, query: str) -> None:
    rows = graph_query(query)["rows"]
    path = DATA / f"{name}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    print(f"{name}: {len(rows)} rows")


dump(
    "authored",
    '01_descriptive_analytics/extract/authored',
)
dump(
    "person_departments",
    '01_descriptive_analytics/extract/person_departments',
)
dump(
    "departments",
    '01_descriptive_analytics/extract/departments',
)
