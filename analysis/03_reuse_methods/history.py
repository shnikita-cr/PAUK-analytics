"""Collect the dated star history of every repository in the annual panel.

The weekly series endpoint returns the number of new stars per day. Yearly
counts come from those weeks, never from a current counter. Raw pages stay on
disk so a later run needs no network access.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import csv
import json
from collections import defaultdict
from datetime import UTC, datetime, timedelta

import gh  # noqa: E402
from cache import write_json  # noqa: E402
from config import GITHUB, TABLES, stage_data  # noqa: E402

DATA = TABLES
OUT = stage_data("03_reuse_methods")
RAW = GITHUB / "raw" / "star_history"
RAW.mkdir(parents=True, exist_ok=True)


def load_json(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def daily_counts(weeks):
    for week in weeks:
        start = datetime.fromtimestamp(week["week"], UTC).date()
        for offset, count in enumerate(week["days"]):
            yield start + timedelta(days=offset), count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    panel = json.loads((OUT / "panel.json").read_text(encoding="utf-8"))
    ownership = {row["id"]: row for row in load_json("repo_ownership.json")}
    repo_ids = sorted({row["repo_id"] for row in panel if row["repo_id"] in ownership})
    if args.offline:
        missing = []
        for repo_id in repo_ids:
            row = ownership[repo_id]
            key = f"{row['owner']}__{row['name']}".lower()
            if not (RAW / f"{key}.json").is_file():
                missing.append(key)
        if missing:
            parser.error(f"Missing star history cache ({len(missing)} repositories): "
                         f"{', '.join(missing[:10])}. Run history.py to collect missing records.")
    rows = []
    daily = []

    for index, repo_id in enumerate(repo_ids, start=1):
        meta_row = ownership[repo_id]
        owner, name = meta_row["owner"], meta_row["name"]
        key = f"{owner}__{name}".lower()
        path = RAW / f"{key}.json"
        if path.is_file():
            record = json.loads(path.read_text(encoding="utf-8"))
        else:
            if args.offline:
                raise FileNotFoundError(path)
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
            write_json(path, record)

        by_year: dict[int, int] = defaultdict(int)
        for day, count in daily_counts(record["weeks"]):
            by_year[day.year] += count
            daily.append((repo_id, day.isoformat(), count, record["captured_at"]))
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

    OUT.mkdir(parents=True, exist_ok=True)
    daily_path = OUT / "star_history_daily.csv"
    temporary = daily_path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("repo_id", "date_utc", "stars", "captured_at"))
        writer.writerows(daily)
    temporary.replace(daily_path)
    write_json(OUT / "star_history.json", rows)
    matched = sum(row["history_sum"] == row["current_stars"] for row in rows)
    print(f"repositories: {len(rows)}, history matches current stars: {matched}")
    print(f"{OUT / 'star_history.json'}")


if __name__ == "__main__":
    main()
