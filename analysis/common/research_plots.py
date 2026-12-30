"""Plot model metrics, candidate rules, baseline comparison and ablation from the current tables."""
import matplotlib.pyplot as plt
import numpy as np
from figure_export import show_figures
from figure_style import COLORS, INK, apply_style
from matplotlib.patches import Patch

METRICS = (("average_precision", "AP"), ("roc_auc", "ROC AUC"))
QUALITY = (("precision", "Precision"), ("conditional_recall", "Recall"), ("conditional_f1", "F1"))
MEAN = {"marker": "D", "markersize": 4, "markerfacecolor": "white", "markeredgecolor": INK}


def label(target: str) -> str:
    return target.removeprefix("target_").replace("_", " ").title()


def title(*parts) -> str:
    return " | ".join(part for part in parts if part)


def mean_of(values) -> float:
    return float(np.nanmean(values)) if values.size and not np.all(np.isnan(values)) else 0.0


def by_basis(frame, basis):
    """Yield (name, part); a table that already carries a basis column splits on it."""
    if "basis" in frame:
        yield from frame.groupby("basis")
    else:
        yield basis or "", frame


def boxplot(ax, groups, positions, colors, width=.6):
    """Horizontal box per group, coloured, with the median printed next to it."""
    artists = ax.boxplot(groups, orientation="horizontal", positions=positions, widths=width,
                         patch_artist=True, showmeans=True, manage_ticks=False,
                         medianprops={"color": INK}, meanprops=MEAN)
    for index, box in enumerate(artists["boxes"]):
        box.set(facecolor=colors[index % len(colors)], alpha=.8)
    for position, values in zip(positions, groups, strict=True):
        values = np.asarray(values, dtype=float)
        if values.size:
            ax.text(.99, position, f"{np.median(values):.2f}", transform=ax.get_yaxis_transform(),
                    ha="right", va="center", fontsize=8)


def plot_metrics(metrics, basis=None):
    """Fold-by-fold scores with their spread below, one figure per target."""
    apply_style()
    if metrics.empty:
        print("No folds with usable training labels.")
        return
    for name, frame in by_basis(metrics, basis):
        for target, part in frame.groupby("target"):
            scores = part[part.features.isin(["all", "ALL", "baseline"])]
            if scores.empty:
                continue
            scores = scores.assign(method=scores.model.where(scores.features.eq("baseline"),
                                                             scores.model + " | all"))
            order = sorted(scores.method.unique(),
                           key=lambda method: -scores.loc[scores.method == method, "average_precision"].median())
            fig, axes = plt.subplots(2, len(METRICS), figsize=(11, 8), layout="constrained")
            for column, (metric, caption) in enumerate(METRICS):
                for index, method in enumerate(order):
                    group = scores[scores.method == method].sort_values("fold")
                    axes[0][column].plot(group.fold.astype(str), group[metric], marker="o",
                                         color=COLORS[index % len(COLORS)], label=method)
                axes[0][column].set(title=caption, xlabel="Test fold", ylabel=caption, ylim=(0, 1.04))
                boxplot(axes[1][column], [scores.loc[scores.method == method, metric].dropna().to_numpy()
                                          for method in order], range(len(order)),
                        [COLORS[index % len(COLORS)] for index in range(len(order))])
                axes[1][column].set(title=f"{caption} spread", xlabel=caption, ylabel="", xlim=(-.02, 1.12))
                axes[1][column].set_yticks(range(len(order)), order)
            axes[0][-1].legend(loc="best", fontsize=8)
            fig.suptitle(title(label(target), name))
            show_figures()
            plt.close(fig)


