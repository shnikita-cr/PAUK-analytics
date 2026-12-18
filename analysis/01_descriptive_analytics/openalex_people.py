"""Load person-level research metrics from OpenAlex into the analysis data.

Graph Person nodes carry `openalex_id` for nearly all people, but `h_index`,
`works_count` and `cited_by_count` stay empty in the dump (PAUK issue #302).
Rather than rebuild the product graph, fetch the metrics for the ids the graph
already knows: batches of 100 ids, raw pages in the shared disk cache, so a
repeat run needs no network access. The result, `data/openalex_people.jsonl`,
has one row per OpenAlex author id and lists every graph person sharing it.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import TABLES  # noqa: E402


import json
import os
import re

from neo4j import GraphDatabase

from openalex import API, API_KEY, MAILTO, cached_get  # noqa: E402

# Importing `openalex` also loads the repository .env, which carries NEO4J_*
# for the graph driver below.
DATA = TABLES
OUT_FILE = DATA / "openalex_people.jsonl"
BATCH = 100
# h_index lives inside the nested summary_stats object, so it cannot be
# selected as a top-level field.
SELECT = "id,display_name,summary_stats,works_count,cited_by_count"
# Person.openalex_id stores OpenAlex author ids ("A..."), not work ids ("W...").
OPENALEX_ID = re.compile(r"^A\d+$")


def graph_person_ids() -> dict[str, list[str]]:
    """Map every OpenAlex id in the graph to the person ids that carry it."""
    driver = GraphDatabase.driver(
        os.environ.get("NEO4J_URI", "bolt://localhost:7687"),
        auth=(os.environ.get("NEO4J_USER", "neo4j"), os.environ.get("NEO4J_PASSWORD", "")),
    )
    query = (
        "MATCH (p:Person) WHERE p.openalex_id IS NOT NULL "
        "RETURN p.id AS person_id, p.openalex_id AS openalex_id"
    )
    with driver.session() as session:
        rows = [dict(record) for record in session.run(query)]
    driver.close()
    grouped: dict[str, list[str]] = {}
    skipped = 0
    for row in rows:
        oa = str(row["openalex_id"]).strip()
        if OPENALEX_ID.match(oa):
            grouped.setdefault(oa, []).append(str(row["person_id"]))
        else:
            skipped += 1
    print(f"graph persons with openalex_id: {len(rows)} | usable ids: {len(grouped)} | skipped: {skipped}")
    return grouped


def _auth_params() -> dict:
    params = {}
    if MAILTO:
        params["mailto"] = MAILTO
    if API_KEY:
        params["api_key"] = API_KEY
    return params


def author_row(author: dict, grouped: dict[str, list[str]], oid: str) -> dict:
    # A merged author answers a direct request under another id, so the metrics
    # are stored under the id the graph carries, and the true target is noted.
    return {
        "openalex_id": oid,
        "person_ids": sorted(grouped[oid]),
        "display_name": author.get("display_name"),
        "h_index": (author.get("summary_stats") or {}).get("h_index"),
        "works_count": author.get("works_count"),
        "cited_by_count": author.get("cited_by_count"),
        "openalex_target": re.sub(r"^.*/", "", author.get("id") or ""),
    }


def authors_by_ids(ids: list[str]) -> list[dict]:
    """OpenAlex author records for one batch of ids, following cursor pagination."""
    authors: list[dict] = []
    cursor = "*"
    while cursor:
        params = {
            "filter": "ids.openalex:" + "|".join(ids),
            "per-page": str(BATCH),
            "select": SELECT,
            **_auth_params(),
        }
        page = cached_get(f"{API}/authors", params)
        authors.extend(page.get("results", []))
        cursor = page.get("meta", {}).get("next_cursor")
    return authors


def main() -> None:
    grouped = graph_person_ids()
    ids = sorted(grouped)
    rows: dict[str, dict] = {}
    for start in range(0, len(ids), BATCH):
        batch = ids[start : start + BATCH]
        for author in authors_by_ids(batch):
            oid = re.sub(r"^.*/", "", author.get("id") or "")
            if oid in grouped:
                rows[oid] = author_row(author, grouped, oid)
        done = min(start + BATCH, len(ids))
        print(f"[{done}/{len(ids)}] fetched so far: {len(rows)}", flush=True)

    # The batched ids.openalex filter silently drops some live author records,
    # while a direct request returns them, so missed ids go one by one.
    missing = [oid for oid in ids if oid not in rows]
    for i, oid in enumerate(missing, 1):
        try:
            author = cached_get(f"{API}/authors/{oid}", dict(_auth_params()))
        except Exception:
            continue
        if oid in grouped:
            rows[oid] = author_row(author, grouped, oid)
        if i % 200 == 0 or i == len(missing):
            print(f"[single {i}/{len(missing)}] recovered so far: {len(rows)}", flush=True)

    still = [oid for oid in missing if oid not in rows]
    assert len(rows) <= len(ids)
    assert all(r["person_ids"] for r in rows.values())
    with OUT_FILE.open("w", encoding="utf-8") as handle:
        for row in rows.values():
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"ids not returned by OpenAlex (merged or deleted): {len(still)}")
    if still:
        print("first missing:", ", ".join(still[:10]))
    print(f"written: {OUT_FILE}")


if __name__ == "__main__":
    main()
