"""Display temporal experiments in percentage units."""
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from figure_export import show_figures
from figure_style import BLUE, INK, apply_style


def load(root, stage, name):
    path = Path(root) / "data" / stage / name
    if not path.exists():
        print(f"Results unavailable: {stage}/{name}")
        return pd.DataFrame()
    return pd.read_csv(path)


def percent(frame):
    """Keep counts unchanged and display metric rates as percentages."""
    result = frame.copy()
    rates = {"average_precision", "roc_auc", "f1", "prevalence", "share", "precision", "recall",
             "precision_at_10", "precision_at_20", "precision_at_50",
             "recall_at_10", "recall_at_20", "recall_at_50", "top_overlap_at_10",
             "top_overlap_at_20", "top_overlap_at_50", "baseline_ap", "extended_ap"}
    differences = {"mean_ap_delta", "ci_low", "ci_high", "ap_delta"}
    for column in result.columns:
        if column in rates:
            result[column] = (100 * result[column]).round(2)
            result = result.rename(columns={column: f"{column} (%)"})
        elif column in differences:
            result[column] = (100 * result[column]).round(2)
            result = result.rename(columns={column: f"{column} (pp)"})
    return result


def model_summary(frame, target):
    if frame.empty:
        return frame
    part = frame[frame.target.eq(target)]
    return part.groupby(["model", "features"], as_index=False).agg(
        folds=("fold", "nunique"), mean_ap=("average_precision", "mean"),
        mean_f1=("f1", "mean"), mean_roc=("roc_auc", "mean"),
        mean_prevalence=("prevalence", "mean")).sort_values("mean_ap", ascending=False)


def summary_percent(frame):
    result = frame.copy()
    for column in ("mean_ap", "mean_f1", "mean_roc", "mean_prevalence"):
        if column in result:
            result[column] = (100 * result[column]).round(2)
            result = result.rename(columns={column: f"{column} (%)"})
    return result


def plot_sets(frame, target, model):
    from model_visuals import absolute, heatmap, time_series

    if frame.empty:
        return
    part = frame[frame.model.eq(model)]
    apply_style()
    absolute(part, target)
    heatmap(part, target)
    time_series(part, target)


def plot_intervals(frame, target, model):
    if frame.empty:
        return
    part = frame[(frame.target == target) & (frame.model == model)].dropna(subset=["ci_low", "ci_high"])
    if part.empty:
        return
    apply_style()
    part = part.sort_values("mean_ap_delta")
    labels = part.left + " minus " + part.right
    fig, ax = plt.subplots(figsize=(10, max(3, .42 * len(part) + 1.5)), layout="constrained")
    positions = range(len(part))
    ax.hlines(positions, 100 * part.ci_low, 100 * part.ci_high, color=BLUE, linewidth=2)
    ax.scatter(100 * part.mean_ap_delta, positions, color=INK, zorder=3)
    ax.axvline(0, color=INK, linewidth=.8)
    ax.set_yticks(list(positions), labels)
    ax.set(title=f"Paired AP differences: {target.removeprefix('target_').replace('_', ' ')}",
           xlabel="Mean AP difference, pp (95% bootstrap interval)")
    show_figures()
    plt.close(fig)
