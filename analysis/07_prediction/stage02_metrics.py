"""Reuse compatible stage 02 node metrics only after matching the full weighted graph."""
import csv
import json
from pathlib import Path

import networkx as nx
import pandas as pd


def load_stage02(directory, graph_key):
    """Return the graph signature and compatible metrics, or None without a snapshot."""
    directory = Path(directory)
    required = ("manifest.json", "node_features.csv", "edges.csv")
    if not all((directory / name).is_file() for name in required):
        return None
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    params = manifest.get("parameters", {})
    if manifest.get("networkx") != nx.__version__:
        return None
    needed = ["graph", "node_id", "entity_id", "degree", "strength", "pagerank", "core_number",
              "clustering", "betweenness", "community_id", "hops_mean_distance", "hops_reachable_ratio"]
    nodes = pd.concat([part[part.graph.eq("coauthors_fractional")] for part in pd.read_csv(
        directory / "node_features.csv", usecols=needed, chunksize=100_000,
        dtype={"node_id": str, "entity_id": str})], ignore_index=True)
    if nodes.empty or nodes.entity_id.isna().any() or nodes.entity_id.duplicated().any():
        return None
    identities = dict(zip(nodes.node_id, nodes.entity_id, strict=True))
    graph = nx.Graph()
    graph.add_nodes_from(identities.values())
    with (directory / "edges.csv").open(encoding="utf-8", newline="") as stream:
        for edge in csv.DictReader(stream):
            if edge["graph"] == "coauthors_fractional":
                graph.add_edge(identities[edge["source_id"]], identities[edge["target_id"]],
                               weight=float(edge["weight"]))
    if not graph.number_of_edges():
        return None
    nodes = nodes.set_index("entity_id")
    columns = {"degree": "degree", "strength": "strength", "pagerank": "pagerank",
               "core_number": "core", "clustering": "clustering", "betweenness": "betweenness",
               "hops_mean_distance": "mean_hops", "hops_reachable_ratio": "reachable_share"}
    if not set(columns) <= set(nodes):
        return None
    metrics = nodes[list(columns)].rename(columns=columns)
    if metrics.drop(columns="mean_hops").isna().any().any():
        return None
    if params.get("seed") == 42 and params.get("baseline_resolution") == 1:
        metrics["community"] = nodes.community_id
    else:
        return None
    metrics.index.name = "person_id"
    return graph_key(graph), metrics
