"""Presentation and checked summaries for the PAUK descriptive notebooks."""

from __future__ import annotations

from textwrap import fill

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from figure_export import show_figures
from figure_style import COLORS, apply_style, histogram
from matplotlib.patches import Patch
from matplotlib.ticker import FuncFormatter, MaxNLocator

from config import ROOT, TABLES, table_filename

DATA = TABLES
apply_style()

def load(name):
    df = pd.read_parquet(DATA / table_filename(name))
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
        import re

        catalog = json.loads((ROOT / "analysis" / "itmo_github_orgs.json").read_text())
        orgs = {entry["login"].lower() for entry in catalog["organizations"]}
        people = pd.read_parquet(DATA / table_filename("Person"))[["github", "is_itmo"]].dropna()
        people["github"] = people.github.str.strip().str.lower()
        people = people.groupby("github").is_itmo.agg(lambda x: x.iloc[0] if x.nunique() == 1 else pd.NA)
        profiles = {}
        for line in (DATA / "graph_profiles.jsonl").read_text(encoding="utf-8").splitlines():
            if line.strip():
                record = json.loads(line)
                profiles[(record.get("login") or "").casefold()] = record
        itmo_text = re.compile(r"(?<!\w)itmo(?!\w)", re.IGNORECASE)

        owners = pd.read_parquet(DATA / table_filename("OwnerLinks")).dropna(subset=["owner_login"])
        owners["login"] = owners.owner_login.str.strip().str.lower()
        owners["flag"] = owners.login.map(people).astype("boolean")
        owners.loc[owners.owner_type.eq("organization"), "flag"] = pd.NA
        owners.loc[owners.login.isin(orgs), "flag"] = True

        def classification(flags):
            flags = flags.dropna().unique()
            return flags[0] if len(flags) == 1 else pd.NA

        def owner_signals(row):
            found = []
            if row.login in orgs:
                found.append("каталог организаций")
            if "itmo" in row.login:
                found.append("ИТМО в логине")
            profile = profiles.get(row.login) or {}
            text = " ".join(str(profile.get(key) or "") for key in ("company", "location", "name"))
            if itmo_text.search(text):
                found.append("ИТМО в профиле")
            if pd.notna(row.flag) and row.flag:
                found.append("Person.is_itmo=True")
            return found

        owners["signals"] = owners.apply(owner_signals, axis=1)
        owners["linked"] = owners.signals.map(bool)
        owners["cause"] = ""
        owners.loc[owners.owner_type.eq("organization") & ~owners.login.isin(orgs), "cause"] = "организация вне каталога"
        owners.loc[owners.owner_type.eq("user") & owners.flag.isna(), "cause"] = "пользователь не оценён"

        grouped = owners.groupby("repo_id")
        mapping = grouped.flag.agg(classification)
        df["is_itmo"] = df.repo_id.map(mapping).astype("boolean")
        df["Аудит владельца"] = df.is_itmo.map(
            {True: "ИТМО (владелец из каталога или Person.is_itmo=True)",
             False: "Не ИТМО (Person.is_itmo=False)"}
        ).fillna("Принадлежность не определена")
        df["Причина"] = df.repo_id.map(
            grouped.cause.agg(lambda values: next((value for value in values if value), ""))
        ).fillna("нет строки владения")
        df["Признаки владельца"] = df.repo_id.map(
            grouped.signals.agg(lambda parts: ", ".join(sorted({s for part in parts for s in part})) or "нет")
        ).fillna("нет")
        linked = df.repo_id.map(grouped.linked.any()).fillna(False)
        df["Группа владельца"] = linked.map(
            {True: "ИТМО (связь владельца найдена)", False: "Не отмечены как ИТМО"}
        )
    return df


def fmt(x, *, year=False):
    if year:
        return str(int(x))
    return f"{int(x):,}".replace(",", " ")


