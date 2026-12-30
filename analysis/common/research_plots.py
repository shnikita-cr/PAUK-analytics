"""Plot model metrics, candidate rules, baseline comparison and ablation from the current tables."""
import matplotlib.pyplot as plt
from figure_export import show_figures
from figure_style import COLORS, apply_style

METRICS = (("average_precision", "PR AUC"), ("roc_auc", "ROC AUC"))
QUALITY = (("precision", "Precision"), ("conditional_recall", "Recall"), ("conditional_f1", "F1"))


def label(target: str) -> str:
    return target.removeprefix("target_").replace("_", " ").title()


def title(*parts) -> str:
    return " | ".join(part for part in parts if part)


def by_basis(frame, basis):
    """Yield (name, part); a table that already carries a basis column splits on it."""
    if "basis" in frame:
        yield from frame.groupby("basis")
    else:
        yield basis or "", frame


def plot_metrics(metrics, basis=None):
    """PR AUC and ROC AUC by fold, one figure per target."""
    apply_style()
    if metrics.empty:
        print("No folds with usable training labels.")
        return
    for name, frame in by_basis(metrics, basis):
        for target, part in frame.groupby("target"):
            scores = part[part.features.isin(["all", "baseline"])]
            if scores.empty:
                continue
            scores = scores.assign(method=scores.model.where(scores.features.eq("baseline"),
                                                             scores.model + " | all"))
            fig, axes = plt.subplots(1, len(METRICS), figsize=(11, 4), layout="constrained")
            for ax, (metric, caption) in zip(axes, METRICS, strict=True):
                for index, (method, group) in enumerate(scores.groupby("method")):
                    group = group.sort_values("fold")
                    ax.plot(group.fold.astype(str), group[metric], marker="o",
                            color=COLORS[index % len(COLORS)], label=method)
                ax.set(title=caption, xlabel="Test fold", ylabel=caption, ylim=(0, 1.04))
            axes[-1].legend(loc="best", fontsize=8)
            fig.suptitle(title(label(target), name))
            show_figures()
            plt.close(fig)


def plot_ablation(metrics, basis=None):
    """Mean paired score difference per excluded feature group, rows are models and columns are metrics."""
    apply_style()
    if metrics.empty:
        print("No ablation results.")
        return
    columns = [column for column, _ in METRICS]
    for name, frame in by_basis(metrics, basis):
        full = frame[frame.features.eq("all")]
        part = frame[frame.features.str.startswith("without_")]
        for target, group in part.groupby("target"):
            models = sorted(group.model.unique())
            fig, axes = plt.subplots(len(models), len(METRICS), figsize=(11, 3.4 * len(models)),
                                     layout="constrained", squeeze=False)
            for row, model_name in enumerate(models):
                scores = full[(full.target == target) & (full.model == model_name)][["fold", *columns]]
                paired = group[group.model == model_name].merge(scores, on="fold", suffixes=("", "_all"))
                for ax, (metric, caption) in zip(axes[row], METRICS, strict=True):
                    delta = (paired[f"{metric}_all"] - paired[metric]).groupby(paired.features).mean()
                    delta = delta.dropna().sort_values()
                    if delta.empty:
                        continue
                    bars = ax.barh(delta.index.str.removeprefix("without_"), delta.values, color=COLORS[0])
                    ax.bar_label(bars, fmt="%+.3f", padding=4, fontsize=8)
                    ax.axvline(0, color="#243447", linewidth=.8)
                    ax.margins(x=.25)
                    ax.set(title=f"{model_name} | {caption}", xlabel="Mean paired difference: all minus without group")
            fig.suptitle(title(label(target), "ablation", name))
            show_figures()
            plt.close(fig)


def plot_rules(quality):
    """Precision, recall and F1 of the candidate rules, one figure per target type."""
    apply_style()
    if quality.empty:
        print("No candidate rules.")
        return
    for target_type, part in quality.groupby("target_type"):
        scores = part.set_index("rule")[[column for column, _ in QUALITY]].rename(columns=dict(QUALITY))
        # An undefined score means the rule flagged nothing, so it stays at the bottom of the scale.
        scores = scores.fillna(0).sort_values("F1")
        fig, ax = plt.subplots(figsize=(9, .7 * len(scores) + 2), layout="constrained")
        scores.plot.barh(ax=ax, width=.8, color=COLORS[: len(QUALITY)])
        for bars in ax.containers:
            ax.bar_label(bars, fmt="%.2f", padding=3, fontsize=8)
        ax.margins(x=.2)
        ax.set(title=f"Candidate rule quality ({target_type})", xlabel="Score against definite labels",
               ylabel="", xlim=(0, 1.1))
        ax.legend(title="Metric", loc="best", fontsize=8)
        show_figures()
        plt.close(fig)


def plot_paired_comparison(paired):
    """Mean paired gap to each baseline, one figure per basis."""
    apply_style()
    if paired.empty:
        print("No paired comparison.")
        return
    for name, frame in paired.groupby("basis"):
        scores = frame.groupby(["target", "baseline"]).ap_delta.mean().unstack("baseline")
        scores.index = [label(target) for target in scores.index]
        fig, ax = plt.subplots(figsize=(9, .55 * len(scores) + 2.2), layout="constrained")
        scores.plot.barh(ax=ax, width=.8, color=COLORS[: scores.shape[1]])
        for bars in ax.containers:
            ax.bar_label(bars, fmt="%+.3f", padding=3, fontsize=8)
        ax.axvline(0, color="#243447", linewidth=.8)
        ax.margins(x=.2)
        ax.set(title=title("Model minus baseline", f"mean paired difference in average precision ({name})"),
               xlabel="Mean difference in average precision", ylabel="")
        ax.legend(title="Baseline", loc="best", fontsize=8)
        show_figures()
        plt.close(fig)
