"""High-resolution Seaborn figures for the PAUK descriptive study."""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "01_descriptive_analytics" / "advanced"

sns.set_theme(
    context="notebook",
    style="whitegrid",
    palette="deep",
    font="DejaVu Sans",
    rc={
        "figure.dpi": 170,
        "savefig.dpi": 250,
        "font.size": 10,
        "axes.titlesize": 11,
        "axes.titleweight": "semibold",
        "axes.labelsize": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "grid.alpha": 0.17,
        "grid.linewidth": 0.65,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    },
)
COLORS = ("#2869A2", "#168A86", "#D08340")


def load(name: str) -> pd.DataFrame:
    frame = pd.read_csv(DATA / f"{name}.csv", low_memory=False)
    for column in (
        "is_itmo", "has_code", "archived", "is_fork", "has_readme",
        "mentioned", "implemented", "contributed", "owned",
    ):
        if column in frame:
            frame[column] = frame[column].astype("boolean")
    return frame


def fmt(value: float) -> str:
    return f"{value:,.0f}".replace(",", " ")


def tukey_positive(data: pd.Series) -> tuple[pd.Series, float]:
    """Trim positive upper outliers with Tukey's 1.5 IQR fence; keep zeros."""
    values = pd.to_numeric(data, errors="coerce").dropna()
    positive = values[values > 0]
    if len(positive) < 4:
        return values, float("inf")
    q1, q3 = np.quantile(positive, [0.25, 0.75])
    fence = float(q3 + 1.5 * (q3 - q1))
    return values[values <= fence], fence


def metric_table(frame: pd.DataFrame, names: dict[str, str]) -> pd.DataFrame:
    result = []
    for field, label in names.items():
        values = pd.to_numeric(frame[field], errors="coerce").dropna()
        trimmed, _ = tukey_positive(values)
        result.append({
            "Показатель": label, "Число объектов": len(frame),
            "Известных значений": len(values), "Пропусков": len(frame) - len(values),
            "Нулей": int((values == 0).sum()),
            "Среднее": round(float(values.mean()), 2) if len(values) else None,
            "Медиана": round(float(values.median()), 2) if len(values) else None,
            "P90": round(float(values.quantile(.9)), 2) if len(values) else None,
            "P95": round(float(values.quantile(.95)), 2) if len(values) else None,
            "Максимум": round(float(values.max()), 2) if len(values) else None,
            "Убрано выбросов": len(values) - len(trimmed),
        })
    return pd.DataFrame(result)


def groups(frame: pd.DataFrame) -> list[tuple[str, pd.DataFrame]]:
    if "is_itmo" not in frame:
        raise ValueError("The ITMO comparison requires an is_itmo field")
    return [
        ("Вся выборка", frame),
        ("ИТМО", frame[frame["is_itmo"]]),
        ("Вне ИТМО", frame[not frame["is_itmo"]]),
    ]


def six_hist(frame: pd.DataFrame, column: str, title: str, *, bins=26, size=(17, 8.7)):
    """Compare six distributions, with positive Tukey trimming per group."""
    fig, axes = plt.subplots(2, 3, figsize=size, layout="constrained")
    for col, (name, part) in enumerate(groups(frame)):
        values = pd.to_numeric(part[column], errors="coerce").dropna()
        trimmed, fence = tukey_positive(values)
        for row, sample in enumerate((values, trimmed)):
            ax = axes[row, col]
            if len(sample):
                sns.histplot(x=sample, bins=min(bins, max(1, int(np.sqrt(len(sample)) * 1.2))),
                             color=COLORS[col], edgecolor="white", linewidth=.6,
                             alpha=.82, ax=ax)
                if len(sample) > 1 and sample.nunique() > 1:
                    ax.axvline(sample.median(), color="#283445", linewidth=1.4,
                               linestyle="--", label="Медиана")
                    ax.legend(loc="upper right", frameon=False, fontsize=8)
                if len(sample) < 5:
                    sns.rugplot(x=sample, color="#283445", height=.06, ax=ax)
            else:
                ax.text(.5, .5, "Нет наблюдений", ha="center", va="center",
                        transform=ax.transAxes, color="#758197")
            excluded = len(values) - len(sample)
            caption = f"n = {fmt(len(sample))}; исключено = {fmt(excluded)}"
            if row == 1 and np.isfinite(fence):
                caption += f"; порог = {fence:,.1f}"
            ax.set_title(f"{name} · {'Все значения' if row == 0 else 'Без выбросов'}\n{caption}", pad=13)
            ax.set_xlabel(title)
            ax.set_ylabel("Число объектов")
            ax.set_xscale("linear")
            ax.set_yscale("linear")
            ax.ticklabel_format(axis="x", style="plain", useOffset=False)
            ax.grid(axis="x", visible=False)
            sns.despine(ax=ax)
    fig.suptitle(title, fontsize=18, fontweight="bold")
    plt.show()
    plt.close(fig)