def med_label(v, year=False):
    if year:
        return f"Медиана: {v:g}"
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
        labels = ("ИТМО (связь владельца найдена)", "Не отмечены как ИТМО")
        return [("Вся выборка", df)] + [(label, df[df["Группа владельца"] == label]) for label in labels]
    if "is_itmo" not in df:
        return [("Вся выборка", df)]
    if "authors_count" in df and "year" in df:
        labels = ("Есть автор ИТМО (is_itmo=True)", "Автор ИТМО в графе не найден")
    elif "itmo_people_count" in df:
        labels = ("Есть участник ИТМО (is_itmo=True)", "Нет участников ИТМО (is_itmo=False)")
    else:
        labels = ("ИТМО (is_itmo=True)", "Не ИТМО (is_itmo=False)")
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
    fig, ax = plt.subplots(figsize=(8.6, max(2.3, 0.46 * len(rows) + 1.2)), layout="constrained")
    counts = [r[f"Число {unit}"] for r in rows]
    bars = ax.barh([r["Группа"] for r in rows], counts, color=COLORS[1 : 1 + len(rows)])
    ax.invert_yaxis()
    ax.set_xlim(0, max(counts + [1]) * 1.35)
    for bar, row in zip(bars, rows, strict=False):
        ax.text(
            bar.get_width() + max(counts + [1]) * 0.015,
            bar.get_y() + bar.get_height() / 2,
            f"{row[f'Число {unit}']} ({row['Доля от всей выборки, %']:g}%)",
            va="center",
        )
    ax.set_xlabel(f"Число {unit}")
    ax.set_title(f"Распределение {unit} по принадлежности к ИТМО")
    ax.set_ylabel("")
    integer_ticks(ax, "x")
    ax.grid(axis="y", visible=False)
    show_figures()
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


def numeric_summary(series):
    v = pd.to_numeric(series, errors="coerce").dropna()
    n = len(series)
    quantiles = v.quantile([0.25, 0.75, 0.9, 0.95])
    return {
        "Всего объектов": n,
        "С данными": len(v),
        "Без данных": n - len(v),
        "Без данных, %": round(100 * (n - len(v)) / n, 2) if n else None,
        "Нулевых значений": int((v == 0).sum()),
        "Нули от известных, %": round(100 * (v == 0).mean(), 2) if len(v) else None,
        "Среднее": round(v.mean(), 2),
        "Медиана": round(v.median(), 2),
        "P25": round(quantiles.loc[0.25], 2),
        "P75": round(quantiles.loc[0.75], 2),
        "IQR": round(quantiles.loc[0.75] - quantiles.loc[0.25], 2),
        "P90": round(quantiles.loc[0.9], 2),
        "P95": round(quantiles.loc[0.95], 2),
        "Максимум": v.max(),
    }


def metric_table(df, names):
    return pd.DataFrame([{"Показатель": title, **numeric_summary(df[field])} for field, title in names.items()])


def _empty(ax, title):
    ax.set_title(title, fontsize=10, pad=8)
    ax.text(0.5, 0.5, "Нет данных", transform=ax.transAxes, ha="center", va="center", color="#64748b")
    ax.set_axis_off()


def _distribution(ax, values, color, year=False, reference=None):
    v = pd.to_numeric(values, errors="coerce").dropna()
    if v.empty:
        _empty(ax, "n = 0")
        return
    histogram(ax, v, color, year=year, reference=reference)
    ax.text(.98, .96, med_label(float(v.median()), year=year),
            transform=ax.transAxes, ha="right", va="top", fontsize=8,
            bbox={"facecolor": "white", "edgecolor": "none", "alpha": .92, "pad": 2})


def six_hist(df, column, title, *, bins=None, size=None, year=None, unit="объектов", percentile=None, xlabel=None):
    v = pd.to_numeric(df[column], errors="coerce").dropna()
    year = column in ("year", "created_year") if year is None else year
    if percentile is not None and not 0 < percentile < 1:
        raise ValueError("percentile must be between 0 and 1")
    if percentile is None:
        trimmed = trimmed_view(v, year=year)
        cutoff, quantile = trimmed if trimmed else (None, None)
        cutoff_label = f"P{quantile[1:]}" if quantile else None
    else:
        cutoff = float(v.quantile(percentile)) if len(v) else None
        if cutoff is not None and (cutoff >= v.max() or v[v <= cutoff].nunique() < 2):
            cutoff = None
        cutoff_label = f"P{percentile * 100:g}"
    parts = groups(df)
    for i, (name, part) in enumerate(parts):
        values = pd.to_numeric(part[column], errors="coerce").dropna()
        views = [("Полный диапазон", values, v)]
        if cutoff is not None:
            shown = values[values <= cutoff]
            views.append((f"До {cutoff_label}: {cutoff:g}", shown, shown))
        fig, axes = plt.subplots(1, len(views), figsize=(5.6 * len(views), 3.6),
                                 squeeze=False, layout="constrained")
        for ax, (label, shown, reference) in zip(axes[0], views, strict=True):
            if shown.empty:
                _empty(ax, f"{label}: нет данных")
                continue
            _distribution(ax, shown, COLORS[i % len(COLORS)], year=year, reference=reference)
            ax.set_title(
                f"{label}\nПоказано: {fmt(len(shown))}; за пределами: {fmt(len(values) - len(shown))}",
                fontsize=10, pad=8,
            )
            ax.set_ylabel(f"Число {unit}")
            ax.set_xlabel(xlabel or column)
        caption = f"\nСлева: полный диапазон; справа: отсечение до {cutoff_label} ({cutoff:g})" if cutoff is not None else ""
        fig.suptitle(f"{title} | {name}" + caption, fontsize=13, weight="medium")
        show_figures()
        plt.close(fig)


