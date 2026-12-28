"""Plot paired model scores from the current experiment tables."""
import matplotlib.pyplot as plt
from figure_export import show_figures
from figure_style import COLORS, apply_style


def plot_metrics(metrics):
    apply_style()
    if metrics.empty:
        print("No folds with usable training labels.")
        return
    for target, part in metrics.groupby("target"):
        scores = part[part.features.isin(["all", "baseline"])]
        scores = scores.assign(method=scores.model.where(scores.features.eq("baseline"), scores.model + " | all"))
        fig, ax = plt.subplots(figsize=(8, 4), layout="constrained")
        for i, (method, group) in enumerate(scores.groupby("method")):
            group = group.sort_values("fold")
            ax.plot(group.fold.astype(str), group.average_precision, marker="o", color=COLORS[i % len(COLORS)],
                    label=method)
        ax.set(title=target.replace("target_", "").replace("_", " ").title(),
               xlabel="Test fold", ylabel="Average precision", ylim=(0, 1.04))
        ax.legend(loc="best")
        show_figures()
        plt.close(fig)


def plot_ablation(metrics):
    apply_style()
    if metrics.empty:
        print("No ablation results.")
        return
    part = metrics[(metrics.features.str.startswith("without_")) & metrics.average_precision.notna()]
    for (target, model), group in part.groupby(["target", "model"]):
        full = metrics[(metrics.target == target) & (metrics.model == model) & metrics.features.eq("all")]
        paired = group.merge(full[["fold", "average_precision"]], on="fold", suffixes=("", "_all"))
        delta = (paired.average_precision_all - paired.average_precision).groupby(paired.features).mean().sort_values()
        if delta.empty:
            continue
        fig, ax = plt.subplots(figsize=(7, 3.4), layout="constrained")
        bars = ax.barh(delta.index.str.removeprefix("without_"), delta.values, color=COLORS[0])
        ax.bar_label(bars, fmt="%+.3f", padding=4)
        ax.axvline(0, color="#243447", linewidth=.8)
        ax.margins(x=.2)
        ax.set(title=f"{target.replace('target_', '')} | {model}",
               xlabel="Mean paired AP difference: all minus without group")
        show_figures()
        plt.close(fig)
