"""Evaluate dated fork activity with expanding calendar-year splits."""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from datetime import date
from itertools import combinations
from pathlib import Path

import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import TABLES, stage_data  # noqa: E402

OUT = stage_data("07_prediction")
STAGE03 = stage_data("03_reuse_methods")
BASE = ["age_years", "forks_to_year", "forks_in_year"]
ACTIVITY = ["owner_commit_forks_to_year", "owner_commit_forks_in_year"]
STARS = ["stars_to_year", "stars_in_year"]
SCIENCE = ["papers_to_year", "authors_to_year", "mean_author_degree"]
FEATURES = {
    "popularity": BASE + STARS,
    "popularity_activity": BASE + STARS + ACTIVITY,
    "popularity_science": BASE + STARS + SCIENCE,
    "all": BASE + STARS + ACTIVITY + SCIENCE,
}
TARGET = "observed_owner_commit_next_year"


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_lines(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def day(value):
    return date.fromisoformat(value[:10]) if value else None


def fork_key(owner, name):
    return f"{owner}/{name.split('/')[-1]}".casefold()


def observations(selection, upstreams, compares, through):
    """Require complete observed lists and comparison commit arrays."""
    by_repo = {r["repo_id"]: r for r in upstreams}
    comparisons = {
        (r["repo_id"], fork_key(r["fork_owner"], r["fork_name"])): r for r in compares
        if r.get("fork_owner") and r.get("fork_name")
    }
    accepted, coverage = {}, []
    for rid in sorted(selection):
        repo = by_repo.get(rid, {})
        born = day(repo.get("created_at"))
        forks = repo.get("forks", [])
        reason = None
        if repo.get("api_status") != 200 or born is None:
            reason = "missing_repository_metadata"
        elif len(forks) != repo.get("api_forks") or len({f["id"] for f in forks}) != len(forks):
            reason = "incomplete_fork_list"
        created, owner_commits = Counter(), Counter()
        if reason is None:
            for f in forks:
                start = day(f.get("created_at"))
                if start is None or not f.get("owner") or not f.get("name"):
                    reason = "missing_fork_identity_or_date"
                    break
                if start > through:
                    continue
                if start < born:
                    reason = "fork_precedes_repository"
                    break
                row = comparisons.get((rid, fork_key(f["owner"], f["name"])), {})
                commits = row.get("commits") or []
                if row.get("status") != 200 or row.get("total_commits") != len(commits):
                    reason = "incomplete_comparison"
                    break
                if any(not c.get("date") for c in commits):
                    reason = "missing_commit_date"
                    break
                created[start.year] += 1
                dates = [day(c["date"]) for c in commits
                         if (c.get("login") or "").casefold() == f["owner"].casefold()]
                first = min((d for d in dates if start <= d <= through), default=None)
                if first:
                    owner_commits[first.year] += 1
        coverage.append({"repo_id": rid, "included": reason is None, "reason": reason or "complete_observed_lists"})
        if reason is None:
            accepted[rid] = (born, created, owner_commits)
    return accepted, coverage


def science_by_year(repo_ids, publications, authored, implements, years):
    """Rebuild retrospective coauthorship degrees from dated publications."""
    pub_year = {p["id"]: int(p["year"]) for p in publications if p.get("year")}
    authors = defaultdict(set)
    for row in authored:
        authors[row["publication_id"]].add(row["person_id"])
    by_year = defaultdict(list)
    for pub, year in pub_year.items():
        by_year[year].append(pub)
    repo_pubs = defaultdict(set)
    for row in implements:
        if row["repo_id"] in repo_ids and row["publication_id"] in pub_year:
            repo_pubs[row["repo_id"]].add(row["publication_id"])
    neighbours = defaultdict(set)
    values = {}
    for year in range(min(min(years), min(pub_year.values(), default=min(years))), max(years) + 1):
        for pub in by_year[year]:
            for a, b in combinations(sorted(authors[pub]), 2):
                neighbours[a].add(b)
                neighbours[b].add(a)
        if year not in years:
            continue
        for rid in repo_ids:
            papers = {p for p in repo_pubs[rid] if pub_year[p] <= year}
            people = set().union(*(authors[p] for p in papers))
            values[(rid, year)] = {
                "papers_to_year": len(papers), "authors_to_year": len(people),
                "mean_author_degree": sum(len(neighbours[p]) for p in people) / len(people) if people else 0,
            }
    return values


def build_rows(accepted, stars, science, through):
    last_year = through.year if (through.month, through.day) == (12, 31) else through.year - 1
    rows = []
    for rid, (born, forks, commits) in accepted.items():
        history = stars.get(rid, {})
        captured = day(history.get("captured_at"))
        valid = (history.get("status") == 200 and captured is not None
                 and history.get("history_sum") == history.get("current_stars"))
        counts = {int(k): v for k, v in history.get("stars_by_year", {}).items()}
        for year in range(born.year, last_year):
            star_ok = valid and captured >= date(year, 12, 31)
            rows.append({
                "repo_id": rid, "year": year, "age_years": year - born.year,
                "forks_to_year": sum(v for y, v in forks.items() if y <= year),
                "forks_in_year": forks[year],
                "owner_commit_forks_to_year": sum(v for y, v in commits.items() if y <= year),
                "owner_commit_forks_in_year": commits[year],
                "stars_to_year": sum(v for y, v in counts.items() if y <= year) if star_ok else None,
                "stars_in_year": counts.get(year, 0) if star_ok else None,
                **science[(rid, year)],
                TARGET: int(commits[year + 1] > 0),
                "observed_fork_next_year": int(forks[year + 1] > 0),
            })
    return pd.DataFrame(rows)


def scores(y, predicted):
    return {
        "average_precision": average_precision_score(y, predicted),
        "roc_auc": roc_auc_score(y, predicted) if y.nunique() == 2 else None,
    }


def evaluate(frame):
    rows = []
    predictions = []
    for year in sorted(frame.year.unique()):
        train = frame[frame.year < year]
        test = frame[frame.year == year]
        if train[TARGET].nunique() < 2 or test[TARGET].nunique() < 2:
            continue
        y = test[TARGET]
        baseline = {
            "constant_prevalence": [train[TARGET].mean()] * len(test),
            "fork_popularity_rank": test.forks_to_year.to_numpy(),
            "prior_activity_rank": test.owner_commit_forks_to_year.to_numpy(),
        }
        estimators = {
            "logistic": lambda: make_pipeline(
                SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                StandardScaler(), LogisticRegression(max_iter=1000, class_weight="balanced")),
            "random_forest": lambda: make_pipeline(
                SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
                RandomForestClassifier(n_estimators=300, max_depth=5, min_samples_leaf=5,
                                       class_weight="balanced", random_state=42, n_jobs=1)),
        }
        runs = [(name, "baseline", pred) for name, pred in baseline.items()]
        for group, fields in FEATURES.items():
            for name, factory in estimators.items():
                model = factory().fit(train[fields], train[TARGET])
                runs.append((name, group, model.predict_proba(test[fields])[:, 1]))
        for name, group, pred in runs:
            rows.append({"test_year": year, "train_rows": len(train), "test_rows": len(test),
                         "positives": int(y.sum()), "prevalence": y.mean(), "model": name,
                         "features": group, **scores(y, pred)})
            predictions.extend({"repo_id": rid, "year": year, "actual": int(actual),
                                "model": name, "features": group, "score": float(score)}
                               for rid, actual, score in zip(test.repo_id, y, pred, strict=True))
    return pd.DataFrame(rows), pd.DataFrame(predictions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--observed-through", required=True, type=date.fromisoformat,
                        help="Latest date covered by all input lists and comparisons")
    args = parser.parse_args()
    selected = read_json(STAGE03 / "selection.json")["repo_ids"]
    accepted, coverage = observations(
        selected, read_json(TABLES / "forks_by_repo.json"),
        read_json(TABLES / "fork_compare.json"), args.observed_through)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "temporal_manifest.json").unlink(missing_ok=True)
    for name in ("temporal_metrics.csv", "temporal_predictions.csv", "temporal_dataset.csv"):
        (OUT / name).unlink(missing_ok=True)
    pd.DataFrame(coverage).to_csv(OUT / "temporal_coverage.csv", index=False)
    if not accepted:
        raise ValueError("No repositories meet the observed-list coverage criteria")
    years = set(range(min(born.year for born, _, _ in accepted.values()), args.observed_through.year + 1))
    science = science_by_year(accepted, read_lines(TABLES / "publications.jsonl"),
                              read_lines(TABLES / "authored.jsonl"),
                              read_lines(TABLES / "implements.jsonl"), years)
    stars = {r["repo_id"]: r for r in read_json(STAGE03 / "star_history.json")}
    frame = build_rows(accepted, stars, science, args.observed_through)
    if frame.empty:
        raise ValueError("No fully observed next-year target intervals")
    frame.to_csv(OUT / "temporal_dataset.csv", index=False)
    metrics, predictions = evaluate(frame)
    metric_fields = ["test_year", "train_rows", "test_rows", "positives", "prevalence",
                     "model", "features", "average_precision", "roc_auc"]
    prediction_fields = ["repo_id", "year", "actual", "model", "features", "score"]
    metrics.reindex(columns=metric_fields).to_csv(OUT / "temporal_metrics.csv", index=False)
    predictions.reindex(columns=prediction_fields).to_csv(OUT / "temporal_predictions.csv", index=False)
    (OUT / "temporal_manifest.json").write_text(json.dumps({
        "observed_through": args.observed_through.isoformat(), "target": TARGET,
        "source_repositories": len(selected), "included_repositories": len(accepted),
        "rows": len(frame), "test_years": sorted(metrics.test_year.unique().tolist()) if not metrics.empty else [],
        "retrospective": True, "features": FEATURES,
    }, indent=2), encoding="utf-8")
    print(f"Temporal rows: {len(frame)}, evaluated comparisons: {len(metrics)}")


if __name__ == "__main__":
    main()
