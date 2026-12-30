"""Evaluate a calendar-year citation task inspired by GitScholar."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "07_prediction"))
from matrix_sources import STAGE, read_json, sources  # noqa: E402

sys.path.insert(0, str(ROOT / "common"))
from config import stage_data  # noqa: E402

INPUT = stage_data("07_prediction")
OUT = stage_data("08_competitor_benchmark")
SETS = {"Citation": ["prior_citations", "paper_age"],
        "Citation+Author": ["prior_citations", "paper_age", "author_papers"],
        "Citation+GH": ["prior_citations", "paper_age", "gh_stars", "gh_forks", "gh_commits"],
        "Citation+GH+Author": ["prior_citations", "paper_age", "author_papers",
                              "gh_stars", "gh_forks", "gh_commits"]}


def dataset(data, temporal, coverage):
    """Use citations in the next calendar year, with a complete observation window."""
    citations = defaultdict(dict)
    for row in data["citations"]:
        if row.get("year"):
            citations[row["source"]][row["citing_id"]] = int(row["year"])
    authors, repos, author_years = defaultdict(set), defaultdict(set), defaultdict(list)
    papers = {p["id"]: p for p in data["publications"] if p.get("year")}
    for row in data["authored"]:
        authors[row["publication_id"]].add(row["person_id"])
    for pid, paper in papers.items():
        for author in authors[pid]:
            author_years[author].append(int(paper["year"]))
    for row in data["implements"]:
        repos[row["publication_id"]].add(row["repo_id"])
    covered = {r["source"]: r["captured_at"][:10] for r in coverage if r.get("dated_complete")}
    rows = []
    for pid, paper in papers.items():
        year = int(paper["year"])
        if covered.get(pid, "") < f"{year + 1}-12-31":
            continue
        gh = temporal[temporal.year.eq(year) & temporal.repo_id.isin(repos[pid])]
        row = {"publication_id": pid, "year": year, "paper_age": 0,
               "prior_citations": sum(y <= year for y in citations[pid].values()),
               "next_year_citations": sum(y == year + 1 for y in citations[pid].values()),
               "author_papers": np.mean([sum(y < year for y in author_years[a]) for a in authors[pid]])
                                if authors[pid] else None}
        for field, name in (("stars_to_year", "gh_stars"), ("forks_to_year", "gh_forks"),
                            ("commits_to_year", "gh_commits")):
            row[name] = gh[field].sum() if len(gh) and gh[field].notna().all() else None
        rows.append(row)
    return pd.DataFrame(rows)


def evaluate(frame):
    results = []
    for year in sorted(frame.year.unique()):
        train, test = frame[frame.year < year], frame[frame.year == year]
        if len(train) < 2 or len(test) < 2:
            continue
        for name, fields in SETS.items():
            for model, reg in (("ridge", Ridge(alpha=1)),
                               ("boosting", HistGradientBoostingRegressor(random_state=42))):
                pipe = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                     StandardScaler(), reg)
                pipe.fit(train[fields], np.log1p(train.next_year_citations))
                pred = np.maximum(0, np.expm1(pipe.predict(test[fields])))
                actual = test.next_year_citations.to_numpy()
                rho = spearmanr(actual, pred).statistic if np.unique(actual).size > 1 and np.unique(pred).size > 1 else np.nan
                row = {"year": year, "features": name, "model": model, "train": len(train), "test": len(test),
                       "mae": mean_absolute_error(actual, pred), "spearman": rho}
                for k in (10, 20, 50):
                    if len(test) >= k:
                        ordered = np.sort(actual)[::-1]
                        tied = k < len(actual) and ordered[k - 1] == ordered[k]
                        row[f"truth_boundary_tie_at_{k}"] = bool(tied)
                        if not tied:
                            predicted = set(np.argsort(-pred, kind="stable")[:k])
                            truth = set(np.argsort(-actual, kind="stable")[:k])
                            row[f"top_overlap_at_{k}"] = len(predicted & truth) / k
                results.append(row)
    return pd.DataFrame(results)


def main():
    coverage_path = STAGE / "citation_coverage.json"
    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "citation_benchmark.csv"
    if not coverage_path.exists():
        output.unlink(missing_ok=True)
        (OUT / "citation_status.json").write_text(json.dumps({"status": "missing_coverage"}))
        return
    frame = dataset(sources(), pd.read_csv(INPUT / "temporal_dataset.csv", dtype={"repo_id": str}), read_json(coverage_path))
    if frame.empty:
        output.unlink(missing_ok=True)
        status = "no_complete_windows"
    else:
        frame.to_csv(OUT / "citation_dataset.csv", index=False)
        evaluate(frame).to_csv(output, index=False)
        status = "complete"
    (OUT / "citation_status.json").write_text(json.dumps({"status": status, "rows": len(frame)}, indent=2))


if __name__ == "__main__":
    main()
