"""Compare models on identical folds and feature groups."""
import re

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def feature_sets(groups):
    yield "all", [field for fields in groups.values() for field in fields]
    for group, fields in groups.items():
        yield f"only_{group}", fields
        yield f"without_{group}", [f for g, fs in groups.items() if g != group for f in fs]


def model(name, fields):
    numeric = [f for f in fields if f != "title_text"]
    transforms = []
    if numeric:
        transforms.append(("numeric", make_pipeline(SimpleImputer(strategy="median", add_indicator=True,
                                                                  keep_empty_features=True), StandardScaler()), numeric))
    if "title_text" in fields:
        transforms.append(("text", TfidfVectorizer(max_features=200, min_df=1), "title_text"))
    prep = ColumnTransformer(transforms, sparse_threshold=0)
    estimator = (LogisticRegression(max_iter=1000, class_weight="balanced") if name == "logistic" else
                 RandomForestClassifier(n_estimators=300, max_depth=5, min_samples_leaf=5,
                                        class_weight="balanced", random_state=42, n_jobs=1))
    return make_pipeline(prep, estimator)


def prepare(frame):
    frame = frame.copy()
    if "title_text" in frame:
        frame["title_text"] = frame.title_text.fillna("").astype(str)
    return frame


def evaluate(frame, groups, *, temporal):
    metrics, predictions, coverage = [], [], []
    targets = [c for c in frame if c.startswith("target_")]
    for target in targets:
        valid = frame[frame[target].notna()].copy()
        coverage.append({"target": target, "rows": len(frame), "known": len(valid),
                         "positive": int(valid[target].sum())})
        if valid[target].nunique() < 2:
            continue
        if temporal:
            folds = [(str(year), valid[valid.year < year], valid[valid.year == year])
                     for year in sorted(valid.year.unique())]
        else:
            minimum = int(valid[target].value_counts().min())
            if minimum < 2:
                continue
            split = StratifiedKFold(n_splits=min(5, minimum), shuffle=True, random_state=42)
            folds = [(str(i), valid.iloc[train], valid.iloc[test])
                     for i, (train, test) in enumerate(split.split(valid, valid[target]))]
        for fold, train, test in folds:
            if train[target].nunique() < 2 or test.empty:
                continue
            y = test[target].astype(int)
            baseline = {"constant_prevalence": np.repeat(train[target].mean(), len(test))}
            if temporal:
                for label, field in (("fork_popularity_rank", "forks_to_year"),
                                     ("prior_activity_rank", "commits_to_year")):
                    if field in test and test[field].notna().all():
                        baseline[label] = test[field].to_numpy()
            if not temporal:
                for label, field in (("fork_popularity_rank", "forks"),
                                     ("prior_activity_rank", "upstream_commits")):
                    if field == "forks" and target in {"target_fork", "target_modified_fork",
                            "target_derivative", "target_owner_commit", "target_any_signal"}:
                        continue
                    if field in test and test[field].notna().all():
                        baseline[label] = test[field].to_numpy()
            runs = [(name, "baseline", scores) for name, scores in baseline.items()]
            for group, fields in feature_sets(groups):
                excluded = set()
                if not temporal:
                    if target in {"target_fork", "target_modified_fork", "target_derivative",
                                  "target_owner_commit", "target_any_signal"}:
                        excluded.add("forks")
                    if target in {"target_citation", "target_any_signal"}:
                        excluded.add("citing_works")
                fields = [f for f in fields if f not in excluded and f in train and train[f].notna().any()]
                if not fields:
                    continue
                x_train, x_test = prepare(train[fields]), prepare(test[fields])
                if "title_text" in fields and not x_train.title_text.map(lambda text: bool(re.search(r"(?u)\b\w\w+\b", text))).any():
                    fields.remove("title_text")
                    x_train, x_test = x_train[fields], x_test[fields]
                if not fields:
                    continue
                for name in ("logistic", "random_forest"):
                    estimator = model(name, fields)
                    estimator.fit(x_train, train[target].astype(int))
                    runs.append((name, group, estimator.predict_proba(x_test)[:, 1]))
            for name, group, scores in runs:
                metrics.append({"target": target, "fold": fold, "model": name, "features": group,
                                "train_rows": len(train), "test_rows": len(test), "positives": int(y.sum()),
                                "average_precision": average_precision_score(y, scores) if y.sum() else None,
                                "roc_auc": roc_auc_score(y, scores) if y.nunique() == 2 else None})
                predictions.extend({"repo_id": rid, "target": target, "fold": fold, "model": name,
                                    "features": group, "actual": int(actual), "score": float(score)}
                                   for rid, actual, score in zip(test.repo_id, y, scores, strict=True))
    metric_columns = ["target", "fold", "model", "features", "train_rows", "test_rows",
                      "positives", "average_precision", "roc_auc"]
    prediction_columns = ["repo_id", "target", "fold", "model", "features", "actual", "score"]
    return (pd.DataFrame(metrics, columns=metric_columns),
            pd.DataFrame(predictions, columns=prediction_columns), pd.DataFrame(coverage))


def snapshot_main():
    from feature_matrix import GROUPS, OUT
    frame = pd.read_csv(OUT / "feature_matrix.csv", dtype={"repo_id": str})
    metrics, predictions, coverage = evaluate(frame, GROUPS, temporal=False)
    metrics.to_csv(OUT / "snapshot_metrics.csv", index=False)
    predictions.to_csv(OUT / "snapshot_predictions.csv", index=False)
    coverage.to_csv(OUT / "snapshot_coverage.csv", index=False)


if __name__ == "__main__":
    snapshot_main()
