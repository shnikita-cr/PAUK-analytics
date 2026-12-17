"""Presentation and checked summaries for the PAUK descriptive notebooks."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, MaxNLocator

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "01_descriptive_analytics" / "advanced"
COLORS = ("#1f77b4", "#0046ff", "#d97706", "#777777")
sns.set_theme(
    style="whitegrid",
    font="DejaVu Sans",
    rc={
        "figure.dpi": 190,
        "savefig.dpi": 300,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "grid.alpha": 0.14,
        "figure.facecolor": "white",
    },
)


def load(name):
    df = pd.read_csv(DATA / f"{name}.csv", low_memory=False)
    for col in (
        "is_itmo",
        "has_code",
        "archived",
        "is_fork",
        "has_readme",
        "mentioned",
        "implemented",
        "contributed",
        "owned",
    ):
        if col in df:
            df[col] = df[col].astype("boolean")
    if name == "RepositoryMatrix":
        import json

        catalog = json.loads((ROOT / "analysis" / "itmo_github_orgs.json").read_text())
        orgs = {entry["login"].lower() for entry in catalog["organizations"]}
        people = pd.read_csv(DATA / "Person.csv")[["github", "is_itmo"]].dropna()
        people["github"] = people.github.str.strip().str.lower()
        people = people.groupby("github").is_itmo.agg(lambda x: x.iloc[0] if x.nunique() == 1 else pd.NA)
        owners = pd.read_csv(DATA / "OwnerLinks.csv").dropna(subset=["owner_login"])
        owners["login"] = owners.owner_login.str.strip().str.lower()
        owners["flag"] = owners.login.map(people).astype("boolean")
        owners.loc[owners.owner_type.eq("organization"), "flag"] = pd.NA
        owners.loc[owners.login.isin(orgs), "flag"] = True

        def classification(flags):
            flags = flags.dropna().unique()
            return flags[0] if len(flags) == 1 else pd.NA

        mapping = owners.groupby("repo_id").flag.agg(classification)
        df["is_itmo"] = df.repo_id.map(mapping).astype("boolean")
        df["Группа владельца"] = df.is_itmo.map(
            {True: "Владелец связан с ИТМО", False: "Владелец: Person.is_itmo=False"}
        ).fillna("Принадлежность не определена")
    return df


def fmt(x, *, year=False):
    if year:
        return str(int(x))
    return f"{int(x):,}".replace(",", " ")


def med_label(v, year=False):
    if year:
        return f"Медиана: {int(v)}"
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "Медиана: " + s


def integer_ticks(ax, axis="y", year=False):
    obj = ax.yaxis if axis == "y" else ax.xaxis
    obj.set_major_locator(MaxNLocator(nbins=5, integer=True))
    obj.set_major_formatter(
        FuncFormatter(
            lambda value, pos: (str(int(value)) if year else fmt(value)) if abs(value - round(value)) < 1e-6 else ""
        )
    )


def groups(df):
    if "Группа владельца" in df:
        labels = ("Владелец связан с ИТМО", "Владелец: Person.is_itmo=False", "Принадлежность не определена")
        return [("Вся выборка", df)] + [(label, df[df["Группа владельца"] == label]) for label in labels]
    if "is_itmo" not in df:
        return [("Вся выборка", df)]
    if "authors_count" in df and "year" in df:
        labels = ("Есть автор ИТМО", "Автор ИТМО в графе не найден")
    elif "itmo_people_count" in df:
        labels = ("Есть участник ИТМО", "Участник ИТМО в графе не найден")
    else:
        labels = ("ИТМО", "is_itmo = False")
    result = [("Вся выборка", df), (labels[0], df[df.is_itmo.eq(True)]), (labels[1], df[df.is_itmo.eq(False)])]
    unknown = df[df.is_itmo.isna()]
    result.append(("Принадлежность не определена", unknown))
    return result


def group_overview(df, unit="объектов", definition=None):
    from IPython.display import Markdown, display

    if definition:
        display(Markdown("**Критерий группировки:** " + definition))
    names = groups(df)
    rows = [
        {
            "Группа": name,
            f"Число {unit}": len(part),
            "Доля от всей выборки, %": round(100 * len(part) / len(df), 2) if len(df) else 0,
        }
        for name, part in names[1:]
    ]
    if not rows:
        rows = [
            {
                "Группа": "Принадлежность не определена",
                f"Число {unit}": len(df),
                "Доля от всей выборки, %": 100.0 if len(df) else 0,
            }
        ]
    display(Markdown("**Состав выборки по критерию принадлежности к ИТМО**"))
    display(pd.DataFrame(rows))
    fig, ax = plt.subplots(figsize=(10.5, max(2.7, 0.62 * len(rows) + 1.4)), layout="constrained")
    counts = [r[f"Число {unit}"] for r in rows]
    bars = ax.barh([r["Группа"] for r in rows], counts, color=COLORS[1 : 1 + len(rows)])
    ax.invert_yaxis()
    ax.set_xlim(0, max(counts + [1]) * 1.2)
    for bar, row in zip(bars, rows, strict=False):
        ax.text(
            bar.get_width() + max(counts + [1]) * 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{row[f'Число {unit}']} ({row['Доля от всей выборки, %']:g}%)",
            va="center",
        )
    ax.set_xlabel(f"Число {unit}")
    ax.set_ylabel("")
    integer_ticks(ax, "x")
    ax.grid(axis="y", visible=False)
    plt.show()
    plt.close(fig)


def trimmed_view(series, *, year=False):
    v = pd.to_numeric(series, errors="coerce").dropna()
    if len(v) < 20 or year or v.nunique() <= 12:
        return None
    p99 = float(v.quantile(0.99))
    p95 = float(v.quantile(0.95))
    quantile = "P99" if p99 <= 0.65 * float(v.max()) else "P95"
    cutoff = p99 if quantile == "P99" else p95
    if cutoff >= v.max() or len(v[v > cutoff]) < 1 or v[v <= cutoff].nunique() < 3:
        return None
    return cutoff, quantile


def metric_table(df, names):
    rows = []
    for field, title in names.items():
        v = pd.to_numeric(df[field], errors="coerce").dropna()
        rows.append(
            {
                "Показатель": title,
                "Всего объектов": len(df),
                "С данными": len(v),
                "Без данных": len(df) - len(v),
                "Нулевых значений": int((v == 0).sum()),
                "Среднее": round(v.mean(), 2) if len(v) else None,
                "Медиана": round(v.median(), 2) if len(v) else None,
                "P90": round(v.quantile(0.9), 2) if len(v) else None,
                "P95": round(v.quantile(0.95), 2) if len(v) else None,
                "Максимум": v.max() if len(v) else None,
            }
        )
    return pd.DataFrame(rows)


def _empty(ax, title):
    ax.set_title(title, fontsize=10, pad=8)
    ax.text(0.5, 0.5, "Нет данных", transform=ax.transAxes, ha="center", va="center", color="#64748b")
    ax.set_axis_off()


def _distribution(ax, values, color, year=False):
    v = pd.to_numeric(values, errors="coerce").dropna()
    if v.empty:
        _empty(ax, "n = 0")
        return
    ints = bool(np.all(np.isclose(v, np.rint(v))))
    counts = v.value_counts().sort_index()
    if ints and (v.nunique() <= 24 or year):
        xs = np.arange(len(counts))
        bars = ax.bar(xs, counts.values, width=0.82, color=color)
        ax.set_xticks(xs, [fmt(x, year=year) for x in counts.index])
        if len(xs) > 10:
            ax.tick_params(axis="x", labelsize=8, rotation=45 if year else 0)
        if len(xs) <= 15:
            ax.bar_label(bars, padding=2, fontsize=8)
        ax.set_xlim(-0.6, max(0.6, len(xs) - 0.4))
    elif ints:
        width = max(1, int(np.ceil((v.max() - v.min() + 1) / 24)))
        bins = np.arange(np.floor(v.min()) - 0.5, np.ceil(v.max()) + width + 0.5, width)
        sns.histplot(v, bins=bins, ax=ax, color=color, edgecolor="white")
        integer_ticks(ax, "x")
    else:
        sns.histplot(v, bins="auto", ax=ax, color=color, edgecolor="white")
    ax.set_ylim(0, max(ax.get_ylim()[1], 1) * 1.12)
    ax.legend(
        [Patch(facecolor="white", edgecolor="none")],
        [med_label(float(v.median()), year=year)],
        loc="lower right",
        bbox_to_anchor=(1, 1.01),
        fontsize=9,
        framealpha=0.9,
        handlelength=0,
        handletextpad=0,
        borderpad=0.4,
    )
    ax.grid(axis="x", visible=False)
    integer_ticks(ax, "y")
    sns.despine(ax=ax)


def six_hist(df, column, title, *, bins=None, size=None, year=None, unit="объектов", percentile=None):
    v = pd.to_numeric(df[column], errors="coerce").dropna()
    year = column in ("year", "created_year") if year is None else year
    if percentile is not None and not 0 < percentile < 1:
        raise ValueError("percentile must be between 0 and 1")
    cutoff = float(v.quantile(percentile)) if percentile is not None and len(v) else None
    if cutoff is not None and (cutoff >= v.max() or v[v <= cutoff].nunique() < 2):
        cutoff = None
    parts = groups(df)
    if cutoff is None:
        ncols = 2
        nrows = int(np.ceil(len(parts) / ncols))
    else:
        ncols, nrows = 2, len(parts)
    fig, axes = plt.subplots(nrows, ncols, figsize=(15, 4.9 * nrows + 0.5), squeeze=False, layout="constrained")
    for i, (name, part) in enumerate(parts):
        values = pd.to_numeric(part[column], errors="coerce").dropna()
        views = [("Полный диапазон", values)]
        if cutoff is not None:
            views.append((f"До P{percentile * 100:g}: {cutoff:g}", values[values <= cutoff]))
        for j, (label, shown) in enumerate(views):
            ax = axes[i, j] if cutoff is not None else axes[i // ncols, i % ncols]
            if shown.empty:
                _empty(ax, f"{name}\n{label}: нет данных")
                continue
            _distribution(ax, shown, COLORS[i % len(COLORS)], year=year)
            ax.set_title(
                f"{name} | {label}\nПоказано: {fmt(len(shown))}; за пределами: {fmt(len(values) - len(shown))}",
                fontsize=10,
                pad=30,
            )
            ax.set_ylabel(f"Число {unit}")
            ax.set_xlabel(column)
    if cutoff is None and len(parts) % 2:
        axes[-1, -1].set_axis_off()
    fig.suptitle(title, fontsize=15, weight="bold")
    plt.show()
    plt.close(fig)


def compare_stats(df, metric):
    rows = []
    for name, part in groups(df):
        s = pd.to_numeric(part[metric], errors="coerce").dropna()
        if s.empty:
            rows.append({"Группа": name, "С данными": 0, "Медиана": None, "Среднее": None, "P90": None})
            continue
        rows.append(
            {
                "Группа": name,
                "С данными": len(s),
                "Медиана": round(s.median(), 2),
                "Среднее": round(s.mean(), 2),
                "P90": round(s.quantile(0.9), 2),
            }
        )
    return pd.DataFrame(rows)


def category_bars(df, field, title, *, top=12):
    parts = groups(df)
    fig, axes = plt.subplots(1, len(parts), figsize=(max(8, 4.8 * len(parts)), 5), squeeze=False, layout="constrained")
    for i, ((name, part), ax) in enumerate(zip(parts, axes[0], strict=False)):
        if part.empty:
            _empty(ax, f"{name}; n = 0")
            continue
        counts = (
            part[field]
            .astype("object")
            .where(part[field].notna(), "Нет данных")
            .map(lambda x: "Да" if x is True else "Нет" if x is False else str(x))
            .value_counts()
            .head(top)
        )
        bars = ax.barh(counts.index, counts.values, color=COLORS[i % len(COLORS)])
        ax.invert_yaxis()
        ax.bar_label(bars, padding=3, fontsize=9)
        ax.set_xlim(0, max(1, counts.max() * 1.25))
        ax.set_xlabel("Число объектов")
        ax.set_title(f"{name}; n = {len(part)}", fontsize=10)
        integer_ticks(ax, "x")
        ax.grid(axis="y", visible=False)
    fig.suptitle(title, fontsize=15, weight="bold")
    plt.show()
    plt.close(fig)


def bar_counts(df, key, value, title, top=12):
    sample = df.nlargest(top, value).sort_values(value, ascending=False)
    fig, ax = plt.subplots(figsize=(12, max(3.5, 0.5 * len(sample))), layout="constrained")
    bars = ax.barh(sample[key].astype(str), sample[value], color=COLORS[0])
    ax.invert_yaxis()
    ax.bar_label(bars, padding=3)
    ax.set_xlim(0, max(1, sample[value].max() * 1.18))
    ax.set_xlabel("Число объектов")
    ax.set_ylabel("")
    ax.set_title(title)
    integer_ticks(ax, "x")
    ax.grid(axis="y", visible=False)
    plt.show()
    plt.close(fig)


def coverage(df, columns, title):
    requirements = pd.read_csv(DATA / "FieldRequirements.csv")
    label = next((s for s in sorted(requirements.label.unique(), key=len, reverse=True) if s in title), None)
    if label is None:
        raise ValueError("Neo4j label must occur in chart title")
    schema = requirements[requirements.label == label]
    required = dict(
        zip(schema.field, schema.is_required.astype(str).str.lower().map({"true": True, "false": False}), strict=False)
    )
    rows = []
    for field in columns:
        if field not in df:
            continue
        s = df[field]
        if field in {"topics", "contributors", "fields"}:
            import ast

            def filled(value):
                if pd.isna(value) or not str(value).strip():
                    return False
                return bool(ast.literal_eval(value))

            present = s.map(filled)
        else:
            present = s.notna() & s.map(lambda x: bool(x.strip()) if isinstance(x, str) else True)
        count = int(present.sum())
        rows.append((field, 100 * count / len(df) if len(df) else 0, count, required.get(field)))
    rows.sort(key=lambda item: (-item[1], item[0]))
    fig, ax = plt.subplots(figsize=(10.8, max(2.4, len(rows) * 0.42 + 1)), layout="constrained")
    palette = {True: "#2784bd", False: "#b3d6eb", None: "#d4e6f2"}
    for i, (_field, share, count, required_flag) in enumerate(rows):
        ax.barh(i, share, 0.72, color=palette[required_flag])
        ax.text(share + 1, i, f"{share:.0f}% ({count}/{len(df)})", va="center", fontsize=9)
    ax.set_yticks(range(len(rows)), [row[0] for row in rows])
    ax.invert_yaxis()
    ax.set_xlim(0, 123)
    ax.set_xticks(np.arange(0, 101, 20))
    ax.set_xlabel("Заполненность, %")
    ax.set_title(title, fontsize=13)
    used = {row[3] for row in rows}
    if len(used) > 1:
        handles = [
            Patch(facecolor=palette[k], label=label)
            for k, label in [(True, "Обязательное"), (False, "Необязательное"), (None, "Не определено")]
            if k in used
        ]
        ax.legend(
            handles=handles,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.17),
            ncol=len(handles),
            frameon=False,
            fontsize=9,
        )
    ax.grid(axis="y", visible=False)
    plt.show()
    plt.close(fig)
