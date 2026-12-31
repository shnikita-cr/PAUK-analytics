"""Add historical coauthor graph features to the GitScholar-inspired citation task."""
import json
import sys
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
sys.path.insert(0, str(ROOT / "common"))
from config import TABLES, stage_data  # noqa: E402

INPUT = stage_data("07_prediction") / "temporal_dataset.csv"
OUT = stage_data("08_competitor_benchmark")
GRAPH = ["graph_degree_mean", "graph_pagerank_mean", "graph_betweenness_mean",
         "graph_core_mean", "graph_clustering_mean", "team_density", "community_entropy"]
BASE = ["prior_citations", "author_papers", "gh_stars", "gh_forks", "gh_commits"]


def attach(papers, temporal, links):
    """Join only the publication's linked repositories at its publication year."""
    linked = links[["publication_id", "repo_id"]].drop_duplicates()
    annual = temporal[["repo_id", "year", *GRAPH]].copy()
    if annual.duplicated(["repo_id", "year"]).any():
        raise ValueError("Duplicate repository-year")
    joined = papers[["publication_id", "year"]].merge(linked, on="publication_id")
    joined = joined.merge(annual, on=["repo_id", "year"], how="left", validate="many_to_one")
    features = joined.groupby("publication_id")[GRAPH].mean()
    return papers.merge(features, on="publication_id", how="left", validate="one_to_one")


def evaluate(frame):
    """Use identical complete graph rows for the baseline and its extension."""
    common = frame.dropna(subset=["graph_degree_mean", "next_year_citations"])
    rows = []
    for year in sorted(common.year.unique()):
        train, test = common[common.year < year], common[common.year == year]
        if len(train) < 5 or len(test) < 2:
            continue
        for model in ("ridge", "boosting"):
            for name, fields in (("GitScholar-inspired", BASE), ("GitScholar-inspired+G", BASE + GRAPH)):
                reg = Ridge(alpha=1) if model == "ridge" else HistGradientBoostingRegressor(random_state=42)
                pipe = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                     StandardScaler(), reg)
                pipe.fit(train[fields], np.log1p(train.next_year_citations))
                # Bound extrapolation to the largest observed training count.
                log_pred = np.clip(pipe.predict(test[fields]), 0, np.log1p(train.next_year_citations.max()))
                pred = np.expm1(log_pred)
                actual = test.next_year_citations.to_numpy()
                rho = spearmanr(actual, pred).statistic if np.unique(actual).size > 1 and np.unique(pred).size > 1 else np.nan
                rows.append({"year": year, "model": model, "features": name, "train": len(train),
                             "test": len(test), "mae": mean_absolute_error(actual, pred), "spearman": rho})
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    output = OUT / "citation_graph_metrics.csv"
    output.unlink(missing_ok=True)
    papers_path = OUT / "citation_dataset.csv"
    links_path = TABLES / "implements.jsonl"
    if not papers_path.exists() or not INPUT.exists() or not links_path.exists():
        status = {"status": "missing_input"}
    else:
        papers = pd.read_csv(papers_path, dtype={"publication_id": str})
        annual = pd.read_csv(INPUT, dtype={"repo_id": str})
        with links_path.open(encoding="utf-8") as stream:
            links = pd.DataFrame([json.loads(line) for line in stream if line.strip()],
                                 columns=["publication_id", "repo_id"])
        joined = attach(papers, annual, links)
        result = evaluate(joined)
        result.to_csv(output, index=False)
        status = {"status": "complete" if len(result) else "insufficient_matched_years",
                  "papers": len(joined), "graph_covered": int(joined.graph_degree_mean.notna().sum())}
    (OUT / "citation_graph_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
