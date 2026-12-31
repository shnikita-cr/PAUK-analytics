"""Plots for saved selection, reuse and social statistics."""

import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from figure_style import BLUE, INK, apply_style
from model_visuals import finish, read_table


def selection_funnel(directory):
    path = directory / "selection-funnel.json"
    if not path.is_file():
        return
    rows = json.loads(path.read_text(encoding="utf-8"))
    if not rows:
        return
    apply_style()
    counts = pd.Series([row["reason"] for row in rows]).value_counts()
    fig, ax = plt.subplots(figsize=(8, max(2.8, .45 * len(counts) + 1.5)), layout="constrained")
    bars = ax.barh(counts.index, counts.values, color=BLUE)
    ax.bar_label(bars, padding=4)
    ax.invert_yaxis()
    ax.set(title="Repository selection outcomes", xlabel="Repositories")
    ax.margins(x=.15)
    finish(fig)


def overlap(directory):
    frame = read_table(directory / "reuse_overlap.csv")
    if frame.empty:
        return
    grid = frame.pivot(index="way_a", columns="way_b", values="repositories")
    grid = grid.reindex(columns=grid.index)
    apply_style()
    fig, ax = plt.subplots(figsize=(7, 5.5), layout="constrained")
    image = ax.imshow(grid, cmap="Blues", vmin=0, aspect="auto")
    ax.set_xticks(range(len(grid.columns)), grid.columns, rotation=35, ha="right")
    ax.set_yticks(range(len(grid)), grid.index)
    ax.grid(False)
    for (i, j), value in np.ndenumerate(grid.to_numpy()):
        if np.isfinite(value):
            ax.text(j, i, f"{value:.0f}", ha="center", va="center",
                    color="white" if value > grid.max().max() * .55 else INK)
    fig.colorbar(image, ax=ax, label="Repositories", shrink=.8)
    ax.set_title("Repository overlap by reuse signal")
    finish(fig)


def rule_quality(directory, name="benchmark_metrics.csv"):
    frame = read_table(directory / name)
    if frame.empty:
        return
    apply_style()
    for kind, group in frame.groupby("target_type"):
        fig, axes = plt.subplots(1, 3, figsize=(12, max(3, .45 * len(group) + 1.5)),
                                 sharey=True, layout="constrained")
        for ax, col, name in zip(axes, ["precision", "conditional_recall", "conditional_f1"],
                                 ["Precision", "Conditional recall", "Conditional F1"], strict=True):
            values = group.set_index("rule")[col].dropna() * 100
            bars = ax.barh(values.index, values.values, color=BLUE)
            ax.bar_label(bars, fmt="%.1f", padding=3, fontsize=8)
            ax.set(title=name, xlabel="%", xlim=(0, 110))
        axes[0].invert_yaxis()
        fig.suptitle(f"Candidate rules: {kind.replace('_', ' ')}")
        finish(fig)


def sensitivity(directory):
    frame = read_table(directory / "reuse_threshold_sensitivity.csv")
    if not frame.empty:
        apply_style()
        for policy, part in frame.groupby("independence_policy"):
            fig, ax = plt.subplots(figsize=(8, 4.5), layout="constrained")
            for selection, group in part.groupby("selection"):
                group = group.sort_values("threshold")
                ax.plot(group.threshold, group.share_pct, marker="o", label=selection)
                last = group.iloc[-1]
                ax.annotate(selection, (last.threshold, last.share_pct), xytext=(5, 0),
                            textcoords="offset points", va="center")
            ax.set(title=f"Fork threshold sensitivity: {policy.replace('_', ' ')}",
                   xlabel="Minimum functional additions", ylabel="Repositories with candidate, %")
            ax.margins(x=.18, y=.15)
            finish(fig)
    selection = read_table(directory / "sensitivity.csv")
    if selection.empty:
        return
    cols = [c for c in selection if c.endswith("_pct")]
    if not cols:
        return
    fig, axes = plt.subplots(1, len(cols), figsize=(3.3 * len(cols), 3.5), sharey=True,
                             squeeze=False, layout="constrained")
    for ax, col in zip(axes[0], cols, strict=True):
        values = selection.set_index("selection")[col]
        bars = ax.barh(values.index, values.values, color=BLUE)
        ax.bar_label(bars, fmt="%.1f", padding=3, fontsize=8)
        ax.set(title=col.removesuffix("_pct").replace("_", " ").capitalize(), xlabel="%", xlim=(0, 110))
    axes[0, 0].invert_yaxis()
    fig.suptitle("Reuse signals by selection rule")
    finish(fig)


def social(directory):
    frame = read_table(directory / "rank_correlations.csv")
    if not frame.empty:
        apply_style()
        grid = frame.pivot(index="group", columns="metric", values="spearman_r")
        fig, ax = plt.subplots(figsize=(6, 4), layout="constrained")
        image = ax.imshow(grid, cmap="RdBu_r", vmin=-1, vmax=1, aspect="auto")
        ax.set_xticks(range(len(grid.columns)), grid.columns)
        ax.set_yticks(range(len(grid)), grid.index)
        ax.grid(False)
        for (i, j), value in np.ndenumerate(grid.to_numpy()):
            if np.isfinite(value):
                ax.text(j, i, f"{value:.2f}", ha="center", va="center",
                        color="white" if abs(value) > .6 else INK)
        fig.colorbar(image, ax=ax, label="Spearman rho")
        ax.set_title("Contacts and publication activity")
        finish(fig)
    people = read_table(directory / "contacts_dataset.csv")
    if people.empty:
        return
    fig, ax = plt.subplots(figsize=(7, 4.5), layout="constrained")
    image = ax.hexbin(people.publications, people.contacts, gridsize=35, mincnt=1, cmap="Blues")
    fig.colorbar(image, ax=ax, label="People")
    ax.set(title="Contacts by publication count", xlabel="Publications per person", ylabel="Contacts per person")
    finish(fig)


def topic_coverage(directory):
    frame = read_table(directory / "topic_metrics.csv")
    if frame.empty:
        return
    apply_style()
    # Counts repeat for each model and feature set. Keep one copy per fold.
    counts = frame.drop_duplicates(["target", "fold", "topic"])
    for target, group in counts.groupby("target"):
        totals = group.groupby("topic", dropna=False)[["n", "positives"]].sum().sort_values("n")
        totals = totals[totals.n > 0]
        if totals.empty:
            continue
        fig, axes = plt.subplots(1, 2, figsize=(10, max(3, .4 * len(totals) + 1.5)),
                                 sharey=True, layout="constrained")
        labels = [str(t) if pd.notna(t) else "Unknown" for t in totals.index]
        for ax, values, unit in [(axes[0], totals.n, "Repository years"),
                                 (axes[1], 100 * totals.positives / totals.n, "Positive labels, %")]:
            bars = ax.barh(labels, values, color=BLUE)
            ax.bar_label(bars, fmt="%.1f" if ax is axes[1] else "%.0f", padding=3, fontsize=8)
            ax.set_xlabel(unit)
            ax.margins(x=.2)
        axes[0].invert_yaxis()
        fig.suptitle(f"Topic coverage: {target.removeprefix('target_').replace('_', ' ')}")
        finish(fig)
