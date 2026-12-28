"""Comparisons for the extended descriptive reports."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from figure_export import show_figures
from IPython.display import Markdown, display
from visuals import COLORS, fmt, groups, integer_ticks


def show_table(title, frame):
    display(Markdown(f"**{title}**"))
    display(frame)


def empty(ax, message="Нет данных"):
    ax.text(0.5, 0.5, message, ha="center", va="center", transform=ax.transAxes)
    ax.set_xticks([])
    ax.set_yticks([])


def finish(fig):
    show_figures()
    plt.close(fig)


def correlation_report(frame, fields, title):
    labels = list(fields.values())
    parts = [(name, part) for name, part in groups(frame) if not part.empty] or [("Вся выборка", frame)]
    rows, columns = (2, 2) if len(parts) <= 4 else (int(np.ceil(len(parts) / 2)), 2)
    fig, axes = plt.subplots(rows, columns, figsize=(max(7.8, min(15, 4 + len(labels)*.9)), max(5.5, min(13, 3 + len(labels)*.75))), layout="tight")
    for ax, (name, part) in zip(axes.flat, parts, strict=False):
        values = part[list(fields)].apply(pd.to_numeric, errors="coerce").rename(columns=fields)
        counts = values.notna().astype(int).T @ values.notna().astype(int)
        rho = values.corr(method="spearman", min_periods=3)
        table = rho.round(2).astype(object).where(rho.notna(), "Нет оценки")
        for col in labels:
            table[col] = [f"{v} ({n})" for v, n in zip(table[col], counts[col], strict=True)]
        show_table(f"{title}: {name}. ρ Спирмена (число пар)", table)
        ax.set_title(f"{name}\nОбъектов: {len(part)}")
        if not rho.notna().any().any():
            empty(ax, "Нет оценки" if len(part) else "Нет данных")
            continue
        sns.heatmap(
            rho,
            vmin=-1,
            vmax=1,
            cmap="vlag",
            center=0,
            annot=True,
            fmt=".2f",
            mask=rho.isna(),
            square=True,
            linewidths=0.3,
            ax=ax,
            annot_kws={"size": 9},
            cbar_kws={"shrink": 0.7, "label": "ρ Спирмена"},
        )
        ax.tick_params(axis="x", rotation=40, labelsize=8)
        for label in ax.get_xticklabels():
            label.set_ha("right")
        ax.tick_params(axis="y", rotation=0, labelsize=8)
    for ax in axes.flat[len(parts):]:
        ax.set_axis_off()
    fig.suptitle(f"{title} | Spearman correlation, at least 3 pairs", size=14)
    finish(fig)


def pair_boxes(frame, x, y, xlabel, ylabel, percentile=0.95):
    """Median and quartiles of Y per interval of X, split by repository group."""
    bins = pd.cut(frame[x], [-0.5, 0.5, 1.5, 2.5, np.inf], labels=["0", "1", "2", "3 и больше"])
    cap = float(frame[y].quantile(percentile))
    parts = groups(frame)
    views = [("Полный диапазон", None)]
    if cap < frame[y].max():
        views.append((f"До P{percentile * 100:g} = {cap:g}", cap))
    fig, axes = plt.subplots(len(parts), len(views), figsize=(5.5 * len(views), 2.9 * len(parts)),
                             squeeze=False, layout="constrained")
    for i, (name, part) in enumerate(parts):
        data = pd.DataFrame({"bin": bins.loc[part.index], "value": pd.to_numeric(part[y], errors="coerce")}).dropna()
        for j, (subtitle, limit) in enumerate(views):
            ax = axes[i, j]
            series = {}
            excluded = 0
            for label in bins.cat.categories:
                values = data.loc[data.bin.eq(label), "value"]
                if limit is not None:
                    excluded += int(values.gt(limit).sum())
                    values = values[values.le(limit)]
                series[label] = values.to_numpy(dtype=float)
            if not any(len(values) for values in series.values()):
                empty(ax)
            else:
                ax.boxplot(list(series.values()), positions=range(1, len(series) + 1), widths=.5,
                           showfliers=False, patch_artist=True, manage_ticks=False,
                           boxprops={"facecolor": COLORS[i], "alpha": .75},
                           medianprops={"color": "#243447"})
                ax.set_xticks(range(1, len(series) + 1),
                              [f"{label}\n({fmt(len(series[label]))})" for label in series])
                upper = limit if limit is not None else max(1.0, float(frame[y].max()))
                ax.set_ylim(0, upper * 1.08)
                integer_ticks(ax, "y")
                suffix = f"; исключено: {fmt(excluded)}" if limit is not None else ""
                ax.set_title(f"{name} | {subtitle}{suffix}", fontsize=10)
            ax.set_xlabel(xlabel, fontsize=9)
            ax.set_ylabel(ylabel, fontsize=9)
    fig.suptitle(f"{ylabel} по числу: {xlabel}. Интервалы значений по X: 0, 1, 2, 3 и больше", size=14)
    finish(fig)


def concentration(frame, field, title, *, min_objects=5, zoom=20):
    rows, drawings = [], []
    for i, (name, part) in enumerate(groups(frame)):
        s = np.sort(pd.to_numeric(part[field], errors="coerce").dropna().to_numpy(dtype=float))
        assert (s >= 0).all()
        total = s.sum()
        row = {"Группа": name, "С данными": len(s), "Сумма значений": total}
        for proportion in [0.01, 0.05, 0.10, 0.20]:
            k = int(np.ceil(len(s) * proportion))
            row[f"Верхние {proportion * 100:g}%, доля суммы, %"] = (
                round(100 * s[-k:].sum() / total, 2) if total else np.nan
            )
        row["Gini"] = (
            round(float((2 * np.dot(np.arange(1, len(s) + 1), s) / total - len(s) - 1) / len(s)), 3)
            if total
            else np.nan
        )
        if len(s) >= min_objects and total:
            drawings.append((name, s, total, row["Gini"], COLORS[i % len(COLORS)]))
        rows.append(row)
    fig, axes = plt.subplots(1, 2, figsize=(12.4, 4.4), layout="constrained")
    for ax in axes:
        ax.plot([0, 100], [0, 100], ls="--", lw=1, color="#333333", label="Равномерное распределение")
    for name, s, total, gini, color in drawings:
        share = np.arange(len(s) + 1) / len(s) * 100
        cumulative = np.r_[0, np.cumsum(s)] / total * 100
        for ax in axes:
            ax.plot(share, cumulative, lw=2, color=color, label=f"{name} (n={len(s)}; Gini={gini:.3f})")
    for ax, (subtitle, upper) in zip(axes, [("Весь диапазон: 0-100% объектов", 100),
                                            (f"Увеличение: 0-{zoom}% объектов", zoom)], strict=True):
        ax.set(xlabel="Доля объектов выборки, % (от меньшего значения к большему)",
               ylabel="Накопленная доля суммы, %", xlim=(0, upper), ylim=(0, 100), title=subtitle)
        integer_ticks(ax, "x")
    axes[0].legend(loc="upper left", fontsize=8)
    axes[1].legend(loc="upper left", fontsize=8)
    if not drawings:
        axes[0].text(.5, .5, "Нет групп с достаточным числом объектов", transform=axes[0].transAxes, ha="center")
    dropped = [name for name, part in groups(frame) if 0 < len(part) < min_objects]
    caption = f" | группы меньше {min_objects} объектов не показаны: {', '.join(dropped)}" if dropped else ""
    fig.suptitle(title + caption, fontsize=14)
    show_table(f"Концентрация: {title}", pd.DataFrame(rows))
    finish(fig)


def distributions(frame, field, title, percentile=0.95):
    values = frame[field].dropna()
    if values.empty:
        return
    cap = values.quantile(percentile)
    zoom = cap < values.max() and values[values.le(cap)].nunique() >= 2
    limits = [values.max(), cap] if zoom else [values.max()]
    subtitles = ["Полный диапазон", f"До P{percentile * 100:g} = {cap:g}"] if zoom else ["Полный диапазон"]
    parts = groups(frame)
    fig, axes = plt.subplots(1, len(limits), figsize=(10.5 if zoom else 7.5, 3.8),
                             squeeze=False, layout="constrained")
    box_fig, boxes = plt.subplots(1, len(limits), figsize=(10.5 if zoom else 7.5, 2.9),
                                  squeeze=False, layout="constrained", sharey=True)
    stats = []
    for j, (limit, subtitle) in enumerate(zip(limits, subtitles, strict=True)):
        ax, box = axes[0, j], boxes[0, j]
        for i, (name, part) in enumerate(parts):
            s = part[field].dropna()
            view = s[s.le(limit)]
            stats.append({"Группа": name, "Диапазон": subtitle, "Показано": len(view),
                          "За пределами": len(s) - len(view), "Медиана": view.median()})
            if len(view):
                sns.ecdfplot(x=view, stat="percent", ax=ax, color=COLORS[i], lw=1.9, label=name)
                box.boxplot(view.to_numpy(), positions=[i], vert=False, patch_artist=True,
                            widths=.48, boxprops={"facecolor": COLORS[i], "alpha": .7},
                            medianprops={"color": "#243447"},
                            flierprops={"markersize": 2, "alpha": .30}, manage_ticks=False)
        ax.set(title=subtitle, xlabel=title, ylabel="Доля объектов, %", ylim=(0, 102))
        box.set(title=subtitle, xlabel=title)
        box.set_yticks(range(len(parts)), [name for name, _ in parts], fontsize=8)
        box.set_ylim(len(parts) - .5, -.5)
        left = min(0, values.min())
        right = max(left + 1, limit)
        for panel in (ax, box):
            panel.set_xlim(left - (right - left) * .03, right + (right - left) * .04)
            integer_ticks(panel, "x")
    from matplotlib.lines import Line2D

    handles = [Line2D([], [], color=COLORS[i], label=name) for i, (name, _) in enumerate(parts)]
    fig.legend(handles=handles, loc="outside lower center", ncol=2, fontsize=8)
    fig.suptitle(f"{title}: функция распределения", fontsize=14)
    box_fig.suptitle(f"{title}: медиана, квартили и разброс", fontsize=14)
    show_table(title, pd.DataFrame(stats))
    show_figures()
    plt.close(fig)
    plt.close(box_fig)


def yearly_chart(tables, title, unit):
    columns = 2 if len(tables) > 1 else 1
    rows = int(np.ceil(len(tables) / columns))
    fig, axes = plt.subplots(rows, columns, figsize=(5.4 * columns, 3.15 * rows), layout="constrained")
    max_value = max([int(d[unit].max()) for _, d in tables if len(d)] + [1])
    for i, (ax, (group, table)) in enumerate(zip(axes.flat, tables, strict=False)):
        if table.empty:
            empty(ax)
        else:
            sns.barplot(data=table, x="Год", y=unit, color=COLORS[i], ax=ax, errorbar=None)
            ax.bar_label(ax.containers[0], padding=3, fontsize=9)
            ax.set_ylim(0, max_value * 1.18)
            integer_ticks(ax)
        ax.set_title(group, fontsize=11)
        ax.set_xlabel("Год публикации")
        ax.set_ylabel(unit)
    for ax in axes.flat[len(tables):]:
        ax.set_axis_off()
    fig.suptitle(title, fontsize=14)
    finish(fig)
