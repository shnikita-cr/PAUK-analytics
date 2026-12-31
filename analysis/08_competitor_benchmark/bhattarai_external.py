"""Compare Bhattarai's repository features with historical coauthor features."""
import argparse
import json
import urllib.request
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

ROOT = Path(__file__).resolve().parents[2]
REVISION = "e2dc84d759751c7289e30db4f4c62d88859a6631"
GH = ["stars", "subscribers", "forks", "OpenIssues"]
GRAPH = ["degree_mean", "degree_max", "prior_papers_mean"]


def download(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    url = ("https://raw.githubusercontent.com/x-labs-xyz/jcdl-open-source-science/"
           f"{REVISION}/Analysis/detailed_commits_all.csv")
    if not path.exists():
        temporary = path.with_suffix(".tmp")
        urllib.request.urlretrieve(url, temporary)
        temporary.replace(path)


def names(value):
    return {name.strip().casefold() for name in str(value).split("/") if name.strip() and name != "nan"}


def build(path):
    data = pd.read_csv(path).drop_duplicates("key")
    data = data[data.year.between(2015, 2019)].copy()
    data["team"] = data.authors.map(names)
    edges, papers, rows = defaultdict(set), defaultdict(int), []
    for _year, group in data.groupby("year", sort=True):
        for _, row in group.iterrows():
            team = row.team
            degrees = [len(edges[a]) for a in team]
            counts = [papers[a] for a in team]
            rows.append({**row.to_dict(), "degree_mean": np.mean(degrees) if degrees else 0,
                         "degree_max": max(degrees, default=0),
                         "prior_papers_mean": np.mean(counts) if counts else 0})
        # Update after the entire year to prevent same-year author graph leakage.
        for team in group.team:
            for author in team:
                edges[author].update(team - {author})
                papers[author] += 1
    frame = pd.DataFrame(rows)
    frame["target"] = frame.groupby("year").citations.transform(lambda s: s > s.quantile(.9)).astype(int)
    frame = frame[frame.detailed_stars_day.notna() & frame.detailed_stars_day.ne("[]")].copy()
    frame[GH] = frame[GH].fillna(0)
    return frame.drop(columns=["team"])


def evaluate(frame):
    rows = []
    for year, group in frame.groupby("year"):
        y = group.target.reset_index(drop=True)
        group = group.reset_index(drop=True)
        splits = min(10, int(y.value_counts().min())) if y.nunique() == 2 else 0
        if splits < 2:
            continue
        folds = list(StratifiedKFold(splits, shuffle=True, random_state=42).split(group, y))
        for model in ("logistic", "random_forest"):
            for name, fields in (("GH", GH), ("G", GRAPH), ("GH+G", GH + GRAPH)):
                for fold, (train, test) in enumerate(folds):
                    estimator = (make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000))
                                 if model == "logistic" else RandomForestClassifier(
                                     n_estimators=200, random_state=42, n_jobs=1))
                    estimator.fit(group.iloc[train][fields], y.iloc[train])
                    score = estimator.predict_proba(group.iloc[test][fields])[:, 1]
                    rows.append({"year": year, "fold": fold, "model": model, "features": name,
                                 "train": len(train), "test": len(test), "positives": int(y.iloc[test].sum()),
                                 "average_precision": average_precision_score(y.iloc[test], score),
                                 "roc_auc": roc_auc_score(y.iloc[test], score)})
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=ROOT / "data/source/bhattarai/detailed_commits_all.csv")
    parser.add_argument("--output", type=Path, default=ROOT / "data/08_competitor_benchmark")
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    if args.download:
        download(args.data)
    frame = build(args.data)
    args.output.mkdir(parents=True, exist_ok=True)
    evaluate(frame).to_csv(args.output / "bhattarai_external_metrics.csv", index=False)
    (args.output / "bhattarai_external_manifest.json").write_text(json.dumps({
        "source": "x-labs-xyz/jcdl-open-source-science", "revision": REVISION,
        "rows": len(frame), "target": "citations above yearly 90th percentile before star-history filter",
        "graph": "prior-year coauthors matched by name within external corpus",
        "validation": "within-year stratified folds; retrospective citation and GitHub snapshots"
    }, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
