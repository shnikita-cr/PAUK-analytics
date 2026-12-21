"""Presentation-ready figures for saved graph analytics results."""

from pathlib import Path
from textwrap import fill

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from figure_style import BLUE, INK, apply_style, histogram
from matplotlib.collections import LineCollection

apply_style()

GRAPH_NAMES = {
    "coauthors": "Coauthorship", "coauthors_fractional": "Coauthorship (fractional)",
    "coauthors_small": "Coauthorship (small teams)", "codevelopers": "Co-development",
    "repositories_authors": "Repositories linked by authors",
    "repositories_developers": "Repositories linked by developers", "departments": "Departments",
}

def graph_title(name):
    return GRAPH_NAMES.get(name, name.replace("_", " ").capitalize())


def read_table(directory: Path, name: str):
    try:
        return pd.read_csv(
            directory / f"{name}.csv",
            dtype={"node_id": str, "source_id": str, "target_id": str},
        )
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def distribution(values, label, unit="Nodes"):
    values = pd.to_numeric(values, errors="coerce").dropna()
    values = values[np.isfinite(values)]
    if values.empty:
        return
    name, sep, metric = label.partition(": ")
    metric = metric.replace("_", " ") if sep else name.replace("_", " ")
    title = f"{graph_title(name)} | {metric.capitalize()}" if sep else metric.capitalize()
    cap = values.quantile(.95)
    clipped = values[values <= cap]
    zoom = len(clipped) < len(values)
    fig, axes = plt.subplots(1, 2 if zoom else 1, figsize=(10, 3.4) if zoom else (6.3, 3.3),
                             squeeze=False, layout="constrained")
    panels = [(values, f"Full range · n = {len(values):,}")]
    if zoom:
        panels.append((clipped, f"Through P95 = {cap:.4g} · n = {len(clipped):,}"))
    for ax, (data, subtitle) in zip(axes.flat, panels, strict=True):
        histogram(ax, data)
        ax.set(title=subtitle, xlabel=metric.capitalize(), ylabel=unit)
    fig.suptitle(title)
    plt.show()
    plt.close(fig)


def distance_plot(directory):
    """Read sorted histogram chunks and select exact ECDF support points for display."""
    states = {}
    for chunk in pd.read_csv(
        directory / "distances.csv",
        chunksize=100_000,
        usecols=["graph", "scope", "distance_type", "distance", "pairs", "reachable_pairs"],
    ):
        part = chunk[chunk.scope.eq("all")]
        for key, group in part.groupby(["graph", "distance_type"], sort=False):
            total = int(group.reachable_pairs.iloc[0])
            if key not in states:
                ranks = np.unique(np.linspace(1, total, min(total, 2000), dtype=np.int64))
                states[key] = {"ranks": ranks, "seen": 0, "index": 0, "x": [], "y": []}
            state = states[key]
            cumulative = group.pairs.to_numpy(dtype=np.int64).cumsum() + state["seen"]
            end = np.searchsorted(state["ranks"], cumulative[-1], side="right")
            indices = np.searchsorted(cumulative, state["ranks"][state["index"]:end])
            state["x"].extend(group.distance.to_numpy()[indices])
            state["y"].extend(100 * cumulative[indices] / total)
            state.update(seen=int(cumulative[-1]), index=end)

    for (name, kind), state in states.items():
        fig, ax = plt.subplots(figsize=(7.6, 3.5), layout="constrained")
        ax.plot(state["x"], state["y"], color=BLUE, linewidth=2.2)
        ax.fill_between(state["x"], state["y"], alpha=.12, color=BLUE)
        ax.set(
            xlabel=f"{kind.replace('_', ' ').title()}",
            ylabel="Reachable ordered pairs (%)",
            ylim=(0, 102),
            title=f"{graph_title(name)} | {kind.replace('_', ' ').capitalize()}",
        )
        ax.grid(alpha=.22)
        ax.spines[["top", "right"]].set_visible(False)
        ax.text(
            .99, .04, f"{len(state['x']):,} display points",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=8, color="#555555",
        )
        plt.show()
        plt.close(fig)


def strongest_edges(directory, names, limit=20):
    """Keep only the largest counts per graph while scanning the full edge table."""
    selected = {name: pd.DataFrame() for name in names}
    for chunk in pd.read_csv(
        directory / "edges.csv",
        chunksize=100_000,
        dtype={"source_id": str, "target_id": str},
    ):
        for name, group in chunk[chunk.graph.isin(names)].groupby("graph"):
            selected[name] = pd.concat([selected[name], group]).nlargest(limit, "common_count")
    return selected


def heatmap(table, title, xlabel, ylabel):
    if table.empty:
        return
    name, sep, description = title.partition(": ")
    fig, ax = plt.subplots(figsize=(max(6, table.shape[1] * .50 + 1.8),
                                   max(3.5, table.shape[0] * .42 + 1.5)),
                           layout="constrained")
    def cell_label(value):
        if not value:
            return ""
        if abs(value) >= 1_000_000:
            return f"{value / 1_000_000:.1f}m"
        if abs(value) >= 1_000:
            return f"{value / 1_000:.1f}k"
        return f"{value:.3g}"

    labels = table.map(cell_label)
    sns.heatmap(table, cmap="Blues", annot=labels, fmt="", linewidths=.45,
                linecolor="white", cbar_kws={"label": "Total edge weight", "shrink": .8},
                annot_kws={"fontsize": 8}, ax=ax)
    ax.set(title=f"{graph_title(name)} | {description}" if sep else title,
           xlabel=xlabel, ylabel=ylabel)
    ax.tick_params(axis="both", labelrotation=0)
    plt.show()
    plt.close(fig)


