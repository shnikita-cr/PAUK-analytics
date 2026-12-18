"""Comparisons for the extended descriptive reports."""

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from IPython.display import Markdown, display
from visuals import COLORS, groups, integer_ticks


def show_table(title, frame):
    display(Markdown(f"**{title}**"))
    display(frame)


def empty(ax, message="Нет данных"):
    ax.text(0.5, 0.5, message, ha="center", va="center", transform=ax.transAxes)
    ax.set_xticks([])
    ax.set_yticks([])


def finish(fig):
    plt.show()
    plt.close(fig)


def correlation_report(frame, fields, title):
    labels = list(fields.values())
    fig, axes = plt.subplots(2, 2, figsize=(17, 13), layout="constrained")
    for ax, (name, part) in zip(axes.flat, groups(frame), strict=True):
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
            cbar=False,
            ax=ax,
            annot_kws={"size": 9},
        )
        ax.tick_params(axis="x", rotation=40, labelsize=8)
        for label in ax.get_xticklabels():
            label.set_ha("right")
        ax.tick_params(axis="y", rotation=0, labelsize=8)
    from matplotlib.cm import ScalarMappable
    from matplotlib.colors import Normalize

    fig.colorbar(
        ScalarMappable(norm=Normalize(-1, 1), cmap=sns.color_palette("vlag", as_cmap=True)),
        ax=axes,
        shrink=0.7,
        label="ρ Спирмена",
    )
    fig.suptitle(title, size=17)
    finish(fig)


def scatter_pairs(frame, x, y, xlabel, ylabel, percentile=0.95):
    values = frame[[x, y]].dropna()
    limits = values.quantile(percentile)
    cropped = values.le(limits).all(axis=1)
    zoom = bool((~cropped).any() and values[cropped][x].nunique() > 1 and values[cropped][y].nunique() > 1)
    fig, axes = plt.subplots(4, 2 if zoom else 1, figsize=(15 if zoom else 9, 17), squeeze=False, layout="constrained")
    for i, (name, part) in enumerate(groups(frame)):
        pair = part[[x, y]].dropna()
        views = [("Полный диапазон", pair)]
        if zoom:
            views += [
                (f"До P{percentile * 100:g}: X ≤ {limits[x]:g}; Y ≤ {limits[y]:g}", pair[pair.le(limits).all(axis=1)])
            ]
        for ax, (subtitle, view) in zip(axes[i], views, strict=True):
            ax.set_title(f"{name}\n{subtitle}\nПар: {len(view)}; исключено: {len(pair) - len(view)}", fontsize=11)
            if view.empty:
                empty(ax)
            else:
                sns.scatterplot(
                    data=view, x=x, y=y, color=COLORS[i], s=52, alpha=0.65, linewidth=0.4, edgecolor="white", ax=ax
                )
                # Common ranges support direct comparison between groups.
                for field, setter in [(x, ax.set_xlim), (y, ax.set_ylim)]:
                    upper = limits[field] if subtitle != "Полный диапазон" else values[field].max()
                    setter(-max(0.3, upper * 0.025), max(1, upper * 1.06))
                integer_ticks(ax, "x")
                integer_ticks(ax, "y")
            ax.set_xlabel(xlabel)
            ax.set_ylabel(ylabel)
    fig.suptitle(f"{ylabel} и {xlabel}", size=16)
    finish(fig)


def concentration(frame, field, title):
    rows = []
    fig, ax = plt.subplots(figsize=(9, 5.5), layout="constrained")
    ax.plot([0, 100], [0, 100], ls="--", lw=1, color="#999999", label="Равномерное распределение")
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
        row["Джини"] = (
            round(float((2 * np.dot(np.arange(1, len(s) + 1), s) / total - len(s) - 1) / len(s)), 3)
            if total
            else np.nan
        )
        rows.append(row)
        if total:
            ax.plot(
                np.arange(len(s) + 1) / len(s) * 100,
                np.r_[0, np.cumsum(s)] / total * 100,
                lw=2,
                color=COLORS[i],
                label=f"{name} (n={len(s)}; Джини={row['Джини']:.3f})",
            )
    ax.set(
        xlabel="Доля объектов, % (от меньшего значения к большему)",
        ylabel="Накопленная доля суммы, %",
        xlim=(0, 100),
        ylim=(0, 100),
    )
    ax.legend(loc="upper left", fontsize=9)
    ax.set_title(title)
    show_table(f"Концентрация: {title}", pd.DataFrame(rows))
    finish(fig)


def distributions(frame, field, title, percentile=0.95):
    values = frame[field].dropna()
    if values.empty:
        return
    cap = values.quantile(percentile)
    zoom = cap < values.max() and values[values.le(cap)].nunique() >= 2
    fig, axes = plt.subplots(2, 2 if zoom else 1, figsize=(17 if zoom else 11, 9), squeeze=False, layout="constrained")
    for j in range(axes.shape[1]):
        limit = cap if j else values.max()
        ax, box = axes[:, j]
        samples, labels, colors = [], [], []
        for i, (name, part) in enumerate(groups(frame)):
            s = part[field].dropna()
            view = s[s.le(limit)]
            if view.empty:
                labels.append(f"{name}: нет данных")
            else:
                labels.append(f"{name}: {len(view)}; исключено {len(s) - len(view)}")
                sns.ecdfplot(
                    x=view, stat="proportion", ax=ax, color=COLORS[i], lw=2, label=f"{name}; медиана {view.median():g}"
                )
            samples.append(view.to_numpy())
            colors.append(COLORS[i])
        subtitle = f"До P{percentile * 100:g} = {cap:g}" if j else "Полный диапазон"
        ax.set_title(f"Эмпирическая функция распределения: {subtitle}")
        ax.set_xlabel(title)
        ax.set_ylabel("Доля показанных объектов")
        ax.legend(fontsize=8, loc="lower right")
        integer_ticks(ax, "x")
        integer_ticks(box, "x")
        for i, sample in enumerate(samples):
            if len(sample):
                sns.boxplot(
                    x=sample,
                    ax=box,
                    color=colors[i],
                    width=0.45,
                    flierprops={"markersize": 2, "alpha": 0.35},
                    positions=[i],
                    orient="h",
                    native_scale=True,
                )
        box.set_yticks(range(len(labels)), labels, fontsize=9)
        box.set_ylim(len(labels) - 0.5, -0.5)
        box.set_title(f"Размах, медиана и квартили: {subtitle}")
        box.set_xlabel(title)
        box.set_xlim(-max(0.2, limit * 0.03), max(1, limit * 1.05))
        ax.set_xlim(box.get_xlim())
    fig.suptitle(title, fontsize=16)
    finish(fig)


def yearly_chart(tables, title, unit):
    fig, axes = plt.subplots(2, 2, figsize=(15, 8), layout="constrained")
    max_value = max([int(d[unit].max()) for _, d in tables if len(d)] + [1])
    for i, (ax, (group, table)) in enumerate(zip(axes.flat, tables, strict=True)):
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
    fig.suptitle(title, fontsize=16)
    finish(fig)
