"""Full-network views with a deterministic layout of Louvain communities."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from figure_export import show_figures
from figure_style import INK
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

GROUP_PALETTE = ("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9", "#222222", "#F0E442")
OTHER_COLOR = "#8a919b"


def community_colors(groups: pd.Series) -> tuple[dict[int, str], list[int]]:
    counts = groups.value_counts()
    order = sorted(counts.index, key=lambda group: (-counts[group], group))
    colors = {
        group: GROUP_PALETTE[i] if i < len(GROUP_PALETTE) else OTHER_COLOR
        for i, group in enumerate(order)
    }
    return colors, order


def community_positions(groups: pd.Series, order: list[int]) -> np.ndarray:
    """Allocate area in proportion to group size and spread its nodes within that area."""
    members = groups.groupby(groups, sort=False).indices
    counts = np.array([len(members[group]) for group in order])
    positions = np.empty((len(groups), 2), dtype=float)

    def place(start: int, stop: int, x: float, y: float, w: float, h: float) -> None:
        if stop - start == 1:
            indices = members[order[start]]
            n = len(indices)
            columns = min(n, max(1, int(np.ceil(np.sqrt(n * w * 9 / (h * 5.5))))))
            rows = int(np.ceil(n / columns))
            row, col = np.divmod(np.arange(n), columns)
            positions[indices, 0] = x + w * (.06 + .88 * (col + .5) / columns)
            positions[indices, 1] = y + h * (.06 + .88 * (row + .5) / rows)
            return
        cumulative = counts[start:stop].cumsum()
        split = min(stop - start - 1, np.searchsorted(cumulative, cumulative[-1] / 2) + 1)
        fraction = cumulative[split - 1] / cumulative[-1]
        if w * 9 >= h * 5.5:
            place(start, start + split, x, y, w * fraction, h)
            place(start + split, stop, x + w * fraction, y, w * (1 - fraction), h)
        else:
            place(start, start + split, x, y, w, h * fraction)
            place(start + split, stop, x, y + h * fraction, w, h * (1 - fraction))

    if len(order):
        place(0, len(order), 0, 0, 1, 1)
    return positions


def edge_image(directory: Path, name: str, node_index: pd.Index, positions: np.ndarray) -> tuple[np.ndarray, int]:
    """Rasterize every edge in bounded batches, without retaining millions of paths."""
    figure = Figure(figsize=(9, 5.5), dpi=300, facecolor="none", layout="none")
    canvas = FigureCanvasAgg(figure)
    ax = figure.add_axes((0, 0, 1, 1), xlim=(0, 1), ylim=(0, 1), facecolor="none")
    ax.set_axis_off()
    canvas.draw()

    count = 0
    dense = len(positions) > 2000
    for chunk in pd.read_csv(
        directory / "edges.csv", usecols=["graph", "source_id", "target_id"],
        dtype={"source_id": str, "target_id": str}, chunksize=50_000,
    ):
        part = chunk.loc[chunk.graph.eq(name)]
        if part.empty:
            continue
        source = node_index.get_indexer(part.source_id)
        target = node_index.get_indexer(part.target_id)
        if (source < 0).any() or (target < 0).any():
            raise ValueError(f"{name}: edge endpoint missing from metrics")
        segments = positions[np.column_stack((source, target))]
        lines = LineCollection(segments, colors="#77828e", alpha=1,
                               linewidths=.55 if dense else .75)
        ax.add_collection(lines, autolim=False)
        ax.draw_artist(lines)
        lines.remove()
        count += len(part)
    return np.asarray(canvas.buffer_rgba()).copy(), count


def full_graph(directory: Path, metrics: pd.DataFrame, name: str, title: str) -> int:
    """Show every node and edge; return the edge count for the local-view caption."""
    rows = metrics.loc[metrics.graph.eq(name)].sort_values("node_id").reset_index(drop=True)
    if rows.empty:
        return 0
    index = pd.Index(rows.node_id.astype(str))
    if not index.is_unique:
        raise ValueError(f"{name}: duplicate node IDs in metrics")
    groups = rows.community_id.astype(int)
    colors, order = community_colors(groups)
    positions = community_positions(groups, order)
    image, edge_count = edge_image(directory, name, index, positions)

    fig = plt.figure(figsize=(11, 6.5), layout="none")
    fig.set_layout_engine("none")
    ax = fig.add_axes((.035, .12, .72, .70))
    fig.suptitle(f"{title} | Full network", y=.97)
    fig.text(.5, .90, f"{len(rows):,} nodes · {edge_count:,} edges · {len(order):,} Louvain groups",
             ha="center", va="top", fontsize=11)
    ax.imshow(image, extent=(0, 1, 0, 1), aspect="auto", interpolation="nearest")
    ax.scatter(positions[:, 0], positions[:, 1], c=groups.map(colors),
               s=np.clip(42000 / len(rows), 1.8, 24), linewidths=.18, edgecolors="#354052",
               rasterized=len(rows) > 2000, zorder=2)
    ax.set(xlim=(0, 1), ylim=(0, 1))
    ax.set_axis_off()

    counts = groups.value_counts()
    for group in order[:len(GROUP_PALETTE)]:
        points = positions[groups.eq(group)]
        span = points.max(axis=0) - points.min(axis=0)
        if span[0] < .085 or span[1] < .065:
            continue
        center = points.mean(axis=0)
        ax.text(center[0], center[1], f"Group {group}\n{counts[group]:,} nodes",
                ha="center", va="center", fontsize=8.5, color=INK, zorder=4,
                bbox={"facecolor": "white", "edgecolor": colors[group], "boxstyle": "round,pad=.25", "linewidth": 1.2})
    handles = [
        Line2D([], [], marker="o", color=colors[group], linestyle="none", markersize=6,
               label=f"Group {group} · {counts[group]:,} nodes")
        for group in order[:len(GROUP_PALETTE)]
    ]
    tail = order[len(GROUP_PALETTE):]
    if tail:
        handles.append(Line2D([], [], marker="o", color=OTHER_COLOR, linestyle="none", markersize=6,
                              label=f"Other {len(tail):,} groups\n{counts.loc[tail].sum():,} nodes"))
    fig.legend(handles=handles, title="Louvain groups", loc="center left",
               bbox_to_anchor=(.77, .49), labelspacing=.9, fontsize=8.5)
    note = "Each point represents a node. All edges appear."
    if tail:
        note += " Gray points identify smaller groups."
    fig.text(.035, .035, note + "\n"
             "Group area follows membership count. Positions and distances carry no path-length meaning.",
             fontsize=8.5, color=INK, va="bottom")
    show_figures()
    plt.close(fig)
    return edge_count
