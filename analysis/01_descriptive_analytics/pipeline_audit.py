"""Measure how the known pipeline risks affect the local dumps.

The script reads the committed pipeline constants and the current outputs, so
the numbers can be reproduced after any rerun of the pipeline.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import csv
import importlib.util
import json
from collections import Counter, defaultdict
from datetime import date

from config import ROOT, TABLES, stage_data  # noqa: E402

DATA = TABLES
OUT = stage_data("01_descriptive_analytics")
REUSE = stage_data("03_reuse_methods")


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_reuse_json(name: str):
    return json.loads((REUSE / name).read_text(encoding="utf-8"))


classify = load_module("classify", ROOT / "analysis" / "03_reuse_methods" / "classify.py")
dataset = load_module("dataset", ROOT / "analysis" / "07_prediction" / "dataset.py")


def load_json(name: str):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def load_lines(name: str) -> list[dict]:
    with (DATA / f"{name}.jsonl").open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def load_csv() -> list[dict]:
    with (stage_data("07_prediction") / "analytics_dataset.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def parse_day(value):
    return dataset.parse_day(value)


def year_end(year: int) -> date:
    return dataset.year_end(year)


def event_years(fork: dict) -> dict[str, set[int]]:
    events = {"fork": {classify.year_of(fork.get("fork_created_at"))}}
    commit = parse_day(fork.get("first_own_commit"))
    events["own_commit"] = {commit.year} if commit else set()
    events["pr_created"] = {parse_day(p.get("created_at")).year for p in fork.get("prs") or [] if parse_day(p.get("created_at"))}
    events["pr_merged"] = {parse_day(p.get("merged_at")).year for p in fork.get("prs") or [] if parse_day(p.get("merged_at"))}
    return {name: {year for year in years if year is not None} for name, years in events.items()}


def audit_events(forks: list[dict]) -> dict:
    unequal = []
    after_snapshot = 0
    for fork in forks:
        events = event_years(fork)
        all_years = set().union(*events.values())
        if len(all_years) > 1:
            unequal.append({
                "repo_id": fork["repo_id"],
                "fork_owner": fork["fork_owner"],
                "category": fork["category"],
                "assigned_year": fork["fork_year"],
                "event_years": {name: sorted(years) for name, years in events.items()},
            })
        if any(parse_day(value) and parse_day(value) > dataset.SNAPSHOT_DATE for value in (
            fork.get("fork_created_at"), fork.get("first_own_commit"),
            *(p.get(key) for p in fork.get("prs") or [] for key in ("created_at", "merged_at")),
        )):
            after_snapshot += 1
    return {
        "forks_with_several_event_years": len(unequal),
        "by_category": dict(Counter(row["category"] for row in unequal)),
        "examples": unequal[:10],
        "forks_with_events_after_snapshot": after_snapshot,
    }


def audit_categories(forks: list[dict]) -> dict:
    signals = Counter()
    for fork in forks:
        signals[(
            bool(fork.get("own_commits")),
            (fork.get("functional_additions") or 0) >= 20,
            bool(fork.get("prs")),
            bool(fork.get("pr_merged")),
            fork["category"],
        )] += 1
    overlap = [
        (key, count) for key, count in signals.most_common() if sum(key[:4]) > 1
    ]
    return {
        "signal_combinations": [
            {
                "own_commits": key[0], "functional_change": key[1],
                "has_pr": key[2], "pr_merged": key[3],
                "category": key[4], "forks": value,
            }
            for key, value in sorted(signals.items(), key=lambda item: (-item[1], item[0]))
        ],
        "forks_with_several_signals": sum(count for _, count in overlap),
    }


def audit_panel(panel: list[dict], forks: list[dict], by_repo: list[dict]) -> dict:
    created = {row["repo_id"]: classify.year_of(row.get("created_at")) for row in by_repo}
    fallback = [row for row in panel if row["created"] and row["year"] == 2020 and created.get(row["repo_id"]) is None]
    positives_by_year = defaultdict(int)
    for row in panel:
        positives_by_year[row["year"]] += int(row["target_next_year"] == 1)
    forks_by_year = Counter(row["fork_year"] for row in forks)
    return {
        "repos_without_created_at": sorted(repo_id for repo_id, year in created.items() if year is None),
        "fallback_2020_rows": len(fallback),
        "panel_rows_by_year": dict(sorted(Counter(row["year"] for row in panel).items())),
        "derivative_targets_by_year": dict(sorted(positives_by_year.items())),
        "forks_by_year": dict(sorted((key, value) for key, value in forks_by_year.items() if key is not None)),
        "latest_year_is_censored": all(row["target_next_year"] is None for row in panel if row["year"] == max(positives_by_year)),
    }


def audit_snapshot(rows: list[dict], forks: list[dict], by_repo: list[dict], owners: list[dict], compares: list[dict]) -> dict:
    details = {}
    for repo in by_repo:
        for fork in repo.get("forks") or []:
            details[(repo["repo_id"], (fork.get("owner") or "").casefold(), (fork.get("name") or "").casefold())] = fork
    upstreams = {repo["repo_id"]: repo for repo in by_repo}
    owner_rows = {(row.get("login") or "").casefold(): row for row in owners}
    compares_by_key = {}
    for row in compares:
        compares_by_key[(row["repo_id"], (row.get("fork_owner") or "").casefold(), (row.get("fork_name") or "").casefold())] = row

    yearly_forks = defaultdict(list)
    for fork in forks:
        if fork["fork_year"] is not None:
            yearly_forks[(fork["repo_id"], fork["fork_year"])].append(fork)

    counts = Counter()
    for row in rows:
        year = int(row["year"])
        end = year_end(year)
        key = (row["repo_id"], year)
        upstream = upstreams.get(row["repo_id"], {})
        if parse_day(upstream.get("pushed_at")) and parse_day(upstream["pushed_at"]) > end:
            counts["rows_with_future_upstream_push"] += 1
        for fork in yearly_forks[key]:
            owner = (owner_rows.get((fork.get("fork_owner") or "").casefold()) or {}).get("user") or {}
            commit_dates = [
                parse_day(commit.get("date")) for commit in compares_by_key.get(
                    (fork["repo_id"], (fork.get("fork_owner") or "").casefold(), (fork.get("fork_name") or "").casefold()), {}
                ).get("commits") or []
            ]
            if any(day and day > end for day in commit_dates):
                counts["rows_with_future_commits"] += 1
                break
        for fork in yearly_forks[key]:
            detail = details.get((fork["repo_id"], (fork.get("fork_owner") or "").casefold(), (fork.get("fork_name") or "").casefold()), {})
            if parse_day(detail.get("pushed_at")) and parse_day(detail["pushed_at"]) > end:
                counts["rows_with_future_fork_push"] += 1
                break
            if parse_day(owner.get("created_at")) and parse_day(owner["created_at"]) > end:
                counts["rows_with_future_owner_creation"] += 1
                break
        if any(parse_day(p.get("merged_at")) and parse_day(p["merged_at"]) > end for fork in yearly_forks[key] for p in fork.get("prs") or []):
            counts["rows_with_future_pr_merge"] += 1

    constant = []
    for name in dataset.REPO_FEATURES:
        by_repo_values = defaultdict(set)
        for row in rows:
            by_repo_values[row["repo_id"]].add(row[name])
        if all(len(values) == 1 for values in by_repo_values.values()):
            constant.append(name)
    return {
        "future_dated_sources": dict(counts),
        "constant_across_years": constant,
        "constant_feature_count": len(constant),
        "rows_with_current_values": len(rows),
    }


def audit_missing(rows: list[dict]) -> dict:
    def zero_without_observations(count_column: str, feature: str) -> int:
        return sum(1 for row in rows if row[count_column] == "0" and row[feature] == "0")

    return {
        "rows_without_forks": sum(1 for row in rows if row["forks"] == "0"),
        "rows_without_forks_and_zero_fork_features": sum(
            1 for row in rows if row["forks"] == "0" and all(row[name] == "0" for name in dataset.FORK_FEATURES)
        ),
        "rows_without_mentions_zero_shares": zero_without_observations("mention_count_to_year", "relevant_mention_share"),
        "rows_without_publications_zero_code_share": zero_without_observations("publication_count_to_year", "publication_has_code_share"),
        "rows_with_zero_confidence_mean": sum(1 for row in rows if row["llm_confidence_mean"] == "0"),
        "rows_with_zero_owner_age_mean": sum(1 for row in rows if row["fork_owner_account_age_days_mean"] == "0"),
    }


def audit_pr_coverage(compares: list[dict], pulls: list[dict]) -> dict:
    zero_ahead = [row for row in compares if not row.get("ahead_by")]
    truncated = {row["upstream"] for row in pulls if row.get("pages", 0) >= 30}
    return {
        "compared_forks": len(compares),
        "forks_with_pr_lookup": len(pulls),
        "compared_forks_zero_ahead": len(zero_ahead),
        "upstreams_at_page_limit": sorted(truncated),
        "looked_up_without_pulls": sum(1 for row in pulls if not row.get("pulls")),
    }


def main() -> None:
    forks = load_reuse_json("forks_classified.json")
    panel = load_reuse_json("panel.json")
    rows = load_csv()
    report = {
        "snapshot_date": load_reuse_json("classification_manifest.json")["observed_through"],
        "events": audit_events(forks),
        "categories": audit_categories(forks),
        "panel": audit_panel(panel, forks, load_json("forks_by_repo.json")),
        "snapshot": audit_snapshot(
            rows, forks, load_json("forks_by_repo.json"), load_json("fork_owners.json"), load_json("fork_compare.json")
        ),
        "missing": audit_missing(rows),
        "pr_coverage": audit_pr_coverage(load_json("fork_compare.json"), load_json("fork_pulls.json")),
    }
    path = (stage_data("01_descriptive_analytics") / "pipeline-audit.json")
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{path}: {len(report)} checks")


if __name__ == "__main__":
    main()
