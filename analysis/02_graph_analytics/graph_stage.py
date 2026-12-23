"""Calculate and commit one graph at a time."""

import json

import networkx as nx
import pandas as pd
from graph_cache import graph_keys, memo, write_rows
from graph_distances import distance_files
from graph_metrics import (
    category_assortativity,
    centralities,
    community_runs,
    components,
    group_edges,
    removal_experiment,
    structure,
    summaries,
)
from graph_teams import partnerships

GRAPH_TABLES = (
    "structure", "metrics", "edges", "components", "distances", "summaries", "community_runs",
    "community_assignments", "community_edges", "group_edges", "removal",
    "partnership_thresholds", "duets", "local_nodes", "local_edges",
    "induced_metrics", "category_assortativity", "graph_checks",
)


def complete_shard(shard, shared):
    if not (shard / "complete").is_file():
        return False
    if not all((shard / f"{name}.csv").is_file() for name in GRAPH_TABLES if name != "distances"):
        return False
    references = shard / "distances.json"
    if not references.is_file():
        return False
    for relative, _, _ in json.loads(references.read_text()):
        histogram = shared / relative
        if not histogram.is_file() or not histogram.with_name("node_features.csv").is_file():
            return False
    return True


def distance_references(graph, name, scope, cache):
    return [(str(path.relative_to(cache)), name, scope) for path in distance_files(graph, cache)]


def append(rows, records, **fields):
    rows.extend(fields | row for row in records)


def process_graph(name, graph, data, params, shard, brandes_cache, shared):
    (shard / "complete").unlink(missing_ok=True)
    results = {name: [] for name in GRAPH_TABLES if name not in {"edges", "distances"}}
    print(name, len(graph), graph.number_of_edges(), flush=True)
    assert nx.number_of_selfloops(graph) == 0
    metrics = centralities(graph, params, brandes_cache, shared)
    print("  structure and distributions", flush=True)
    assert metrics.node_id.is_unique and len(metrics) == len(graph)
    assert metrics.degree.sum() == 2 * graph.number_of_edges()
    if len(graph):
        assert abs(metrics.pagerank.sum() - 1) < 1e-6
    append(results["graph_checks"], [{"nodes": len(graph), "edges": graph.number_of_edges(),
                                       "degree_sum": int(metrics.degree.sum()),
                                       "selfloops": nx.number_of_selfloops(graph)}], graph=name)
    base = metrics.set_index("node_id").community_id.to_dict()
    append(results["structure"], [structure(graph) | category_assortativity(graph, data.groups)], graph=name, scope="all")
    write_rows(shard / "edges.csv",
               ((a, b, e["weight"], e.get("common_count"), name) for a, b, e in graph.edges(data=True)),
               ("source_id", "target_id", "weight", "common_count", "graph"))
    enriched = metrics.merge(pd.DataFrame([data.identity(n) for n in graph],
                            columns=["node_id", "entity_id", "labels", "name", "group"]), on="node_id")
    append(results["components"], [{"size": len(c)} for c in components(graph)], graph=name)
    refs = distance_references(graph, name, "all", shared)
    for scope in ("ITMO", "non_ITMO_flag", "unknown"):
        print(f"  induced scope={scope}", flush=True)
        subset = [n for n in graph if data.groups[n] == scope]
        inner = graph.subgraph(subset)
        append(results["structure"], [{k: v for k, v in structure(inner).items() if k not in graph.graph}], graph=name, scope=scope)
        topology, _ = graph_keys(inner)
        cl = memo(shared, topology, "clustering", lambda: nx.clustering(inner))  # noqa: B023
        append(results["induced_metrics"], [
            {"node_id": n, "degree": inner.degree(n), "strength": inner.degree(n, weight="weight"),
             "clustering": cl[n]} for n in inner
        ], graph=name, scope=scope)
        refs.extend(distance_references(inner, name, scope, shared))
    for scope, table in [("all", enriched)] + list(enriched.groupby("group")):
        for field in ("degree", "strength", "pagerank", "betweenness", "core_number", "clustering"):
            append(results["summaries"], [summaries(table[field])], graph=name, scope=scope,
                   metric=field, metric_scope="full_graph")
    append(results["community_edges"], group_edges(graph, base), graph=name)
    append(results["group_edges"], group_edges(graph, data.groups), graph=name)
    if name.startswith(("coauthors", "codevelopers")):
        for label, memberships in [("department", data.membership), ("organization", {
            person: {data.organization[d] for d in ds if d in data.organization}
            for person, ds in data.membership.items()
        })]:
            unique = {n: next(iter(memberships[n])) if len(memberships.get(n, set())) == 1 else "unknown" for n in graph}
            append(results["category_assortativity"], [category_assortativity(graph, unique)],
                   graph=name, category=label)
    if name in {"coauthors", "coauthors_fractional", "coauthors_small", "codevelopers",
                "repositories_authors", "repositories_developers", "departments"}:
        runs, assignments = community_runs(graph, params, base, shared)
        append(results["community_runs"], runs, graph=name)
        append(results["community_assignments"], assignments, graph=name)
    if name in {"coauthors", "codevelopers", "repositories_authors", "repositories_developers"}:
        append(results["removal"], removal_experiment(graph, metrics, params, shared / name), graph=name)
        if len(metrics):
            root = metrics.sort_values(["betweenness", "node_id"], ascending=[False, True]).iloc[0].node_id
            neighbors = sorted(graph[root], key=lambda n: (-graph[root][n]["weight"], n))
            local = graph.subgraph([root, *neighbors[:params["local_graph_limit"] - 1]])
            betweenness = metrics.set_index("node_id").betweenness
            append(results["local_nodes"], [
                {"node_id": n, "community_id": base[n], "betweenness": betweenness[n],
                 "center": n == root} for n in local
            ], graph=name)
            append(results["local_edges"], [
                {"source_id": a, "target_id": b, "weight": e["weight"]} for a, b, e in local.edges(data=True)
            ], graph=name)
    if not graph.is_directed() and name != "coauthors_fractional":
        append(results["partnership_thresholds"], partnerships(graph, params["stable_pair_thresholds"]), graph=name)
        append(results["duets"], [
            {"source_id": sorted(c)[0], "target_id": sorted(c)[1]} for c in components(graph) if len(c) == 2
        ], graph=name)
    for name, rows in results.items():
        if name == "metrics":
            enriched.assign(graph=shard.name, time_basis="snapshot").to_csv(shard / "metrics.csv", index=False)
        else:
            pd.DataFrame(rows).to_csv(shard / f"{name}.csv", index=False)
    (shard / "distances.json").write_text(json.dumps(refs), encoding="utf-8")
    (shard / "complete").touch()
    return metrics