def category_bars(frame: pd.DataFrame, field: str, title: str, *, top=9):
    fig, axes = plt.subplots(1, 3, figsize=(17, 5.2), layout="constrained")
    for i, (ax, (name, part)) in enumerate(zip(axes, groups(frame), strict=False)):
        counts = (part[field].astype("object").where(part[field].notna(), "Нет данных")
                  .astype(str).value_counts().head(top).sort_values())
        if len(counts):
            sns.barplot(x=counts.to_numpy(), y=counts.index.to_list(), orient="h",
                        color=COLORS[i], errorbar=None, ax=ax)
            ax.bar_label(ax.containers[0], padding=3, fontsize=8)
        ax.set_title(f"{name} · n = {fmt(len(part))}", pad=11)
        ax.set_xlabel("Число объектов")
        ax.set_ylabel("")
        ax.set_xlim(left=0)
        ax.grid(axis="y", visible=False)
        sns.despine(ax=ax)
    fig.suptitle(title, fontsize=16, fontweight="bold")
    plt.show()
    plt.close(fig)


def bar_counts(frame: pd.DataFrame, key: str, value: str, title: str, top=12):
    sample = frame.nlargest(top, value).sort_values(value)
    fig, ax = plt.subplots(figsize=(13, max(4.5, top * .48)), layout="constrained")
    sns.barplot(data=sample, x=value, y=key, orient="h",
                color=COLORS[0], errorbar=None, ax=ax)
    ax.set_xlabel("Число")
    ax.set_ylabel("")
    ax.set_title(title, fontsize=16, pad=14)
    ax.grid(axis="y", visible=False)
    if ax.containers:
        ax.bar_label(ax.containers[0], padding=3, fontsize=8)
    ax.set_xlim(left=0)
    sns.despine(ax=ax)
    plt.show()
    plt.close(fig)


def compare_stats(frame: pd.DataFrame, metric: str) -> pd.DataFrame:
    result = []
    for name, part in groups(frame):
        values = pd.to_numeric(part[metric], errors="coerce").dropna()
        trimmed, _ = tukey_positive(values)
        for mode, sample in (("Исходные", values), ("Без выбросов", trimmed)):
            result.append({"Группа": name, "Данные": mode, "N": len(sample),
                           "Удалено": len(values) - len(sample),
                           "Медиана": round(float(sample.median()), 2) if len(sample) else None,
                           "Среднее": round(float(sample.mean()), 2) if len(sample) else None,
                           "P90": round(float(sample.quantile(.9)), 2) if len(sample) else None})
    return pd.DataFrame(result)


def coverage(frame: pd.DataFrame, columns: list[str], title: str):
    shares = frame[columns].notna().mean().mul(100).sort_values()
    values = shares.reset_index()
    values.columns = ["Поле", "Заполнено, %"]
    fig, ax = plt.subplots(figsize=(13, max(4.5, len(columns) * .42)), layout="constrained")
    sns.barplot(data=values, x="Заполнено, %", y="Поле", orient="h",
                color=COLORS[1], errorbar=None, ax=ax)
    ax.set_xlim(0, 108)
    ax.set_title(title, fontsize=16, pad=14)
    ax.set_ylabel("")
    ax.grid(axis="y", visible=False)
    ax.bar_label(ax.containers[0], labels=[f"{v:.1f}%" for v in shares],
                 padding=4, fontsize=9)
    sns.despine(ax=ax)
    plt.show()
    plt.close(fig)
