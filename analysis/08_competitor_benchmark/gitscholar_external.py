"""Evaluate graph extensions on the external GitScholar paper citation dataset."""
import argparse
import json
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
REVISION = "42c03f9f8b0e9a1da207a0d703f966bface9def8"
FILES = ("features_arxiv", "edges_author_arxiv", "edges_citation_arxiv",
         "edges_repo_arxiv", "events_stars", "events_forks")
BASE = ["prior_citations", "n_authors", "stars", "forks"]
GRAPH = ["degree_mean", "degree_max", "strength_mean", "strength_max"]


def download(directory):
    directory.mkdir(parents=True, exist_ok=True)
    root = f"https://huggingface.co/datasets/huawei-csl/GitScholar/resolve/{REVISION}"
    for name in FILES:
        path = directory / f"{name}.parquet"
        if not path.exists():
            temporary = path.with_suffix(".tmp")
            urllib.request.urlretrieve(f"{root}/{path.name}", temporary)
            temporary.replace(path)


def historical_graph(authors, year, selected):
    """Coauthor degree and weighted strength before the paper's publication year."""
    prior = authors[authors.year < year][["corpusid", "author"]].drop_duplicates()
    selected = pd.Index(selected).unique()
    if prior.empty or selected.empty:
        return pd.DataFrame({"author": selected, "degree": 0., "strength": 0.})
    row, paper_ids = pd.factorize(prior.corpusid)
    col, author_ids = pd.factorize(prior.author)
    incidence = sparse.csr_matrix((np.ones(len(row), dtype=np.float32), (row, col)),
                                  shape=(len(paper_ids), len(author_ids)))
    positions = author_ids.get_indexer(selected)
    valid = positions >= 0
    # Restrict the product to authors needed for this year's evaluation.
    adj = incidence[:, positions[valid]].T @ incidence
    diagonal = np.asarray(adj[np.arange(valid.sum()), positions[valid]]).ravel()
    adj = adj - sparse.csr_matrix((diagonal, (np.arange(valid.sum()), positions[valid])), shape=adj.shape)
    adj = adj.tocsr()
    adj.eliminate_zeros()
    result = pd.DataFrame({"author": selected, "degree": 0., "strength": 0.})
    result.loc[valid, "degree"] = np.diff(adj.indptr)
    result.loc[valid, "strength"] = np.asarray(adj.sum(axis=1)).ravel()
    return result


def build(directory, observed_through, start=2018):
    read = lambda name: pd.read_parquet(directory / f"{name}.parquet")  # noqa: E731
    papers = read("features_arxiv").drop_duplicates("corpusid")
    papers["year"] = pd.to_datetime(papers.date).dt.year
    authors = read("edges_author_arxiv").drop_duplicates(["corpusid", "author"])
    authors = authors.merge(papers[["corpusid", "year"]], on="corpusid", how="inner", validate="many_to_one")
    citations = read("edges_citation_arxiv")
    citations["year"] = pd.to_datetime(citations.date).dt.year
    citations = citations.drop_duplicates(["citing", "cited"])
    links = read("edges_repo_arxiv")
    # Links may come from later crawls. This defines a retrospective cohort.
    links = links[links.added.eq(True)][["repo_id", "arxiv_id"]].drop_duplicates()
    cohort = papers.merge(links, left_on="id", right_on="arxiv_id", how="inner")
    cohort = cohort[(cohort.year >= start) &
                    (pd.to_datetime(cohort.year.astype(str) + "-12-31") + pd.DateOffset(years=1)
                     <= pd.Timestamp(observed_through))]
    rows = []
    events = {}
    for name in ("stars", "forks"):
        event = read("events_" + name)
        event["year"] = pd.to_datetime(event.date).dt.year
        events[name] = event.groupby(["repo_id", "year"])["count"].sum().reset_index()
    for year, part in cohort.groupby("year", sort=True):
        paper_ids = part.corpusid.unique()
        past = citations[citations.year <= year].groupby("cited").size()
        future = citations[citations.year == year + 1].groupby("cited").size()
        linked = part[["corpusid", "repo_id"]].drop_duplicates()
        for name, event in events.items():
            counts = event[event.year <= year].groupby("repo_id")["count"].sum()
            linked[name] = linked.repo_id.map(counts).fillna(0)
        activity = linked.groupby("corpusid")[["stars", "forks"]].sum()
        team = authors[authors.corpusid.isin(paper_ids)][["corpusid", "author"]]
        graph = historical_graph(authors, year, team.author)
        team = team.merge(graph, on="author", validate="many_to_one")
        agg = team.groupby("corpusid").agg(degree_mean=("degree", "mean"), degree_max=("degree", "max"),
                                          strength_mean=("strength", "mean"), strength_max=("strength", "max"))
        result = part.drop_duplicates("corpusid")[["corpusid", "year", "n_authors"]].set_index("corpusid")
        result["prior_citations"] = result.index.map(past).fillna(0)
        result["next_year_citations"] = result.index.map(future).fillna(0)
        result = result.join(activity).join(agg).reset_index()
        rows.append(result)
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def evaluate(frame):
    rows = []
    for year in sorted(frame.year.unique()):
        train, test = frame[frame.year < year], frame[frame.year == year]
        if len(train) < 100 or len(test) < 20:
            continue
        for model in ("ridge", "boosting"):
            for name, fields in (("baseline", BASE), ("baseline+G", BASE + GRAPH)):
                reg = Ridge(alpha=1) if model == "ridge" else HistGradientBoostingRegressor(random_state=42)
                pipe = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                                     StandardScaler(), reg)
                pipe.fit(train[fields], np.log1p(train.next_year_citations))
                pred = np.expm1(np.clip(pipe.predict(test[fields]), 0, np.log1p(train.next_year_citations.max())))
                actual = test.next_year_citations.to_numpy()
                rho = spearmanr(actual, pred).statistic if np.unique(actual).size > 1 and np.unique(pred).size > 1 else np.nan
                rows.append({"year": year, "model": model, "features": name, "train": len(train),
                             "test": len(test), "mae": mean_absolute_error(actual, pred), "spearman": rho})
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=ROOT / "data/source/gitscholar")
    parser.add_argument("--output", type=Path, default=ROOT / "data/08_competitor_benchmark")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--observed-through", required=True)
    args = parser.parse_args()
    if args.download:
        download(args.data)
    frame = build(args.data, args.observed_through)
    if frame.empty:
        raise ValueError("No papers with complete requested calendar windows")
    args.output.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(args.output / "gitscholar_external_dataset.parquet", index=False)
    evaluate(frame).to_csv(args.output / "gitscholar_external_metrics.csv", index=False)
    (args.output / "gitscholar_external_manifest.json").write_text(json.dumps({
        "dataset": "huawei-csl/GitScholar", "revision": REVISION,
        "observed_through": args.observed_through, "rows": len(frame),
        "cohort": "retrospectively linked papers", "target": "next calendar year citations",
        "graph": "prior-year coauthor degree and strength", "files": FILES}, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