def local_graph(nodes, edges, name, seed):
    """Draw a radial ego network with all links and non-overlapping name columns."""
    rows = nodes[nodes.graph.eq(name)].copy()
    if rows.empty:
        return
    rows["node_id"] = rows.node_id.astype(str)
    rows = rows.set_index("node_id")
    centrality = pd.to_numeric(rows.betweenness, errors="coerce").fillna(0).clip(lower=0)
    groups = pd.to_numeric(rows.community_id, errors="coerce").fillna(-1).astype(int)
    marked = rows.index[rows.center.eq(True)]
    root = marked[0] if len(marked) else centrality.idxmax()
    link_rows = edges[edges.graph.eq(name)] if not edges.empty else edges
    links = [(str(r.source_id), str(r.target_id), float(r.weight))
             for r in link_rows.itertuples(index=False)]
    sizes = 30 + 120 * centrality / max(float(centrality.max()), 1e-15)
    # Keep each Louvain group contiguous on the ring.
    neighbours = sorted((n for n in rows.index if n != root),
                        key=lambda n: (groups[n], -centrality[n], n))
    halves = (neighbours[: (len(neighbours) + 1) // 2], neighbours[(len(neighbours) + 1) // 2 :][::-1])
    positions = {root: np.zeros(2)}
    for side, half in zip((-1, 1), halves, strict=True):
        if not half:
            continue
        angles = np.linspace(np.pi * .45, -np.pi * .45, len(half)) if len(half) > 1 else [0]
        for node, angle in zip(half, angles, strict=True):
            positions[node] = np.array([side * np.cos(angle), np.sin(angle)])
    palette = plt.get_cmap("tab20")
    order = groups.value_counts().index.tolist()
    colors = {g: palette((i % 10) * 2 + (i // 10) % 2) for i, g in enumerate(order)}

    def node_name(node):
        value = rows.at[node, "name"] if "name" in rows else None
        return str(value).strip() if pd.notna(value) and str(value).strip() else "ID " + node

    fig, ax = plt.subplots(figsize=(11, 6.7), layout="none")
    fig.subplots_adjust(left=.025, right=.975, top=.86, bottom=.19)
    fig.suptitle(f"{graph_title(name)} | strongest direct neighbours", y=.97)
    ax.set_title(f"{node_name(root)}   ·   {len(rows):,} nodes / {len(links):,} edges",
                 fontsize=11, pad=8)
    max_weight = max((w for _, _, w in links), default=1)
    if any(not np.isfinite(w) or w <= 0 for _, _, w in links):
        raise ValueError("Expected finite positive collaboration weights")
    for incident in (False, True):
        selected = [(a, b, w) for a, b, w in links if (root in (a, b)) == incident]
        ax.add_collection(LineCollection(
            [(positions[a], positions[b]) for a, b, _ in selected],
            linewidths=[.3 + 2 * np.sqrt(w / max_weight) for _, _, w in selected],
            colors=BLUE if incident else "#64748b",
            alpha=.5 if incident else .07, zorder=1 if incident else 0,
        ))
    for node, (x, y) in positions.items():
        ax.scatter(x, y, s=max(105, sizes[node] * 1.5) if node == root else sizes[node],
                   color=colors[groups[node]], edgecolors=INK if node == root else "white",
                   linewidths=1.8 if node == root else .8, zorder=3)
    for side, half in zip((-1, 1), halves, strict=True):
        if not half:
            continue
        label_y = np.linspace(.98, -.98, len(half)) if len(half) > 1 else [0]
        for node, y in zip(half, label_y, strict=True):
            x0, y0 = positions[node]
            ax.plot([x0, side * 1.10, side * 1.19], [y0, y, y],
                    color=colors[groups[node]], linewidth=.65, alpha=.72, zorder=2)
            label = node_name(node)
            words = label.split()
            if name in {"coauthors", "codevelopers"} and len(words) == 3 and all(
                word[0] in "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЭЮЯ" for word in words
            ):
                label = f"{words[0]} {words[1][0]}. {words[2][0]}."
            if len(label) > 35:
                label = label[:34] + "…"
            label = fill(label, width=35, break_long_words=True)
            if len(order) > 8:
                label += f" [{groups[node]}]"
            ax.text(side * 1.24, y, label, ha="left" if side > 0 else "right", va="center",
                    fontsize=8.4, color=INK, linespacing=1.0)
    if len(order) == 1:
        group_note = f"All nodes belong to Louvain group {order[0]}"
        fig.text(.5, .105, group_note, ha="center", fontsize=9)
    elif len(order) <= 8:
        handles = [plt.Line2D([], [], marker="o", linestyle="none", color=colors[g],
                              label=f"Group {g} ({int((groups == g).sum())} nodes)") for g in order]
        fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5, .065),
                   ncol=min(4, len(order)), title="Louvain groups in this view", fontsize=8)
    else:
        fig.text(.5, .105, "Bracketed numbers identify Louvain groups", ha="center", fontsize=9)
    ax.set(xlim=(-2.45, 2.45), ylim=(-1.09, 1.09), aspect="equal")
    ax.set_axis_off()
    fig.text(.5, .015, "Node area: scaled betweenness · Line width: collaboration weight · Blue lines: focal links\n"
             "Radial layout: geometric distances carry no metric meaning.",
             ha="center", va="bottom", fontsize=8, color="#526478")
    plt.show()
    plt.close(fig)
