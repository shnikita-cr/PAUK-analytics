"""Presentation-ready figures for saved graph analytics results."""

from math import ceil, sqrt
from pathlib import Path
from textwrap import fill

import matplotlib.pyplot as plt
import networkx as nx
import numpy as np
import pandas as pd
import seaborn as sns
from figure_export import show_figures
from figure_style import BLUE, INK, apply_style, histogram
from graph_labels import compact_name
from graph_overview import community_colors
from matplotlib.collections import LineCollection
from scipy.optimize import linear_sum_assignment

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
    show_figures()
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
        show_figures()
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
    show_figures()
    plt.close(fig)


LOCAL_LABELS = {
    "coauthors": ("unique coauthors in the full graph", "shared publications"),
    "codevelopers": ("unique fellow developers in the full graph", "shared repositories"),
    "repositories_authors": ("repositories with shared authors in the full graph", "shared publication authors"),
    "repositories_developers": ("repositories with shared developers in the full graph", "shared developers"),
}


def local_graph(nodes, edges, name, seed, *, full_groups=None, full_edge_count=None):
    """Draw a spring-ordered grid with a direct label for every node."""
    rows = nodes[nodes.graph.eq(name)].copy()
    if rows.empty:
        return
    rows["node_id"] = rows.node_id.astype(str)
    rows = rows.set_index("node_id")
    centrality = pd.to_numeric(rows.betweenness, errors="coerce").fillna(0).clip(lower=0)
    groups = rows.community_id.astype(int)
    marked = rows.index[rows.center.eq(True)]
    root = marked[0] if len(marked) else centrality.idxmax()
    link_rows = edges[edges.graph.eq(name)] if not edges.empty else edges
    links = [(str(r.source_id), str(r.target_id), float(r.weight))
             for r in link_rows.itertuples(index=False)]
    if any(not np.isfinite(w) or w <= 0 for _, _, w in links):
        raise ValueError("Expected finite positive collaboration weights")
    graph = nx.Graph()
    graph.add_nodes_from(rows.index)
    graph.add_weighted_edges_from(links)
    spring = nx.spring_layout(graph, seed=seed, weight="weight", iterations=250)
    colors, _ = community_colors(groups if full_groups is None else full_groups)
    order = groups.value_counts().index.tolist()
    sizes = 52 + 120 * centrality / max(float(centrality.max()), 1e-15)
    person = name in {"coauthors", "codevelopers"}

    def node_label(node):
        value = rows.at[node, "name"] if "name" in rows else None
        label = compact_name(value, person)
        if list(colors.values()).count(colors[groups[node]]) > 1:
            label = f"G{groups[node]}: {label}"
        degree = int(rows.at[node, "degree"])
        weight = "n/a" if node == root else f"{graph[root][node]['weight']:.8g}"
        wrapped = fill(label.replace("_", "_ "), width=24).replace("_ ", "_")
        return f"{wrapped}\n({degree}, {weight})"

    # Rank the spring coordinates to prevent a few peripheral nodes from
    # compressing the dense core. Assign each node to its own grid cell.
    columns = min(6, max(1, ceil(sqrt(1.05 * len(rows)))))
    levels = ceil(len(rows) / columns)
    slots = np.array([
        (col + (columns - count) / 2, levels - 1 - row)
        for row in range(levels)
        for count in [min(columns, len(rows) - row * columns)]
        for col in range(count)
    ])
    slots[:, 1] += .07 * np.sin(1.7 * slots[:, 0] + 2.1 * slots[:, 1])
    points = np.array([spring[node] for node in rows.index])
    ranked = pd.DataFrame(points).rank(pct=True).to_numpy(copy=True)
    ranked *= [max(1, columns - 1), max(1, levels - 1)]
    cost = ((ranked[:, None, :] - slots[None, :, :]) ** 2).sum(axis=2)
    root_index = rows.index.get_loc(root)
    central_slot = np.argmin(((slots - [(columns - 1) / 2, (levels - 1) / 2]) ** 2).sum(axis=1))
    cost[root_index, :] = cost.max() * len(rows) + 1
    cost[root_index, central_slot] = 0
    indices, assigned = linear_sum_assignment(cost)
    positions = {rows.index[i]: slots[j] for i, j in zip(indices, assigned, strict=True)}
    labels = {node: node_label(node) for node in rows.index}
    max_lines = max(label.count("\n") + 1 for label in labels.values())

    # Use physical dimensions so label spacing stays constant across graphs.
    row_height = max(.87, .165 * max_lines + .43)
    width = max(7.5, 2.14 * columns + .30)
    height = max(3.45, levels * row_height + 1.75)
    node_count = f"{len(rows):,}" if full_groups is None else f"{len(rows):,} of {len(full_groups):,}"
    edge_count = f"{len(links):,}" if full_edge_count is None else f"{len(links):,} of {full_edge_count:,}"
    max_weight = max((w for _, _, w in links), default=1)
    focal_links = [(a, b, w) for a, b, w in links if root in (a, b)]
    views = [("Local subgraph", links, f"{edge_count} edges")]
    if len(links) > 2 * len(focal_links):
        views.insert(0, ("Direct links to focal node", focal_links,
                        f"{len(focal_links):,} direct edges · {len(links):,} edges in local subgraph"))
    for view_title, view_links, view_edge_count in views:
        fig = plt.figure(figsize=(width, height), layout="none")
        fig.set_layout_engine("none")
        ax = fig.add_axes((.025, 1.0 / height, .95, 1 - 1.72 / height))
        fig.suptitle(f"{graph_title(name)} | {view_title}", y=1 - .12 / height)
        fig.text(.5, 1 - .45 / height, f"{node_count} nodes · {view_edge_count}",
                 ha="center", va="top", fontsize=10)
        ax.add_collection(LineCollection(
            [(positions[a], positions[b]) for a, b, _ in view_links],
            linewidths=[.65 + .65 * np.sqrt(w / max_weight) for _, _, w in view_links],
            colors="#77828e", alpha=1, zorder=1,
        ))
        for node, (x, y) in positions.items():
            ax.scatter(x, y, s=max(110, sizes[node]) if node == root else sizes[node],
                       color=colors[groups[node]], edgecolors="#17212b" if node == root else "white",
                       linewidths=2.2 if node == root else .8, zorder=3)
            ax.annotate(labels[node], (x, y), xytext=(0, -12), textcoords="offset points",
                        ha="center", va="top", fontsize=9, color=INK, linespacing=1.15,
                        fontweight="semibold" if node == root else "normal", zorder=4,
                        bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.3})
        if len(order) <= 8:
            handles = [plt.Line2D([], [], marker="o", linestyle="none", color=colors[g],
                                  label=f"Group {g} ({int((groups == g).sum())} nodes)") for g in order]
            handles.append(plt.Line2D([], [], marker="o", linestyle="none", markerfacecolor="white",
                                     markeredgecolor="#17212b", markeredgewidth=2, label="Focal node"))
            fig.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5, .48 / height),
                       ncol=min(5, len(handles)), fontsize=8.5)
        else:
            fig.text(.5, .64 / height, "G-number identifies groups sharing gray. Dark outline marks the focal node.",
                     ha="center", fontsize=9)
        ax.set(xlim=(-.5, columns - .5), ylim=(-.78, levels - .75))
        ax.set_axis_off()
        degree_label, weight_label = LOCAL_LABELS[name]
        fig.text(.5, .13 / height, f"Name ({degree_label}, {weight_label} with focal node) · n/a: no self-edge\n"
                 f"Node area: scaled betweenness · Edge width: number of {weight_label} · Spring-ordered grid",
                 ha="center", va="bottom", fontsize=9, color=INK)
        show_figures()
        plt.close(fig)

