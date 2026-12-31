"""Structural metrics, communities and controlled graph perturbations."""

from __future__ import annotations

import hashlib
import json
import os
import random
import warnings
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from itertools import islice
from multiprocessing import get_context
from pathlib import Path
from time import perf_counter

import networkx as nx
import numpy as np
import pandas as pd
from graph_cache import graph_keys, memo
from graph_distances import distances as distances
from scipy.sparse import csr_array
from scipy.sparse.csgraph import connected_components
from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score


def components(graph):
    return list(nx.weakly_connected_components(graph) if graph.is_directed() else nx.connected_components(graph))


def structure(graph):
    n, e = len(graph), graph.number_of_edges()
    parts = components(graph)
    largest = max(map(len, parts), default=0)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        assort = nx.degree_pearson_correlation_coefficient(graph) if e > 1 else nx.degree_assortativity_coefficient(graph) if e else None
    return {
        "nodes": n, "edges": e, "density": nx.density(graph),
        "isolates": nx.number_of_isolates(graph), "components": len(parts),
        "largest_component": largest, "largest_component_share_pct": 100 * largest / n if n else None,
        "strong_components": nx.number_strongly_connected_components(graph) if graph.is_directed() else None,
        "weight_sum": graph.size(weight="weight"), "degree_assortativity": assort,
    } | graph.graph


def progress(label, done, total, started):
    print(f"  {label}: {done}/{total} ({perf_counter() - started:.1f}s)", flush=True)


_worker_graph = None
_worker_nodes = None


def _init_brandes(graph, nodes):
    global _worker_graph, _worker_nodes
    _worker_graph, _worker_nodes = graph, nodes


def _brandes_batch(batch):
    active = [node for node in batch if _worker_graph.degree(node)]
    if not active:
        return np.zeros(len(_worker_nodes), dtype=np.float64)
    partial = nx.betweenness_centrality_subset(
        _worker_graph, sources=active, targets=_worker_nodes, normalized=True, weight="distance"
    )
    return np.fromiter((partial[n] for n in _worker_nodes), dtype=np.float64, count=len(_worker_nodes))


def cpu_workers():
    """Pick the parallel worker count from the machine instead of a fixed number."""
    return os.cpu_count() or 1


