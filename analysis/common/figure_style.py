"""Shared typography and compact linear distribution plots."""

import matplotlib as mpl
import numpy as np
from matplotlib.ticker import MaxNLocator

INK = "#243447"
BLUE = "#0072B2"
COLORS = (BLUE, "#D55E00", "#009E73", "#CC79A7")


def apply_style():
    mpl.rcParams.update({
        "figure.dpi": 300, "savefig.dpi": 300,
        "figure.facecolor": "white", "axes.facecolor": "white",
        "font.family": "DejaVu Sans", "font.size": 10,
        "axes.titlesize": 12, "axes.titleweight": "medium",
        "axes.labelsize": 10, "axes.labelcolor": INK,
        "axes.edgecolor": "#cbd5e1", "axes.linewidth": .7,
        "axes.spines.top": False, "axes.spines.right": False,
        "axes.spines.left": False, "axes.grid": True,
        "axes.axisbelow": True, "grid.color": "#dbe3eb", "grid.alpha": .65,
        "grid.linewidth": .6, "axes.grid.axis": "y",
        "xtick.color": INK, "ytick.color": INK,
        "xtick.labelsize": 9, "ytick.labelsize": 9,
        "xtick.major.size": 0, "ytick.major.size": 0,
        "text.color": INK, "legend.frameon": False, "legend.fontsize": 9,
        "figure.titlesize": 14, "figure.titleweight": "semibold",
        "axes.prop_cycle": mpl.cycler(color=COLORS),
        "figure.constrained_layout.use": True,
    })


def histogram(ax, values, color=BLUE, *, bins=8, year=False, reference=None):
    """Count every observation; limit the number of adjacent count labels."""
    v = np.asarray(values, dtype=float)
    v = v[np.isfinite(v)]
    if not len(v):
        ax.text(.5, .5, "No data", transform=ax.transAxes, ha="center")
        ax.set_axis_off()
        return
    domain = v if reference is None else np.asarray(reference, dtype=float)
    domain = domain[np.isfinite(domain)]
    integers = np.all(domain == np.round(domain))
    low, high = domain.min(), domain.max()
    if integers and (high - low <= max(bins, 40) or year):
        x, counts = np.unique(v, return_counts=True)
        bars = ax.bar(x, counts, width=.8, color=color)
        ticks = np.unique(domain)
        ax.set_xticks(ticks if len(ticks) <= 10 else ticks[::int(np.ceil(len(ticks) / 10))])
        ax.set_xlim(low - .6, high + .6)
    else:
        if integers:
            width = max(1, int(np.ceil((high - low + 1) / bins)))
            edges = np.arange(low - .5, high + width, width)
            if edges[-1] <= high:
                edges = np.append(edges, edges[-1] + width)
        else:
            edges = np.linspace(low, high, bins + 1) if high > low else [low - .5, high + .5]
        counts, _, bars = ax.hist(v, bins=edges, color=color, edgecolor="white", linewidth=.8)
        ax.xaxis.set_major_locator(MaxNLocator(nbins=5, integer=integers))
        ax.set_xlim(edges[0], edges[-1])
    ax.bar_label(bars, labels=[f"{int(n):,}" if n else "" for n in counts], fontsize=8 if len(counts) <= 10 else 7, padding=3, rotation=90 if len(counts) > 10 else 0)
    ax.set_ylim(0, max(counts) * (1.38 if len(counts) > 10 else 1.22) + 1)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=4, integer=True))
    if year:
        ax.ticklabel_format(axis="x", style="plain", useOffset=False)
    ax.grid(axis="x", visible=False)
