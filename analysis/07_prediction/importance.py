"""Permutation, ablation and leak importance over the stage 07 prediction frames.

Permutation importance reshuffles held-out values and re-scores with a model fitted
on the training part only, so it measures how much a feature contributes to the
score on data the model never saw. It is not a causal claim: a drop shows the model
relies on the feature, not that the feature causes the label.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from research_experiments import GROUPS, MODELS, TOPIC_PROFILES, estimator
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import average_precision_score, mean_absolute_error, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE.parent / "08_competitor_benchmark"))
from config import TABLES, stage_data  # noqa: E402

OUT = stage_data("07_prediction")
CITATION_OUT = stage_data("08_competitor_benchmark")
SNAPSHOT_MODELS = ("logistic", "random_forest")
FORK_TARGETS = {"target_fork", "target_modified_fork", "target_derivative",
                "target_owner_commit", "target_any_signal"}
CITED_TARGETS = {"target_citation", "target_any_signal"}
PERMUTE_SEEDS = (42, 43)


def prepare(frame):
    """Text columns go into the estimator as strings, as in model_evaluation.prepare."""
    frame = frame.copy()
    if "title_text" in frame:
        frame["title_text"] = frame.title_text.fillna("").astype(str)
    return frame


def permuted(frame, columns, seed):
    """Shuffle the named columns across rows together, keeping their rows aligned."""
    order = np.random.default_rng(seed).permutation(len(frame))
    result = frame.copy()
    for column in columns:
        result[column] = frame[column].to_numpy()[order]
    return result


def temporal_folds(frame, target):
    """Expanding year windows, as in research_experiments.evaluate_experiments."""
    valid = frame[frame[target].notna()]
    for year in sorted(valid.year.unique()):
        train, test = valid[valid.year < year], valid[valid.year == year]
        if train[target].nunique() < 2 or test.empty:
            continue
        yield str(year), train, test


def snapshot_folds(frame, target):
    """Stratified folds, as in model_evaluation.evaluate."""
    valid = frame[frame[target].notna()].copy()
    minimum = int(valid[target].value_counts().min()) if len(valid) else 0
    if valid[target].nunique() < 2 or minimum < 2:
        return
    split = StratifiedKFold(n_splits=min(5, minimum), shuffle=True, random_state=42)
    for index, (tr, te) in enumerate(split.split(valid, valid[target])):
        yield str(index), valid.iloc[tr], valid.iloc[te]


def excluded_fields(target, temporal):
    """Mirror the target-based exclusions of model_evaluation.evaluate."""
    if temporal:
        return set()
    excluded = set()
    if target in FORK_TARGETS:
        excluded.add("forks")
    if target in CITED_TARGETS:
        excluded.add("citing_works")
    return excluded


def usable_fields(train, fields, excluded=()):
    """Keep fields present in the training part and carrying at least one value."""
    keep = [f for f in fields if f not in excluded and f in train and train[f].notna().any()]
    if "title_text" in keep and not train.title_text.str.contains(r"\w\w+", regex=True).any():
        keep.remove("title_text")
    return keep


def importance_items(frame, groups):
    """Single-field items, joint group items and the joint topic-profile bundle."""
    fields = [f for cols in groups.values() for f in cols if f in frame]
    items = [(field, [field], "feature") for field in fields]
    items += [(group, [f for f in cols if f in frame], "group")
              for group, cols in groups.items() if any(f in frame for f in cols)]
    bundle = [f for f in TOPIC_PROFILES if f in frame]
    if len(bundle) > 1:
        items.append(("TOPIC_PROFILES", bundle, "bundle"))
    return items


def permutation_importance(frame, groups, models=MODELS, folds=temporal_folds,
                           permute_seeds=PERMUTE_SEEDS, text_size=200, temporal=True):
    """Signed AP drop per item after permuting held-out values; one fit per fold."""
    frame = prepare(frame)
    items = importance_items(frame, groups)
    all_fields = [f for cols in groups.values() for f in cols]
    rows = []
    for target in (c for c in frame if c.startswith("target_")):
        excluded = excluded_fields(target, temporal)
        for fold, train, test in folds(frame, target):
            fields = usable_fields(train, all_fields, excluded)
            y = test[target].astype(int)
            if not fields or not y.sum():
                continue
            for model in models:
                fitted = estimator(model, fields, text_size=text_size).fit(
                    train[fields], train[target].astype(int))
                base_ap = average_precision_score(y, fitted.predict_proba(test[fields])[:, 1])
                for name, columns, kind in items:
                    columns = [c for c in columns if c in fields]
                    if not columns:
                        continue
                    for seed in permute_seeds:
                        ap = average_precision_score(
                            y, fitted.predict_proba(permuted(test, columns, seed)[fields])[:, 1])
                        rows.append({"target": target, "year": int(fold) if temporal else np.nan,
                                     "fold": fold, "model": model, "features": "ALL",
                                     "item": name, "item_type": kind, "columns": ",".join(columns),
                                     "permute_seed": seed, "base_ap": base_ap, "permuted_ap": ap,
                                     "ap_drop": base_ap - ap, "train_rows": len(train),
                                     "test_rows": len(test), "positives": int(y.sum()),
                                     "prevalence": y.mean()})
    return pd.DataFrame(rows)


def feature_set_evaluation(frame, field_sets, models=MODELS, folds=temporal_folds,
                           text_size=200, temporal=True):
    """AP and ROC AUC per named field set on identical folds, for ablation and leak checks."""
    frame = prepare(frame)
    rows = []
    for target in (c for c in frame if c.startswith("target_")):
        excluded = excluded_fields(target, temporal)
        for fold, train, test in folds(frame, target):
            y = test[target].astype(int)
            if not y.sum():
                continue
            for set_name, fields in field_sets.items():
                fields = usable_fields(train, fields, excluded)
                if not fields:
                    continue
                for model in models:
                    fitted = estimator(model, fields, text_size=text_size).fit(
                        train[fields], train[target].astype(int))
                    scores = fitted.predict_proba(test[fields])[:, 1]
                    rows.append({"target": target, "year": int(fold) if temporal else np.nan,
                                 "fold": fold, "model": model, "features": set_name,
                                 "columns": ",".join(fields),
                                 "average_precision": average_precision_score(y, scores),
                                 "roc_auc": roc_auc_score(y, scores) if y.nunique() == 2 else np.nan,
                                 "train_rows": len(train), "test_rows": len(test),
                                 "positives": int(y.sum()), "prevalence": y.mean()})
    return pd.DataFrame(rows)


def _citation_pipe(model):
    regressor = Ridge(alpha=1) if model == "ridge" else HistGradientBoostingRegressor(random_state=42)
    return make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True),
                         StandardScaler(), regressor)


def _citation_predict(pipe, cap, part, fields):
    """Bound extrapolation to the largest observed training count, as in citation_graph."""
    return np.expm1(np.clip(pipe.predict(part[fields]), 0, cap))


def citation_regression_importance(papers, temporal, links, permute_seeds=PERMUTE_SEEDS):
    """MAE and Spearman change per feature for the citation-count regression."""
    from citation_graph import BASE, GRAPH, attach

    joined = attach(papers, temporal, links)
    common = joined.dropna(subset=["graph_degree_mean", "next_year_citations"])
    fields = [*BASE, *GRAPH]
    rows = []
    for year in sorted(common.year.unique()):
        train, test = common[common.year < year], common[common.year == year]
        if len(train) < 5 or len(test) < 2:
            continue
        for model in ("ridge", "boosting"):
            pipe = _citation_pipe(model).fit(train[fields], np.log1p(train.next_year_citations))
            cap = np.log1p(train.next_year_citations.max())
            actual = test.next_year_citations.to_numpy()
            base_pred = _citation_predict(pipe, cap, test, fields)
            base_mae = mean_absolute_error(actual, base_pred)
            base_rho = (spearmanr(actual, base_pred).statistic
                        if np.unique(actual).size > 1 and np.unique(base_pred).size > 1 else np.nan)
            for item in [*fields, "GRAPH"]:
                columns = GRAPH if item == "GRAPH" else [item]
                for seed in permute_seeds:
                    pred = _citation_predict(pipe, cap, permuted(test, columns, seed), fields)
                    rho = (spearmanr(actual, pred).statistic
                           if np.unique(actual).size > 1 and np.unique(pred).size > 1 else np.nan)
                    rows.append({"year": year, "model": model, "item": item,
                                 "item_type": "group" if item == "GRAPH" else "feature",
                                 "permute_seed": seed, "base_mae": base_mae,
                                 "base_spearman": base_rho,
                                 "mae_change": mean_absolute_error(actual, pred) - base_mae,
                                 "spearman_change": (rho - base_rho) if pd.notna(rho) else np.nan,
                                 "train": len(train), "test": len(test)})
    return pd.DataFrame(rows)


def gnn_variant_metrics(frame, variants, seeds, epochs, root):
    """Train the listed GraphSAGE variants; contribution comes from retraining, never weights."""
    import torch
    from gnn_experiment import prepare_snapshots, run_target
    from matrix_sources import sources

    prepare_snapshots(sources(), sorted(frame.year.unique()), root)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    rows = []
    for variant in variants:
        for target in (c for c in frame if c.startswith("target_")):
            for seed in seeds:
                outputs, _ = run_target(frame, target, variant, seed, root, torch, device, epochs)
                rows.extend(outputs)
                print(f"{target} {variant} seed={seed}", flush=True)
    return pd.DataFrame(rows)


def main():
    temporal = prepare(pd.read_csv(OUT / "temporal_dataset.csv", dtype={"repo_id": str}))
    snapshot = prepare(pd.read_csv(OUT / "feature_matrix.csv", dtype={"repo_id": str}))
    from feature_matrix import GROUPS as SNAPSHOT_GROUPS

    permutation_importance(temporal, GROUPS).to_csv(
        OUT / "importance_permutation_temporal.csv", index=False)
    permutation_importance(snapshot, SNAPSHOT_GROUPS, models=SNAPSHOT_MODELS,
                           folds=snapshot_folds, temporal=False).to_csv(
        OUT / "importance_permutation_snapshot.csv", index=False)

    all_temporal = [f for cols in GROUPS.values() for f in cols]
    temporal_sets = {
        "ALL": all_temporal,
        # ALL_without_GH doubles as the GH ablation; forks_to_year is the only
        # fork-count feature in temporal mode.
        "ALL_without_GH": [f for k, c in GROUPS.items() if k != "GH" for f in c],
        "ALL_without_forks_to_year": [f for f in all_temporal if f != "forks_to_year"],
        **{f"without_{g}": [f for k, c in GROUPS.items() if k != g for f in c]
           for g in GROUPS if g != "GH"},
    }
    feature_set_evaluation(temporal, temporal_sets).to_csv(
        OUT / "importance_sets_temporal.csv", index=False)

    all_snapshot = [f for cols in SNAPSHOT_GROUPS.values() for f in cols]
    snapshot_sets = {
        "ALL": all_snapshot,
        "ALL_without_GitHub": [f for k, c in SNAPSHOT_GROUPS.items() if k != "github" for f in c],
        "ALL_without_forks": [f for f in all_snapshot if f != "forks"],
    }
    feature_set_evaluation(snapshot, snapshot_sets,
                           models=SNAPSHOT_MODELS, folds=snapshot_folds, temporal=False).to_csv(
        OUT / "importance_sets_snapshot.csv", index=False)

    citation_path = CITATION_OUT / "citation_dataset.csv"
    links_path = TABLES / "implements.jsonl"
    if citation_path.exists() and links_path.exists():
        papers = pd.read_csv(citation_path, dtype={"publication_id": str})
        with links_path.open(encoding="utf-8") as stream:
            links = pd.DataFrame([json.loads(line) for line in stream if line.strip()],
                                 columns=["publication_id", "repo_id"])
        citation_regression_importance(papers, temporal, links).to_csv(
            OUT / "importance_citation.csv", index=False)

    gnn_metrics_path = OUT / "gnn_metrics.csv"
    if gnn_metrics_path.exists():
        from gnn_experiment import SEEDS, VARIANTS
        existing = pd.read_csv(gnn_metrics_path, dtype={"repo_id": str})
        status = json.loads((OUT / "gnn_status.json").read_text(encoding="utf-8"))
        missing = [v for v in VARIANTS if v not in set(existing.features)]
        if missing:
            trained = gnn_variant_metrics(temporal, missing, tuple(status.get("seeds", SEEDS)),
                                          int(status.get("epochs", 10)),
                                          OUT / ".cache" / "gnn_snapshots")
            pd.concat([existing, trained], ignore_index=True).to_csv(
                OUT / "gnn_ablation.csv", index=False)


if __name__ == "__main__":
    main()
