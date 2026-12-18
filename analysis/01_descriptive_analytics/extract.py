"""Dump the PAUK graph and document data into JSONL files under `data/`.

The only step that reads the two databases; everything after it works from
these files, so one snapshot is enough for a full run. Read-only.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import json

from mongo import documents
from config import TABLES  # noqa: E402
from neo4j_client import query as graph_query
from settings import required

DATA = TABLES
DATA.mkdir(parents=True, exist_ok=True)


def dump(name: str, rows: list[dict]) -> None:
    path = DATA / f"{name}.jsonl"
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    print(f"{name}: {len(rows)} rows -> {path}")


def mongo_rows(name: str, projection: dict, query: dict | None = None) -> list[dict]:
    return documents(name, projection=projection, filter_=query, offline=False)


repos = mongo_rows("repositories", {
    "_id": 0, "id": 1, "name": 1, "url": 1, "owner_login": 1, "is_fork": 1,
    "forks_num": 1, "stars_num": 1, "language": 1, "archived": 1, "description": 1,
    "contributors": 1, "publication_ids": 1, "cited_urls": 1, "last_updated": 1,
    "has_readme": 1, "license": 1,
})
dump("repositories", repos)

persons = mongo_rows("persons", {
    "_id": 0, "id": 1, "name_en": 1, "name_raw": 1, "emails": 1, "department_ids": 1,
})
dump("persons", persons)

pubs = mongo_rows("publications", {
    "_id": 0, "id": 1, "year": 1, "title": 1, "doi": 1, "has_code": 1,
    "publication_date": 1,
})
dump("publications", pubs)

links = documents("repo_links", projection={"_id": 0, "publication_id": 1, "links": 1}, offline=False)
flat = []
for row in links:
    for link in row.get("links") or []:
        flat.append({
            "publication_id": row.get("publication_id"),
            "url": link.get("url"),
            "is_relevant": link.get("is_relevant"),
            "host": link.get("host"),
        })
dump("repo_links", flat)

profiles = documents("github_profiles", projection={"_id": 0}, offline=False)
dump("github_profiles", profiles)



def graph_rows(query: str, **params) -> list[dict]:
    return graph_query(query, parameters=params)["rows"]


graph_repos = graph_rows(
    '01_descriptive_analytics/extract/graph_repositories'
)
dump("graph_repositories", graph_repos)

graph_persons = graph_rows(
    '01_descriptive_analytics/extract/graph_persons_github'
)
dump("graph_persons_github", graph_persons)

graph_profiles = graph_rows(
    '01_descriptive_analytics/extract/graph_profiles'
)
dump("graph_profiles", graph_profiles)

implements = graph_rows(
    '01_descriptive_analytics/extract/implements'
)
dump("implements", implements)

mentions = graph_rows(
    '01_descriptive_analytics/extract/mentions'
)
dump("mentions", mentions)

print("mongo db:", required("MONGO_DB"))
