"""Matched model comparisons in percent and percentage points."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from figure_export import show_figures
from figure_style import BLUE, INK, apply_style

SECOND = "#777D85"
TARGETS = {
    "target_fork": "Fork",
    "target_modified_fork": "Modified fork",
    "target_modified_fork_first_commit_proxy": "Modified fork, first commit proxy",
    "target_owner_commit": "Owner commit",
    "target_mention": "Mention",
    "target_citation": "Citation",
    "target_derivative": "Derivative",
    "target_derivative_first_commit_proxy": "Derivative, first commit proxy",
    "target_any_signal": "Any signal",
}
MODELS = {"logistic": "Logistic regression", "random_forest": "Random forest",
          "gradient_boosting": "Gradient boosting"}
SETS = ("GH", "G", "S", "A", "T", "TOPIC", "GH+S", "GH+S+G",
        "GH+S+TOPIC", "GH+S+TOPIC+G", "ALL")


def feature_label(value):
    return {"without_G": "ALL minus G", "without_GH": "ALL minus GH"}.get(value, value)


def target_label(value):
    return TARGETS.get(value, str(value).removeprefix("target_").replace("_", " ").capitalize())


def model_label(value):
    return MODELS.get(value, str(value).replace("_", " ").capitalize())


def read_table(path):
    if not path.is_file() or not path.stat().st_size:
        return pd.DataFrame()
    try:
        return pd.read_csv(path, dtype={"repo_id": str, "fold": str})
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def paired_scores(frame, left="ALL", right="without_G", metric="average_precision"):
    """Match folds before computing differences. Missing folds never become zeros."""
    keys = ["target", "model", "fold"]
    if frame.empty or not set([*keys, "features", metric]).issubset(frame):
        return pd.DataFrame()
    cols = [*keys, metric]
    a = frame.loc[frame.features.eq(left), cols]
    b = frame.loc[frame.features.eq(right), cols]
    result = a.merge(b, on=keys, suffixes=("_left", "_right"), validate="one_to_one")
    result["delta"] = 100 * (result[f"{metric}_left"] - result[f"{metric}_right"])
    return result.dropna(subset=["delta"])


def finish(fig):
    show_figures()
    plt.close(fig)


def absolute(frame, target, features=SETS):
    """Mean AP over available folds, with one panel per model."""
    if frame.empty:
        return
    part = frame[frame.target.eq(target) & frame.features.isin(features)]
    if part.empty:
        return
    models = sorted(part.model.unique())
    fig, axes = plt.subplots(1, len(models), figsize=(5 * len(models), 5.6), squeeze=False,
                             sharex=True, sharey=True, layout="constrained")
    for ax, model in zip(axes[0], models, strict=True):
        means = part[part.model.eq(model)].groupby("features").average_precision.mean().reindex(features).dropna()
        positions = [features.index(f) for f in means.index]
        bars = ax.barh(positions, 100 * means.values, color=BLUE)
        ax.bar_label(bars, fmt="%.1f", padding=3, fontsize=8)
        ax.set_yticks(range(len(features)), [feature_label(f) for f in features])
        ax.set(title=model_label(model), xlabel="Mean AP, %", xlim=(0, 112))
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.grid(axis="y", visible=False)
    axes[0, 0].invert_yaxis()
    fig.suptitle(f"Mean AP by feature set: {target_label(target)}")
    finish(fig)


def time_series(frame, target, features=("ALL", "without_G", "without_GH")):
    if frame.empty:
        return
    part = frame[frame.target.eq(target) & frame.features.isin(features)].copy()
    if part.empty:
        return
    part["year"] = pd.to_numeric(part.fold, errors="coerce")
    part = part.dropna(subset=["year", "average_precision"])
    if part.empty:
        return
    models = sorted(part.model.unique())
    fig, axes = plt.subplots(len(models), 1, figsize=(10, 2.7 * len(models) + .8),
                             sharex=True, sharey=True, squeeze=False, layout="constrained")
    for ax, model in zip(axes[:, 0], models, strict=True):
        lines = part[part.model.eq(model)]
        for i, (name, group) in enumerate(lines.groupby("features", sort=True)):
            group = group.sort_values("year")
            color = (BLUE, SECOND, INK)[i % 3]
            ax.plot(group.year, 100 * group.average_precision, marker="o", markersize=3, color=color)
            last = group.iloc[-1]
            ax.annotate(feature_label(name), (last.year, 100 * last.average_precision), xytext=(5, (i - 1) * 10),
                        textcoords="offset points", va="center", fontsize=9, color=color,
                        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1})
        ax.set(title=model_label(model), ylabel="AP, %", ylim=(0, 105))
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.margins(x=.12)
    axes[-1, 0].set_xlabel("Test year")
    fig.suptitle(f"AP by year: {target_label(target)}")
    finish(fig)


def heatmap(frame, target, features=SETS):
    if frame.empty:
        return
    part = frame[frame.target.eq(target) & frame.features.isin(features)]
    if part.empty:
        return
    grid = part.pivot_table(index="model", columns="features", values="average_precision", aggfunc="mean")
    grid = grid.reindex(columns=[f for f in features if f in grid.columns])
    fig, ax = plt.subplots(figsize=(max(6, .85 * len(grid.columns) + 2), 3.5), layout="constrained")
    image = ax.imshow(100 * grid.to_numpy(), vmin=0, vmax=100, cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(grid.columns)), grid.columns, rotation=40, ha="right")
    ax.set_yticks(range(len(grid)), [model_label(m) for m in grid.index])
    ax.grid(False)
    for (row, col), value in np.ndenumerate(grid.to_numpy()):
        if np.isfinite(value):
            ax.text(col, row, f"{100 * value:.1f}", ha="center", va="center",
                    color="white" if value > .58 else INK, fontsize=9)
    fig.colorbar(image, ax=ax, label="Mean AP, %", shrink=.8)
    ax.set_title(f"Mean AP by model and feature set: {target_label(target)}")
    finish(fig)


def spread(frame, target, features=("ALL", "without_G", "without_GH")):
    """Boxplots summarize fold variation, not confidence intervals."""
    if frame.empty:
        return
    part = frame[frame.target.eq(target) & frame.features.isin(features)].dropna(subset=["average_precision"])
    if part.empty:
        return
    models = sorted(part.model.unique())
    fig, axes = plt.subplots(1, len(models), figsize=(4 * len(models), 4.2), sharey=True,
                             squeeze=False, layout="constrained")
    for ax, model in zip(axes[0], models, strict=True):
        group = part[part.model.eq(model)]
        names = [f for f in features if group.features.eq(f).any()]
        boxes = ax.boxplot([100 * group.loc[group.features.eq(f), "average_precision"].to_numpy()
                            for f in names], tick_labels=[feature_label(f) for f in names], patch_artist=True)
        for box in boxes["boxes"]:
            box.set(facecolor="#D8DCE0", edgecolor=SECOND)
        ax.set(title=model_label(model), ylabel="AP, %", ylim=(0, 105))
        ax.tick_params(axis="x", rotation=30)
    fig.suptitle(f"AP distribution across folds: {target_label(target)}")
    finish(fig)


def differences(frame, target):
    if frame.empty:
        return
    groups = [("without_G", "G"), ("without_GH", "GH")]
    parts = []
    for right, name in groups:
        part = paired_scores(frame[frame.target.eq(target)], right=right)
        if not part.empty:
            parts.append(part.assign(group=name))
    if not parts:
        return
    fig, axes = plt.subplots(1, len(parts), figsize=(5.5 * len(parts), 3.8),
                             squeeze=False, sharex=True, layout="constrained")
    for ax, part in zip(axes[0], parts, strict=True):
        means = part.groupby("model").delta.mean().sort_index()
        bars = ax.barh([model_label(m) for m in means.index], means.values, color=BLUE)
        ax.bar_label(bars, fmt="%+.1f", padding=4)
        ax.axvline(0, color=INK, linewidth=.8)
        ax.margins(x=.3)
        ax.set(title=f"ALL minus ALL without {part.group.iloc[0]}", xlabel="Mean paired AP difference, pp")
        ax.grid(axis="y", visible=False)
    fig.suptitle(f"Feature contribution: {target_label(target)}")
    finish(fig)


def report(frame, temporal=False):
    apply_style()
    required = {"target", "model", "features", "fold", "average_precision"}
    if frame.empty or not required.issubset(frame):
        print("No model metrics available.")
        return
    for target in sorted(frame.target.dropna().unique()):
        absolute(frame, target)
        heatmap(frame, target)
        spread(frame, target)
        differences(frame, target)
        secondary_metrics(frame, target)
        if temporal:
            time_series(frame, target)


def gnn_comparison(tabular, gnn, target):
    """Compare each GraphSAGE seed with the corresponding tabular feature set."""
    if tabular.empty or gnn.empty:
        return
    matching = {"GNN-G": "G", "GNN-G+A+S": "G+A+S", "GNN-G+GH+A+S": "G+GH+A+S"}
    rows = []
    for variant, features in matching.items():
        graph = gnn[gnn.target.eq(target) & gnn.features.eq(variant)]
        base = tabular[tabular.target.eq(target) & tabular.features.eq(features)]
        for model, group in base.groupby("model"):
            joined = graph.merge(group[["fold", "average_precision"]], on="fold", suffixes=("_gnn", "_tab"))
            if joined.empty:
                continue
            rows.append((f"{variant}: {model_label(model)}", joined.average_precision_gnn.mean(),
                         joined.average_precision_tab.mean()))
    if not rows:
        return
    fig, ax = plt.subplots(figsize=(9, max(3, .55 * len(rows) + 1.5)), layout="constrained")
    for i, (_, graph, tabular_score) in enumerate(rows):
        ax.plot([100 * tabular_score, 100 * graph], [i, i], color="#D8DCE0", linewidth=2)
        ax.scatter(100 * tabular_score, i, color=SECOND, marker="s", zorder=3)
        ax.scatter(100 * graph, i, color=BLUE, zorder=3)
    ax.set_yticks(range(len(rows)), [r[0] for r in rows])
    ax.invert_yaxis()
    ax.set(title=f"GraphSAGE and tabular AP: {target_label(target)}", xlabel="Mean AP, %", xlim=(0, 100))
    ax.grid(axis="x")
    ax.grid(axis="y", visible=False)
    fig.text(.98, .01, "Square: tabular  |  Circle: GraphSAGE", ha="right", fontsize=9)
    finish(fig)


def coverage_plot(frame):
    if frame.empty or not {"target", "known", "positive", "rows"}.issubset(frame):
        return
    frame = frame[frame.rows > 0].sort_values("known")
    if frame.empty:
        return
    fig, axes = plt.subplots(1, 2, figsize=(10, max(3, .43 * len(frame) + 1.5)),
                             sharey=True, layout="constrained")
    labels = [target_label(t) for t in frame.target]
    for ax, values, caption in [(axes[0], 100 * frame.known / frame.rows, "Known labels, % of rows"),
                                 (axes[1], 100 * frame.positive / frame.known.replace(0, np.nan),
                                  "Positive labels, % of known")]:
        bars = ax.barh(labels, values, color=BLUE)
        ax.bar_label(bars, fmt="%.1f", padding=3, fontsize=8)
        ax.set(xlabel=caption, xlim=(0, 112))
    axes[0].invert_yaxis()
    fig.suptitle("Target coverage")
    finish(fig)


def text_sensitivity(frame):
    required = {"target", "features", "model", "max_features", "C", "text_weight", "average_precision"}
    if frame.empty or not required.issubset(frame):
        return
    part = frame[frame.features.isin(["GH+S+TOPIC+TFIDF", "GH+S+TOPIC+T"])]
    for target, group in part.groupby("target"):
        group = group[group.text_weight.eq(1)]
        if group.empty:
            continue
        for features, rows in group.groupby("features"):
            grid = rows.pivot_table(index="C", columns="max_features", values="average_precision", aggfunc="mean")
            fig, ax = plt.subplots(figsize=(6, 3.8), layout="constrained")
            image = ax.imshow(100 * grid, vmin=0, vmax=100, cmap="Blues", aspect="auto")
            ax.set_xticks(range(len(grid.columns)), grid.columns)
            ax.set_yticks(range(len(grid.index)), grid.index)
            ax.grid(False)
            for (i, j), value in np.ndenumerate(grid.to_numpy()):
                if np.isfinite(value):
                    ax.text(j, i, f"{100 * value:.1f}", ha="center", va="center",
                            color="white" if value > .58 else INK)
            ax.set(xlabel="Maximum vocabulary size", ylabel="Logistic C",
                   title=f"Text sensitivity: {target_label(target)}")
            fig.colorbar(image, ax=ax, label="Mean AP, %")
            fig.text(.02, .01, "TF-IDF and title length" if features.endswith("+T") else "TF-IDF", fontsize=9)
            finish(fig)


def baseline_comparison(frame):
    required = {"basis", "target", "model", "baseline", "average_precision", "baseline_ap", "ap_delta"}
    if frame.empty or not required.issubset(frame):
        return
    apply_style()
    for (basis, target), group in frame.groupby(["basis", "target"]):
        means = group.groupby(["model", "baseline"])[["average_precision", "baseline_ap", "ap_delta"]].mean()
        means = means.dropna().sort_index()
        if means.empty:
            continue
        labels = [f"{model_label(m)} / {b.replace('_', ' ')}" for m, b in means.index]
        fig, ax = plt.subplots(figsize=(9, max(3, .4 * len(means) + 1.5)), layout="constrained")
        for i, row in enumerate(means.itertuples()):
            ax.plot([100 * row.baseline_ap, 100 * row.average_precision], [i, i],
                    color="#D8DCE0", linewidth=2)
            ax.scatter(100 * row.baseline_ap, i, marker="s", color=SECOND)
            ax.scatter(100 * row.average_precision, i, color=BLUE)
        ax.set_yticks(range(len(means)), labels)
        ax.invert_yaxis()
        ax.set(title=f"Model and baseline AP: {target_label(target)} ({basis})", xlabel="Mean AP, %",
               xlim=(0, 100))
        ax.grid(axis="x")
        ax.grid(axis="y", visible=False)
        fig.text(.98, .01, "Square: baseline  |  Circle: model", ha="right", fontsize=9)
        finish(fig)
        fig, ax = plt.subplots(figsize=(9, max(3, .4 * len(means) + 1.5)), layout="constrained")
        bars = ax.barh(labels, 100 * means.ap_delta, color=BLUE)
        ax.bar_label(bars, fmt="%+.1f", padding=4)
        ax.axvline(0, color=INK, linewidth=.8)
        ax.invert_yaxis()
        ax.margins(x=.2)
        ax.set(title=f"Model minus baseline: {target_label(target)} ({basis})", xlabel="Mean AP difference, pp")
        finish(fig)


def secondary_metrics(frame, target):
    names = {"roc_auc": "ROC AUC", "f1": "F1", "precision_at_10": "Precision@10",
             "precision_at_20": "Precision@20", "precision_at_50": "Precision@50",
             "recall_at_10": "Recall@10", "recall_at_20": "Recall@20", "recall_at_50": "Recall@50"}
    columns = [c for c in names if c in frame]
    if not columns or frame.empty:
        return
    part = frame[frame.target.eq(target) & frame.features.isin(["ALL", "all"])]
    if part.empty:
        return
    grid = part.groupby("model")[columns].mean().dropna(axis=1, how="all")
    if grid.empty:
        return
    fig, ax = plt.subplots(figsize=(max(6, .95 * len(grid.columns) + 2), 3.2), layout="constrained")
    image = ax.imshow(100 * grid, vmin=0, vmax=100, cmap="Blues", aspect="auto")
    ax.set_xticks(range(len(grid.columns)), [names[c] for c in grid.columns], rotation=35, ha="right")
    ax.set_yticks(range(len(grid)), [model_label(m) for m in grid.index])
    ax.grid(False)
    for (i, j), value in np.ndenumerate(grid.to_numpy()):
        if np.isfinite(value):
            ax.text(j, i, f"{100 * value:.1f}", ha="center", va="center",
                    color="white" if value > .58 else INK)
    fig.colorbar(image, ax=ax, label="Mean score, %", shrink=.8)
    ax.set_title(f"Other metrics for ALL: {target_label(target)}")
    finish(fig)
