"""Collect the dated star history of every repository in the annual panel.

The weekly series endpoint returns the number of new stars per day. Yearly
counts come from those weeks, never from a current counter. Raw pages stay on
disk so a later run needs no network access.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import json
from collections import defaultdict
from datetime import UTC, datetime

import gh  # noqa: E402
from config import GITHUB, TABLES, stage_data  # noqa: E402

DATA = TABLES
OUT = stage_data("03_reuse_methods")
RAW = GITHUB / "raw" / "star_history"
RAW.mkdir(parents=True, exist_ok=True)


def load_json(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def week_year(week: int) -> int:
    return datetime.fromtimestamp(week, UTC).year


def main() -> None:
    panel = json.loads((OUT / "panel.json").read_text(encoding="utf-8"))
    ownership = {row["id"]: row for row in load_json("repo_ownership.json")}
    repo_ids = sorted({row["repo_id"] for row in panel if row["repo_id"] in ownership})
    rows = []

    for index, repo_id in enumerate(repo_ids, start=1):
        meta_row = ownership[repo_id]
        owner, name = meta_row["owner"], meta_row["name"]
        key = f"{owner}__{name}".lower()
        path = RAW / f"{key}.json"
        if path.is_file():
            record = json.loads(path.read_text(encoding="utf-8"))
        else:
            status, meta = gh.get(f"{gh.API}/repos/{owner}/{name}")
            weeks, pages = gh.paged(
                f"{gh.API}/repos/{owner}/{name}/stargazers/history", limit=100, per_page=30
            )
            record = {
                "repo_id": repo_id,
                "owner": owner,
                "name": name,
                "status": status,
                "pages": pages,
                "current_stars": meta.get("stargazers_count") if isinstance(meta, dict) else None,
                "captured_at": datetime.now(UTC).isoformat(),
                "weeks": weeks,
            }
            path.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")

        by_year: dict[int, int] = defaultdict(int)
        for week in record["weeks"]:
            by_year[week_year(week["week"])] += sum(week["days"])
        rows.append({
            "repo_id": repo_id,
            "owner": owner,
            "name": name,
            "status": record["status"],
            "pages": record["pages"],
            "current_stars": record["current_stars"],
            "history_sum": sum(by_year.values()),
            "stars_by_year": {str(year): by_year[year] for year in sorted(by_year)},
            "captured_at": record["captured_at"],
        })
        print(
            f"[{index}/{len(repo_ids)}] {owner}/{name}: {len(record['weeks'])} weeks, "
            f"{rows[-1]['history_sum']} stars, api={record['current_stars']}",
            flush=True,
        )

    (DATA / "star_history.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    matched = sum(row["history_sum"] == row["current_stars"] for row in rows)
    print(f"repositories: {len(rows)}, history matches current stars: {matched}")
    print(f"{DATA / 'star_history.json'}")


if __name__ == "__main__":
    main()
