"""Export the authorship and department edges used to judge independence.

A fork counts as independent reuse only when its owner shares no author with
the upstream, so the person side of the graph has to be in the local files.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import TABLES  # noqa: E402


import json
import os

from neo4j import GraphDatabase

DATA = TABLES
DATA.mkdir(parents=True, exist_ok=True)

driver = GraphDatabase.driver(
    os.environ.get("NEO4J_URI", "bolt://neo4j:7687"),
    auth=(os.environ.get("NEO4J_USER", "neo4j"), os.environ.get("NEO4J_PASSWORD", "")),
)


def dump(name: str, query: str) -> None:
    with driver.session() as session:
        rows = [dict(record) for record in session.run(query)]
    path = DATA / f"{name}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    print(f"{name}: {len(rows)} rows")


dump(
    "authored",
    "MATCH (p:Person)-[:AUTHORED]->(pub:Publication) "
    "RETURN p.id AS person_id, pub.id AS publication_id",
)
dump(
    "person_departments",
    "MATCH (p:Person)-[:BELONGS_TO]->(d:Department) "
    "RETURN p.id AS person_id, d.id AS department_id, "
    "coalesce(d.name_en, d.name_ru) AS department, "
    "d.name_en AS department_en, d.name_ru AS department_ru",
)
dump(
    "departments",
    "MATCH (d:Department) RETURN d.id AS id, "
    "coalesce(d.name_en, d.name_ru) AS name, "
    "d.name_en AS name_en, d.name_ru AS name_ru",
)
driver.close()
