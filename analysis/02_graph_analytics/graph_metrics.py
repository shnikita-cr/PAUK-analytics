"""Structural metrics, communities and controlled graph perturbations."""

from __future__ import annotations

import hashlib
import json
import random
import warnings
from collections import Counter
from pathlib import Path
from time import perf_counter

import networkx as nx
import numpy as np
import pandas as pd
from scipy.sparse.csgraph import shortest_path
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


def progress(label, done, total, started):
    print(f"  {label}: {done}/{total} ({perf_counter() - started:.1f}s)", flush=True)


def distances(graph, params):
    """All reachable ordered pairs; bounded-memory sparse shortest paths."""
    count = len(graph)
    if not count:
        return []
    nodes = list(graph)
    matrix = nx.to_scipy_sparse_array(graph, nodelist=nodes, weight="weight", format="csr", dtype=float)
    matrix.data = 1 / matrix.data
    # scipy csgraph requires 32-bit sparse indices on some versions.
    matrix.indices = matrix.indices.astype(np.int32)
    matrix.indptr = matrix.indptr.astype(np.int32)
    rows = []
    for kind in ("hops", "inverse_weight"):
        counts = Counter()
        reachable = 0
        started = perf_counter()
        for start in range(0, count, 32):
            indices = np.arange(start, min(start + 32, count))
            values = shortest_path(matrix, method="D", directed=graph.is_directed(),
                                   indices=indices, unweighted=kind == "hops")
            values[np.arange(len(indices)), indices] = np.inf
            finite = values[np.isfinite(values)]
            reachable += len(finite)
            # Preserve the existing 8-decimal histogram convention.
            unique, frequencies = np.unique(np.round(finite, 8), return_counts=True)
            counts.update(dict(zip(unique.tolist(), frequencies.tolist(), strict=False)))
            progress(f"distances/{kind}", int(indices[-1]) + 1, count, started)
        rows.extend({"distance_type": kind, "distance": d, "pairs": n, "sources": count,
                     "reachable_pairs": reachable, "possible_pairs": count * (count - 1)}
                    for d, n in sorted(counts.items()))
    return rows


def exact_betweenness(graph, cache_dir=None):
    """Exact Brandes accumulation over disjoint batches of all sources."""
    nodes = list(graph)
    scores = dict.fromkeys(nodes, 0.0)
    started = perf_counter()
    offset = 0
    checkpoint = None
    if cache_dir is not None:
        digest = hashlib.sha256()
        digest.update(repr((nx.__version__, graph.is_directed(), nodes)).encode())
        for a, b, edge in graph.edges(data=True):
            digest.update(repr((a, b, edge["distance"])).encode())
        checkpoint = Path(cache_dir) / f"betweenness-{digest.hexdigest()}.json"
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
        if checkpoint.exists():
            state = json.loads(checkpoint.read_text())
            offset = state["offset"]
            scores = dict(zip(nodes, state["scores"], strict=True))
            progress("betweenness cached", offset, len(nodes), started)
    for start in range(offset, len(nodes), 32):
        batch = nodes[start:start + 32]
        partial = nx.betweenness_centrality_subset(
            graph, sources=batch, targets=nodes, normalized=True, weight="distance"
        )
        for node, value in partial.items():
            scores[node] += value
        if checkpoint is not None:
            temporary = checkpoint.with_suffix(".tmp")
            temporary.write_text(json.dumps({"offset": start + len(batch), "scores": list(scores.values())}))
            temporary.replace(checkpoint)
        progress("betweenness", start + len(batch), len(nodes), started)
    return scores


def partition(graph, resolution, seed):
    if not graph.number_of_edges():
        return [{n} for n in sorted(graph)]
    return nx.community.louvain_communities(graph, weight="weight", resolution=resolution, seed=seed)


def membership(parts):
    return {node: i for i, part in enumerate(sorted(parts, key=lambda s: (-len(s), min(s)))) for node in part}


def centralities(graph, params, cache_dir=None):
    n = len(graph)
    if not n:
        return pd.DataFrame(columns=["node_id", "degree", "strength", "pagerank", "betweenness", "core_number",
                                     "clustering", "community_id", "neighbor_communities", "component_id", "betweenness_samples"])
    # NetworkX betweenness uses a named distance attribute.
    nx.set_edge_attributes(graph, {(a, b): 1 / e["weight"] for a, b, e in graph.edges(data=True)}, "distance")
    between = exact_betweenness(graph, cache_dir)
    print("  pagerank", flush=True)
    pr = nx.pagerank(graph, weight="weight", max_iter=500)
    print("  core number", flush=True)
    core = nx.core_number(graph)
    print("  clustering", flush=True)
    clustering = nx.clustering(graph)
    print("  baseline Louvain", flush=True)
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
            "betweenness_samples": n,
        })
    return pd.DataFrame(rows)


def community_runs(graph, params, baseline):
    if not len(graph):
        return [], []
    nodes = sorted(graph)
    rows, assignments = [], []
    for seed in params["community_seeds"]:
        for resolution in params["community_resolutions"]:
            print(f"  Louvain seed={seed} resolution={resolution}", flush=True)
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
            print(f"  removal {kind}/{method}/{run}", flush=True)
            reduced = nx.restricted_view(graph, removed if kind == "node" else [],
                                         removed if kind == "edge" else [])
            largest = max(map(len, components(reduced)), default=0)
            rows.append({"kind": kind, "method": method, "run": run, "removed": count,
                         "largest_before": base, "largest_after": largest,
                         "largest_loss": base - largest})
    return rows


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