def exact_betweenness(graph, cache_dir=None, workers=1):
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
    if offset == len(nodes):
        return scores
    if workers < 1:
        raise ValueError("betweenness_workers must be positive")
    workers = min(workers, (len(nodes) - offset + 31) // 32)
    if not graph.number_of_edges():
        return scores
    # Preserve node/adjacency order and distance values for compatibility with
    # the existing checkpoint and NetworkX floating-point tie handling.
    batches = (nodes[start:start + 32] for start in range(offset, len(nodes), 32))
    accumulated = np.array(list(scores.values()), dtype=np.float64)

    def commit(batch, partial):
        nonlocal offset
        accumulated[:] += partial
        offset += len(batch)
        if checkpoint is not None:
            temporary = checkpoint.with_suffix(".tmp")
            temporary.write_text(json.dumps({"offset": offset, "scores": accumulated.tolist()}))
            temporary.replace(checkpoint)
        progress("betweenness", offset, len(nodes), started)

    if workers == 1:
        _init_brandes(graph, nodes)
        try:
            for batch in batches:
                commit(batch, _brandes_batch(batch))
        finally:
            _init_brandes(None, None)
    else:
        print(f"  betweenness workers={workers}", flush=True)
        # Bounded submission prevents unbounded buffering of partial arrays.
        # Commit in source order so existing prefix checkpoints remain valid.
        with ProcessPoolExecutor(max_workers=workers, mp_context=get_context("spawn"),
                                 initializer=_init_brandes, initargs=(graph, nodes)) as pool:
            while window := list(islice(batches, workers * 2)):
                for batch, partial in zip(window, pool.map(_brandes_batch, window), strict=True):
                    commit(batch, partial)
    scores = dict(zip(nodes, accumulated.tolist(), strict=True))
    return scores


def partition(graph, resolution, seed):
    if not graph.number_of_edges():
        return [{n} for n in sorted(graph)]
    return nx.community.louvain_communities(graph, weight="weight", resolution=resolution, seed=seed)


def membership(parts):
    return {node: i for i, part in enumerate(sorted(parts, key=lambda s: (-len(s), min(s)))) for node in part}


def centralities(graph, params, cache_dir=None, operation_cache=None):
    n = len(graph)
    if not n:
        return pd.DataFrame(columns=["node_id", "degree", "strength", "pagerank", "betweenness", "core_number",
                                     "clustering", "community_id", "neighbor_communities", "component_id", "betweenness_samples"])
    # NetworkX betweenness uses a named distance attribute.
    for _, _, edge in graph.edges(data=True):
        edge["distance"] = 1 / edge["weight"]
    between = exact_betweenness(graph, cache_dir, params.get("betweenness_workers") or cpu_workers())
    topology, weighted = graph_keys(graph)
    pr = memo(operation_cache, weighted, "pagerank", lambda: nx.pagerank(graph, weight="weight", max_iter=500))
    core = memo(operation_cache, topology, "core_number", lambda: nx.core_number(graph))
    clustering = memo(operation_cache, topology, "clustering", lambda: nx.clustering(graph))
    communities = cached_membership(graph, params["baseline_resolution"], params["seed"], operation_cache, weighted)
    component_id = memo(operation_cache, topology, "components", lambda: membership(components(graph)))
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


def cached_membership(graph, resolution, seed, cache_dir, weighted):
    return memo(cache_dir, weighted, f"louvain-{seed}-{resolution}",
                lambda: membership(partition(graph, resolution, seed)))


def community_runs(graph, params, baseline, cache_dir=None):
    if not len(graph):
        return [], []
    nodes = sorted(graph)
    rows, assignments = [], []
    _, weighted = graph_keys(graph)
    for seed in params["community_seeds"]:
        for resolution in params["community_resolutions"]:
            print(f"  Louvain seed={seed} resolution={resolution}", flush=True)
            labels = cached_membership(graph, resolution, seed, cache_dir, weighted)
            groups = {}
            for node, group in labels.items():
                groups.setdefault(group, set()).add(node)
            parts = list(groups.values())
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


def removal_experiment(graph, metrics, params, cache_dir=None):
    rows = []
    rng = random.Random(params["seed"])
    base = max(map(len, components(graph)), default=0)
    if not len(graph):
        return rows
    nodes = sorted(graph)
    edges = sorted(graph.edges())
    node_index = {node: i for i, node in enumerate(nodes)}
    edge_index = {edge: i for i, edge in enumerate(edges)}
    endpoints = np.array([(node_index[a], node_index[b]) for a, b in edges], dtype=np.int32).reshape(-1, 2)
    _, weighted = graph_keys(graph)
    for kind, objects in [("node", nodes), ("edge", edges)]:
        if not objects:
            continue
        count = min(len(objects), max(1, round(len(objects) * params["removal_fraction"])))
        if kind == "node":
            ranked = metrics.sort_values(["betweenness", "node_id"], ascending=[False, True]).node_id.tolist()
        else:
            labels = metrics.set_index("node_id").community_id
            ranked = sorted(objects, key=lambda e: (labels[e[0]] == labels[e[1]], -graph.edges[e]["weight"], e))
        for method, run, removed in [("targeted", 0, ranked[:count])] + [
            ("random", i, rng.sample(objects, count)) for i in range(params["removal_repeats"])
        ]:
            def calculate(kind=kind, removed=removed, method=method, run=run, count=count):
                active = np.ones(len(nodes), dtype=bool)
                keep = np.ones(len(edges), dtype=bool)
                if kind == "node":
                    active[[node_index[n] for n in removed]] = False
                    keep = active[endpoints[:, 0]] & active[endpoints[:, 1]]
                else:
                    keep[[edge_index[e] for e in removed]] = False
                selected = endpoints[keep]
                matrix = csr_array((np.ones(len(selected), dtype=np.int8), (selected[:, 0], selected[:, 1])),
                                   shape=(len(nodes), len(nodes)))
                _, labels = connected_components(matrix, directed=graph.is_directed(), connection="weak")
                largest = int(np.bincount(labels[active]).max()) if active.any() else 0
                return {"kind": kind, "method": method, "run": run, "removed": count,
                        "largest_before": base, "largest_after": largest, "largest_loss": base - largest}

            selection = hashlib.sha256(repr((kind, method, run, removed)).encode()).hexdigest()
            rows.append(memo(cache_dir, weighted, f"removal-{selection}", calculate))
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