def plot_ablation(metrics, basis=None):
    """Mean paired gap and its spread per excluded feature group, one figure per target."""
    apply_style()
    if metrics.empty:
        print("No ablation results.")
        return
    columns = [column for column, _ in METRICS]
    for name, frame in by_basis(metrics, basis):
        full = frame[frame.features.isin(["all", "ALL"])]
        part = frame[frame.features.str.startswith("without_")]
        for target, group in part.groupby("target"):
            models = sorted(group.model.unique())
            fig, axes = plt.subplots(2 * len(models), len(METRICS), figsize=(11, 6 * len(models)),
                                     layout="constrained", squeeze=False)
            for row, model_name in enumerate(models):
                scores = full[(full.target == target) & (full.model == model_name)][["fold", *columns]]
                paired = group[group.model == model_name].merge(scores, on="fold", suffixes=("", "_all"))
                features = sorted(paired.features.unique())
                names = [feature.removeprefix("without_") for feature in features]
                for column, (metric, caption) in enumerate(METRICS):
                    gaps = [paired.loc[paired.features == feature, f"{metric}_all"].to_numpy(dtype=float)
                            - paired.loc[paired.features == feature, metric].to_numpy(dtype=float)
                            for feature in features]
                    bars = axes[2 * row][column].barh(names, [mean_of(gap) for gap in gaps])
                    axes[2 * row][column].bar_label(bars, fmt="%+.3f", padding=4, fontsize=8)
                    axes[2 * row][column].axvline(0, color=INK, linewidth=.8)
                    axes[2 * row][column].margins(x=.25)
                    axes[2 * row][column].set(title=f"{model_name} | mean | {caption}",
                                              xlabel="Mean paired difference: all minus without group")
                    boxplot(axes[2 * row + 1][column], gaps, range(len(features)), [COLORS[0]] * len(features))
                    axes[2 * row + 1][column].margins(x=.35)
                    axes[2 * row + 1][column].set(title=f"{model_name} | spread | {caption}",
                                                  xlabel="Paired difference: all minus without group", ylabel="")
                    axes[2 * row + 1][column].set_yticks(range(len(features)), names)
            fig.suptitle(title(label(target), "ablation", name))
            show_figures()
            plt.close(fig)


def plot_target_correlation(matrix):
    """Phi heatmap of the target pairs, one figure per basis."""
    apply_style()
    if matrix.empty:
        print("No target pairs.")
        return
    for name, frame in matrix.groupby("basis"):
        names = sorted(set(frame["first"]) | set(frame["second"]))
        position = {target: index for index, target in enumerate(names)}
        grid = np.full((len(names), len(names)), np.nan)
        for row in frame.itertuples():
            grid[position[row.first], position[row.second]] = row.phi
            grid[position[row.second], position[row.first]] = row.phi
        np.fill_diagonal(grid, 1.0)
        fig, ax = plt.subplots(figsize=(.8 * len(names) + 4, .8 * len(names) + 3), layout="constrained")
        image = ax.imshow(grid, cmap="RdBu_r", vmin=-1, vmax=1)
        ax.set_xticks(range(len(names)), [label(target) for target in names], rotation=45, ha="right", fontsize=8)
        ax.set_yticks(range(len(names)), [label(target) for target in names], fontsize=8)
        for (row_index, column_index), value in np.ndenumerate(grid):
            if not np.isnan(value):
                ax.text(column_index, row_index, f"{value:.2f}", ha="center", va="center", fontsize=7,
                        color="white" if abs(value) > .6 else INK)
        fig.colorbar(image, ax=ax, shrink=.75, label="Phi coefficient on shared known rows")
        fig.suptitle(title("Target association", name))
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
    """Mean paired gap to each baseline and its spread by fold, one figure per basis."""
    apply_style()
    if paired.empty:
        print("No paired comparison.")
        return
    for name, frame in paired.groupby("basis"):
        targets = sorted(frame.target.unique())
        names = [label(target) for target in targets]
        baselines = sorted(frame.baseline.unique())
        mean = frame.groupby(["target", "baseline"]).ap_delta.mean().unstack("baseline")
        mean.index = names
        fig, axes = plt.subplots(1, 2, figsize=(14, .55 * len(targets) + 2.2), layout="constrained")
        mean.plot.barh(ax=axes[0], width=.8, color=COLORS[: len(baselines)])
        for bars in axes[0].containers:
            axes[0].bar_label(bars, fmt="%+.3f", padding=3, fontsize=8)
        axes[0].axvline(0, color=INK, linewidth=.8)
        axes[0].margins(x=.2)
        axes[0].set(title="Mean paired difference", xlabel="Mean difference in average precision", ylabel="")
        axes[0].legend(title="Baseline", loc="best", fontsize=8)
        offsets = np.linspace(-.28, .28, len(baselines)) if len(baselines) > 1 else np.zeros(1)
        for index, baseline in enumerate(baselines):
            gaps = [frame.loc[(frame.target == target) & (frame.baseline == baseline), "ap_delta"].dropna().to_numpy()
                    for target in targets]
            boxplot(axes[1], gaps, [position + offsets[index] for position in range(len(targets))],
                    [COLORS[index]] * len(targets), width=.24)
        axes[1].axvline(0, color=INK, linewidth=.8)
        axes[1].margins(x=.3)
        axes[1].set(title="Spread by fold", xlabel="Paired difference in average precision", ylabel="")
        axes[1].set_yticks(range(len(targets)), names)
        axes[1].legend(handles=[Patch(facecolor=COLORS[index], alpha=.8, label=baseline)
                                for index, baseline in enumerate(baselines)], title="Baseline", loc="best", fontsize=8)
        fig.suptitle(title("Model minus baseline", name))
        show_figures()
        plt.close(fig)
