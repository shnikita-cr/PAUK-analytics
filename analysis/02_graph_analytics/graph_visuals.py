"""Figures for the saved structural results."""

from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import pandas as pd
import seaborn as sns


def read_table(directory: Path, name: str):
    try:
        return pd.read_csv(directory / f"{name}.csv", dtype={"node_id": str, "source_id": str, "target_id": str})
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def distribution(values, label, unit="Nodes"):
    values = pd.to_numeric(values, errors="coerce").dropna()
    if values.empty:
        return
    cap = values.quantile(.95)
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.4), layout="constrained")
    for ax, data, title in [(axes[0], values, "Full sample"), (axes[1], values[values <= cap], f"P95 limit: {cap:.3g}")]:
        counts, _, bars = ax.hist(data, bins=25, color="#1f77b4")
        ax.bar_label(bars, labels=[str(int(n)) if n else "" for n in counts], padding=2, fontsize=7)
        ax.set_ylim(0, max(counts) * 1.18 + 1)
        ax.set(title=f"{title}, N={len(data)}", xlabel=label, ylabel=unit)
    plt.show()
    plt.close(fig)


def distance_plot(table, name):
    if table.empty:
        return
    part = table[(table.graph == name) & (table.scope == "all")]
    for kind, group in part.groupby("distance_type"):
        group = group.sort_values("distance")
        fig, ax = plt.subplots(figsize=(8, 3), layout="constrained")
        ax.plot(group.distance, 100 * group.pairs.cumsum() / group.pairs.sum(), color="#1f77b4")
        ax.set(xlabel=kind, ylabel="Share of reachable ordered pairs (%)", ylim=(0, 100), title=f"{name}: {kind}")
        plt.show()
        plt.close(fig)


def heatmap(table, title, xlabel, ylabel):
    if table.empty:
        return
    fig, ax = plt.subplots(figsize=(max(7, min(20, table.shape[1] * .75)),
                                   max(4, min(20, table.shape[0] * .38))), layout="constrained")
    sns.heatmap(table, cmap="Blues", annot=table.size <= 250, fmt=".2g", ax=ax)
    ax.set(title=title, xlabel=xlabel, ylabel=ylabel)
    plt.show()
    plt.close(fig)


def local_graph(nodes, edges, name, seed):
    if nodes.empty:
        return
    nodes = nodes[nodes.graph.eq(name)]
    if nodes.empty:
        return
    graph = nx.Graph()
    graph.add_nodes_from(nodes.node_id)
    if not edges.empty:
        for row in edges[edges.graph.eq(name)].itertuples(index=False):
            graph.add_edge(row.source_id, row.target_id, weight=row.weight)
    rows = nodes.set_index("node_id")
    centrality = rows.loc[list(graph), "betweenness"]
    size = 80 + 1000 * centrality / max(float(centrality.max()), 1e-12)
    labels = rows.loc[list(graph), "community_id"]
    fig, ax = plt.subplots(figsize=(10, 7), layout="constrained")
    positions = nx.spring_layout(graph, seed=seed, weight="weight")
    nx.draw_networkx_edges(graph, positions, alpha=.3, ax=ax)
    for community in sorted(labels.unique()):
        members = labels[labels.eq(community)].index.tolist()
        nx.draw_networkx_nodes(graph, positions, nodelist=members, node_size=size.loc[members].tolist(),
                               node_color=[plt.cm.tab20(int(community) % 20)], label=f"Community {community}", ax=ax)
    ax.legend(loc="upper right", fontsize=7)
    ax.set_title(f"{name}: highest betweenness node and strongest neighbors; size = betweenness")
    ax.set_axis_off()
    plt.show()
    plt.close(fig)
