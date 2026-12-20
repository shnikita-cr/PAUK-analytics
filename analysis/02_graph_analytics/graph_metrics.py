"""Structural metrics, communities and controlled graph perturbations."""

from __future__ import annotations

import random
import warnings
from collections import Counter

import networkx as nx
import pandas as pd
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score


def components(graph):
    return list(nx.weakly_connected_components(graph) if graph.is_directed() else nx.connected_components(graph))


def structure(graph):
    n, e = len(graph), graph.number_of_edges()
    parts = components(graph)
    largest = max(map(len, parts), default=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        assort = nx.degree_assortativity_coefficient(graph) if e else None
    return {
        "nodes": n, "edges": e, "density": nx.density(graph),
        "isolates": nx.number_of_isolates(graph), "components": len(parts),
        "largest_component": largest, "largest_component_share_pct": 100 * largest / n if n else None,
        "strong_components": nx.number_strongly_connected_components(graph) if graph.is_directed() else None,
        "weight_sum": graph.size(weight="weight"), "degree_assortativity": assort,
    } | graph.graph


def distances(graph, params):
    """Reachable ordered pairs from reproducibly sampled sources."""
    count = min(len(graph), params["distance_sources"])
    sources = random.Random(params["seed"]).sample(sorted(graph), count)
    lengths = Counter()
    weighted = Counter()
    reachable = 0
    for source in sources:
        d = nx.single_source_shortest_path_length(graph, source)
        lengths.update(v for k, v in d.items() if k != source)
        reachable += len(d) - 1
        dd = nx.single_source_dijkstra_path_length(graph, source, weight=lambda a, b, e: 1 / e["weight"])
        weighted.update(round(v, 8) for k, v in dd.items() if k != source)
    return [
        {"distance_type": kind, "distance": d, "pairs": n, "sources": count,
         "reachable_pairs": reachable, "possible_pairs": count * max(len(graph) - 1, 0)}
        for kind, counts in [("hops", lengths), ("inverse_weight", weighted)] for d, n in sorted(counts.items())
    ]


def partition(graph, resolution, seed):
    if not graph.number_of_edges():
        return [{n} for n in sorted(graph)]
    return nx.community.louvain_communities(graph, weight="weight", resolution=resolution, seed=seed)


def membership(parts):
    return {node: i for i, part in enumerate(sorted(parts, key=lambda s: (-len(s), min(s)))) for node in part}


def centralities(graph, params):
    n = len(graph)
    if not n:
        return pd.DataFrame(columns=["node_id", "degree", "strength", "pagerank", "betweenness", "core_number",
                                     "clustering", "community_id", "neighbor_communities", "component_id", "betweenness_samples"])
    # NetworkX betweenness uses a named distance attribute.
    nx.set_edge_attributes(graph, {(a, b): 1 / e["weight"] for a, b, e in graph.edges(data=True)}, "distance")
    k = min(n, params["betweenness_sample"]) if n > params["exact_betweenness_limit"] else None
    between = nx.betweenness_centrality(graph, k=k, weight="distance", seed=params["seed"])
    pr = nx.pagerank(graph, weight="weight", max_iter=500)
    core = nx.core_number(graph)
    clustering = nx.clustering(graph)
    communities = membership(partition(graph, params["baseline_resolution"], params["seed"]))
    component_id = membership(components(graph))
    rows = []
    for node in sorted(graph):
        neighbors = set(graph[node])
        if graph.is_directed():
            neighbors.update(graph.predecessors(node))
        rows.append({
            "node_id": node, "degree": graph.degree(node), "strength": graph.degree(node, weight="weight"),
            "pagerank": pr[node], "betweenness": between[node], "core_number": core[node],
            "clustering": clustering[node], "community_id": communities[node],
            "component_id": component_id[node],
            "neighbor_communities": len({communities[x] for x in neighbors} - {communities[node]}),
            "betweenness_samples": k or n,
        })
    return pd.DataFrame(rows)


def community_runs(graph, params, baseline):
    if not len(graph):
        return [], []
    nodes = sorted(graph)
    rows, assignments = [], []
    for seed in params["community_seeds"]:
        for resolution in params["community_resolutions"]:
            parts = partition(graph, resolution, seed)
            labels = membership(parts)
            a, b = [baseline[n] for n in nodes], [labels[n] for n in nodes]
            q = nx.community.modularity(graph, parts, weight="weight", resolution=resolution) if graph.number_of_edges() else None
            rows.append({"seed": seed, "resolution": resolution, "modularity": q, "communities": len(parts),
                         "ARI": adjusted_rand_score(a, b), "NMI": normalized_mutual_info_score(a, b)})
            assignments.extend({"seed": seed, "resolution": resolution, "node_id": n, "community_id": labels[n]} for n in nodes)
    return rows, assignments


def group_edges(graph, mapping):
    totals = Counter()
    for a, b, edge in graph.edges(data=True):
        pair = (mapping[a], mapping[b])
        if not graph.is_directed():
            pair = tuple(sorted(pair))
        totals[pair] += edge["weight"]
    return [{"source_group": a, "target_group": b, "weight": w} for (a, b), w in sorted(totals.items())]


def category_assortativity(graph, groups):
    known = graph.subgraph([n for n in graph if groups[n] != "unknown"]).copy()
    nx.set_node_attributes(known, groups, "group")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        value = nx.attribute_assortativity_coefficient(known, "group") if known.number_of_edges() else None
    return {"known_nodes": len(known), "known_edges": known.number_of_edges(), "group_assortativity": value}


def removal_experiment(graph, metrics, params):
    rows = []
    rng = random.Random(params["seed"])
    base = structure(graph)["largest_component"]
    if not len(graph):
        return rows
    for kind, objects in [("node", sorted(graph)), ("edge", sorted(graph.edges()))]:
        if not objects:
            continue
        count = min(len(objects), max(1, round(len(objects) * params["removal_fraction"])))
        if kind == "node":
            ranked = metrics.sort_values(["betweenness", "node_id"], ascending=[False, True]).node_id.tolist()
        else:
            # Remove cross-community edges first, then strongest edges.
            labels = metrics.set_index("node_id").community_id
            ranked = sorted(objects, key=lambda e: (labels[e[0]] == labels[e[1]], -graph.edges[e]["weight"], e))
        for method, run, removed in [("targeted", 0, ranked[:count])] + [
            ("random", i, rng.sample(objects, count)) for i in range(params["removal_repeats"])
        ]:
            reduced = graph.copy()
            if kind == "node":
                reduced.remove_nodes_from(removed)
            else:
                reduced.remove_edges_from(removed)
            largest = max(map(len, components(reduced)), default=0)
            rows.append({"kind": kind, "method": method, "run": run, "removed": count,
                         "largest_before": base, "largest_after": largest,
                         "largest_loss": base - largest})
    return rows


def approximation_check(graph, params):
    if len(graph) <= params["exact_betweenness_limit"]:
        return None
    largest = max(components(graph), key=len)
    root = min(largest)
    order = list(nx.bfs_tree(graph.to_undirected(), root))
    sample = graph.subgraph(order[:params["exact_betweenness_limit"]]).copy()
    exact = nx.betweenness_centrality(sample, weight="distance")
    k = min(len(sample), params["betweenness_sample"])
    approx = nx.betweenness_centrality(sample, k=k, weight="distance", seed=params["seed"])
    a, b = pd.Series(exact), pd.Series(approx)
    return {"nodes": len(sample), "sources": k, "MAE": (a - b).abs().mean(), "spearman": a.corr(b, method="spearman")}


def summaries(values):
    x = pd.to_numeric(pd.Series(values), errors="coerce")
    v = x.dropna()
    q = v.quantile([.25, .5, .75, .9, .95])
    low, high = q[.25] - 1.5 * (q[.75] - q[.25]), q[.75] + 1.5 * (q[.75] - q[.25])
    trimmed = v[v.between(low, high)]
    return {"N": len(x), "missing": int(x.isna().sum()), "zeros": int(v.eq(0).sum()),
            "zero_share_pct": 100 * v.eq(0).mean(), "mean": v.mean(), "median": q[.5], "p25": q[.25],
            "p75": q[.75], "p90": q[.9], "p95": q[.95], "max": v.max(),
            "iqr_lower": low, "iqr_upper": high, "excluded": len(v) - len(trimmed),
            "excluded_share_pct": 100 * (len(v) - len(trimmed)) / len(v) if len(v) else None,
            "trimmed_mean": trimmed.mean(), "trimmed_median": trimmed.median()}