def compare_stats(df, metric):
    return pd.DataFrame([{"Группа": name, **numeric_summary(part[metric])} for name, part in groups(df)])


def category_bars(df, field, title, *, top=12):
    parts = groups(df)
    nrows = int(np.ceil(len(parts) / 2))
    count = min(top, max(part[field].nunique(dropna=False) for _, part in parts))
    fig, axes = plt.subplots(nrows, 2, figsize=(10.5, max(2.5, .40 * count + 1.1) * nrows),
                             squeeze=False, layout="constrained")
    for i, ((name, part), ax) in enumerate(zip(parts, axes.flat, strict=False)):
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
        bars = ax.barh([fill(str(label), 23) for label in counts.index], counts.values, height=.62, color=COLORS[i % len(COLORS)])
        ax.invert_yaxis()
        ax.bar_label(bars, padding=3, fontsize=9)
        ax.set_xlim(0, max(1, counts.max() * 1.25))
        ax.set_xlabel("Число объектов")
        ax.set_title(f"{name}; n = {len(part)}", fontsize=10)
        integer_ticks(ax, "x")
        ax.grid(axis="y", visible=False)
    for ax in axes.flat[len(parts):]:
        ax.set_axis_off()
    fig.suptitle(title, fontsize=14, weight="medium")
    show_figures()
    plt.close(fig)


def bar_counts(df, key, value, title, top=12):
    sample = df.nlargest(top, value).sort_values(value, ascending=False)
    if sample.empty:
        return
    fig, ax = plt.subplots(figsize=(8.8, max(2.6, 0.36 * len(sample) + 1.2)), layout="constrained")
    bars = ax.barh([fill(str(v), 42) for v in sample[key]], sample[value], color=COLORS[0])
    ax.invert_yaxis()
    ax.bar_label(bars, padding=3)
    ax.set_xlim(0, max(1, sample[value].max() * 1.18))
    ax.set_xlabel("Число объектов")
    ax.set_ylabel("")
    ax.set_title(title)
    integer_ticks(ax, "x")
    ax.grid(axis="y", visible=False)
    show_figures()
    plt.close(fig)


def coverage(df, columns, title):
    requirements = pd.read_parquet(DATA / table_filename("FieldRequirements"))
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
    fig, ax = plt.subplots(figsize=(8.8, max(2.4, len(rows) * 0.34 + 1)), layout="constrained")
    palette = {True: COLORS[0], False: "#8ecae6", None: "#d6eaf8"}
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
        fig.legend(
            handles=handles,
            loc="outside lower center",
            ncol=len(handles),
            frameon=False,
            fontsize=9,
        )
    ax.grid(axis="y", visible=False)
    show_figures()
    plt.close(fig)


def grouped_coverage(parts, features, title):
    """Compare field fill rates across selection groups with grouped columns."""
    sizes = dict(parts)
    rows = [
        {"Группа": name, "Поле": field, "Доля, %": 100 * part[field].notna().mean() if len(part) else 0.0}
        for name, part in parts
        for field in features
        if field in part
    ]
    piv = pd.DataFrame(rows).pivot(index="Поле", columns="Группа", values="Доля, %").reindex(features)
    fig, ax = plt.subplots(figsize=(11, max(4.2, 0.5 * len(features) + 1.6)), layout="constrained")
    n = len(piv.columns)
    width = 0.8 / max(1, n)
    x = np.arange(len(piv))
    for i, name in enumerate(piv.columns):
        bars = ax.bar(
            x + (i - (n - 1) / 2) * width, piv[name].to_numpy(), width,
            color=COLORS[i % len(COLORS)], label=f"{name} (n = {fmt(len(sizes[name]))})",
        )
        ax.bar_label(bars, fmt="%.0f%%", padding=2, fontsize=8)
    ax.set_xticks(x, piv.index, rotation=20, ha="right")
    ax.set_ylim(0, 120)
    ax.set_yticks(np.arange(0, 101, 20))
    ax.set_ylabel("Заполненность, %")
    ax.set_title(title, fontsize=13)
    ax.grid(axis="x", visible=False)
    fig.legend(loc="outside lower center", ncol=n, frameon=False, fontsize=9)
    show_figures()
    plt.close(fig)
