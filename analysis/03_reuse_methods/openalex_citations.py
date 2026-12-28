"""Collect OpenAlex reverse citations for the source publications of the graph.

Every publication that implements an ITMO repository already carries its
OpenAlex id in the graph dump, so the works citing it come straight from the
OpenAlex API without any identifier mapping. Raw pages are cached on disk, so
a repeat run needs no network access. The result, `data/openalex_cited_by.jsonl`,
has one row per (source publication, citing publication) pair.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import json
import re
from datetime import UTC, datetime

from cache import write_json  # noqa: E402
from config import TABLES, stage_data  # noqa: E402
from openalex import API, API_KEY, MAILTO, cached_get

DATA = TABLES
OUT_FILE = DATA / "openalex_cited_by.jsonl"

SELECT = "id,doi,title,publication_year"
OPENALEX_ID = re.compile(r"^W\d+$")


def normalize_doi(value: str | None) -> str:
    if not value:
        return ""
    return value.removeprefix("https://doi.org/").removeprefix("http://doi.org/").lower()


def citing_works(source_id: str) -> list[dict]:
    """All works that cite `source_id`, following the OpenAlex cursor pagination."""
    works: list[dict] = []
    cursor = "*"
    while cursor:
        params = {
            "filter": f"cites:{source_id}",
            "per-page": "200",
            "cursor": cursor,
            "select": SELECT,
        }
        if MAILTO:
            params["mailto"] = MAILTO
        if API_KEY:
            params["api_key"] = API_KEY
        page = cached_get(f"{API}/works", params)
        works.extend(page.get("results", []))
        cursor = page.get("meta", {}).get("next_cursor")
    return works


def main() -> None:
    implements = [
        json.loads(line)
        for line in (DATA / "implements.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    all_sources = sorted({row["publication_id"] for row in implements})
    # Manually added workshop papers have no OpenAlex id, so they cannot be
    # looked up; the rest of the corpus carries OpenAlex ids natively.
    unknown = [s for s in all_sources if not OPENALEX_ID.match(s)]
    sources = [s for s in all_sources if OPENALEX_ID.match(s)]
    print(f"sources with OpenAlex id: {len(sources)} | skipped (manual ids): {len(unknown)}")
    repo_of: dict[str, set[str]] = {}
    for row in implements:
        repo_of.setdefault(row["publication_id"], set()).add(row["repo_id"])

    graph = [
        json.loads(line)
        for line in (DATA / "publications.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    graph_ids = {row["id"] for row in graph}
    graph_dois = {normalize_doi(row.get("doi")) for row in graph if row.get("doi")}

    rows = []
    coverage = []
    for i, source in enumerate(sources, 1):
        works = citing_works(source)
        coverage.append({"source": source, "captured_at": datetime.now(UTC).isoformat(),
                         "records": len(works), "dated_complete": all(w.get("publication_year") for w in works)})
        for work in works:
            citing_id = re.sub(r"^.*/", "", work.get("id") or "")
            doi = normalize_doi(work.get("doi"))
            rows.append(
                {
                    "source": source,
                    "source_repos": sorted(repo_of[source]),
                    "citing_id": citing_id,
                    "doi": doi,
                    "title": work.get("title"),
                    "year": work.get("publication_year"),
                    "in_graph": citing_id in graph_ids or (doi and doi in graph_dois),
                }
            )
        print(f"[{i}/{len(sources)}] {source}: running total {len(rows)}", flush=True)

    with OUT_FILE.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    write_json(stage_data("03_reuse_methods") / "citation_coverage.json", coverage)
    assert len({r["source"] for r in rows}) <= len(sources)
    in_graph = sum(1 for r in rows if r["in_graph"])
    print(f"sources: {len(sources)} | citing rows: {len(rows)} | citing works inside the graph: {in_graph}")
    print(f"written: {OUT_FILE}")


if __name__ == "__main__":
    main()
