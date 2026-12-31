"""Compare feature families on common expanding windows."""
import json

import numpy as np
import pandas as pd
from historical_graph import AUTHOR_FIELDS, GRAPH_FIELDS
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, f1_score, precision_recall_curve, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

GROUPS = {
    "GH": ["age_years", "forks_to_year", "commits_to_year", "stars_to_year"],
    "G": GRAPH_FIELDS,
    "S": ["publication_count", "publication_year_span", "citations_to_year"],
    "A": AUTHOR_FIELDS,
    "T": ["title_words", "title_text"],
    "TOPIC": ["topic_profile", "topic_count", "topic_entropy", "topic_ai_share", "topic_coverage",
              "department_topic_profile", "department_topic_count", "department_topic_entropy",
              "author_topic_profile", "author_topic_count", "author_topic_entropy"],
}
SETS = ("GH", "G", "S", "A", "T", "TOPIC", "S+G", "G+A+S", "G+GH+A+S", "GH+G", "GH+S", "GH+S+G",
        "GH+S+TOPIC", "GH+S+TOPIC+G", "ALL", *(f"without_{g}" for g in GROUPS))
MODELS = ("logistic", "random_forest", "gradient_boosting")


TEXT_PARTS = {"TNUM": ["title_words"], "TFIDF": ["title_text"]}
TOPIC_PROFILES = ("topic_profile", "department_topic_profile", "author_topic_profile")


def fields_for(name):
    groups = ([g for g in GROUPS if g != "CODE"] if name == "ALL" else
              [g for g in GROUPS if g != name.removeprefix("without_")] if name.startswith("without_")
              else name.split("+"))
    return [field for group in groups for field in (GROUPS | TEXT_PARTS)[group]]


def topic_dicts(values):
    return [json.loads(value) if isinstance(value, str) and value else {} for value in values]


def estimator(name, fields, *, text_size=200, logistic_c=1, text_weight=1):
    numeric = [f for f in fields if f not in ("title_text", *TOPIC_PROFILES)]
    transforms = []
    if numeric:
        transforms.append(("numeric", make_pipeline(
            SimpleImputer(strategy="median", add_indicator=True, keep_empty_features=True),
            StandardScaler()), numeric))
    if "title_text" in fields:
        transforms.append(("text", TfidfVectorizer(max_features=text_size), "title_text"))
    for field in TOPIC_PROFILES:
        if field in fields:
            transforms.append((field, make_pipeline(
                FunctionTransformer(topic_dicts, validate=False), DictVectorizer(sparse=False)), field))
    prep = ColumnTransformer(transforms, sparse_threshold=0,
                             transformer_weights={"text": text_weight} if "title_text" in fields else None)
    if name == "logistic":
        classifier = LogisticRegression(max_iter=1000, class_weight="balanced", alpha=1 / logistic_c)
    elif name == "random_forest":
        classifier = RandomForestClassifier(n_estimators=300, max_depth=5, min_samples_leaf=5,
                                            class_weight="balanced", random_state=42, n_jobs=1)
    elif name == "gradient_boosting":
        classifier = HistGradientBoostingClassifier(max_iter=150, max_leaf_nodes=15,
                                                    l2_regularization=1, random_state=42)
    else:
        raise ValueError(name)
    return make_pipeline(prep, classifier)


def threshold(y, scores):
    precision, recall, cutoffs = precision_recall_curve(y, scores)
    if not len(cutoffs):
        return .5
    f = 2 * precision[:-1] * recall[:-1] / np.maximum(precision[:-1] + recall[:-1], 1e-12)
    return float(cutoffs[int(np.argmax(f))])


def scores_for(y, scores, cutoff):
    scores = np.asarray(scores)
    result = {"average_precision": average_precision_score(y, scores) if y.sum() else np.nan,
              "roc_auc": roc_auc_score(y, scores) if y.nunique() == 2 else np.nan,
              "f1": f1_score(y, scores >= cutoff, zero_division=0), "threshold": cutoff}
    order = np.argsort(-np.asarray(scores), kind="stable")
    for k in (10, 20, 50):
        if len(y) >= k:
            hits = np.asarray(y)[order[:k]].sum()
            result[f"precision_at_{k}"] = hits / k
            result[f"recall_at_{k}"] = hits / y.sum() if y.sum() else np.nan
    return result


def evaluate_experiments(frame, *, models=MODELS, sets=SETS, text_size=200, logistic_c=1, text_weight=1):
    """Reserve the latest training year for threshold selection, then refit."""
    frame = frame.sort_values(["year", "repo_id"]).copy()
    frame["title_text"] = frame.title_text.fillna("").astype(str)
    metrics, predictions, coverage = [], [], []
    for target in (c for c in frame if c.startswith("target_")):
        valid = frame[frame[target].notna()]
        coverage.append({"target": target, "rows": len(frame), "known": len(valid),
                         "positive": int(valid[target].sum())})
        for year in sorted(valid.year.unique()):
            train, test = valid[valid.year < year], valid[valid.year == year]
            if train[target].nunique() < 2 or test.empty:
                continue
            last = train.year.max()
            inner, validation = train[train.year < last], train[train.year == last]
            y = test[target].astype(int)
            runs = [("constant_prevalence", "baseline", np.repeat(train[target].mean(), len(test)), .5, "fixed")]
            for label, field in (("fork_popularity_rank", "forks_to_year"),
                                 ("prior_activity_rank", "commits_to_year")):
                if field in test and test[field].notna().all():
                    runs.append((label, "baseline", test[field].to_numpy(), .5, "fixed"))
            for name in sets:
                fields = [f for f in fields_for(name) if f in train and train[f].notna().any()]
                if "title_text" in fields and not train.title_text.str.contains(r"\w\w+", regex=True).any():
                    fields.remove("title_text")
                if not fields:
                    continue
                for model_name in models:
                    cutoff, cutoff_source = .5, "fixed"
                    if inner[target].nunique() == 2 and validation[target].nunique() == 2:
                        inner_fields = [f for f in fields if inner[f].notna().any()]
                        if "title_text" in inner_fields and not inner.title_text.str.contains(r"\w\w+", regex=True).any():
                            inner_fields.remove("title_text")
                        if inner_fields:
                            fitted = estimator(model_name, inner_fields, text_size=text_size, logistic_c=logistic_c, text_weight=text_weight).fit(inner[inner_fields], inner[target].astype(int))
                            cutoff_source = "validation"
                            cutoff = threshold(validation[target].astype(int),
                                               fitted.predict_proba(validation[inner_fields])[:, 1])
                    fitted = estimator(model_name, fields, text_size=text_size, logistic_c=logistic_c, text_weight=text_weight).fit(train[fields], train[target].astype(int))
                    runs.append((model_name, name, fitted.predict_proba(test[fields])[:, 1], cutoff, cutoff_source))
            for model_name, name, scores, cutoff, cutoff_source in runs:
                metrics.append({"target": target, "fold": str(year), "model": model_name, "features": name,
                                "train_rows": len(train), "test_rows": len(test), "positives": int(y.sum()),
                                "prevalence": y.mean(), "threshold_source": cutoff_source, **scores_for(y, scores, cutoff)})
                predictions.extend({"repo_id": rid, "target": target, "fold": str(year), "model": model_name,
                                    "features": name, "actual": int(actual), "score": float(score)}
                                   for rid, actual, score in zip(test.repo_id, y, scores, strict=True))
    return pd.DataFrame(metrics), pd.DataFrame(predictions), pd.DataFrame(coverage)
