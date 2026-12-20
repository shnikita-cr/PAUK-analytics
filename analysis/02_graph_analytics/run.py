"""Compute stage 02 from saved local query results."""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

import networkx as nx
import pandas as pd
from graph_data import collaboration_graph, load_capture
from graph_metrics import (
    category_assortativity,
    centralities,
    community_runs,
    components,
    distances,
    group_edges,
    removal_experiment,
    structure,
    summaries,
)
from graph_teams import author_roles, partnerships, repository_teams

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE.parent / "01_descriptive_analytics"))
from department_topics import department_topics  # noqa: E402

from config import NEO4J, ROOT, stage_data  # noqa: E402
from neo4j_client import snapshot_directory  # noqa: E402


def output_directory():
    return stage_data("02_graph_analytics") / snapshot_directory().relative_to(NEO4J)


def append(rows, records, **fields):
    rows.extend(fields | row for row in records)


def main():
    snapshot = snapshot_directory()
    out = output_directory()
    out.mkdir(parents=True, exist_ok=True)
    params = json.loads((HERE / "network_parameters.json").read_text())
    data = load_capture(snapshot, ROOT / "analysis" / "itmo_github_orgs.json")
    print("Building networks", flush=True)
    networks = data.networks(params)
    results = {name: [] for name in (
        "structure", "metrics", "edges", "components", "distances", "summaries", "community_runs",
        "community_assignments", "community_edges", "group_edges", "removal",
        "partnership_thresholds", "duets", "consortium_sizes", "local_nodes", "local_edges",
        "induced_metrics", "category_assortativity", "cross_graph_communities", "graph_checks",
    )}

    def save(name, rows):
        table = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
        table.to_csv(out / f"{name}.csv", index=False)

    save("entities", [data.identity(n) for n in sorted(data.nodes)])
    save("input_coverage", [
        {"object": "publication_authors", "total": len(data.by_label["Publication"]), "linked": len(data.authors)},
        {"object": "publication_departments", "total": len(data.by_label["Publication"]), "linked": len(data.produced)},
        {"object": "repository_sources", "total": len(data.by_label["Repository"]), "linked": len(data.implements)},
        {"object": "repository_contributors", "total": len(data.by_label["Repository"]), "linked": len(data.developers)},
        {"object": "person_departments", "total": len(data.by_label["Person"]), "linked": len(data.membership)},
        {"object": "department_organizations", "total": len(data.by_label["Department"]), "linked": len(data.organization)},
    ])
    with (out / "typed_relationships.jsonl").open("w", encoding="utf-8") as stream:
        for row in data.edges:
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
    all_metrics = {}
    for name, graph in networks.items():
        print(name, len(graph), graph.number_of_edges(), flush=True)
        assert nx.number_of_selfloops(graph) == 0
        metrics = centralities(graph, params, out / ".cache")
        print("  structure and distributions", flush=True)
        assert metrics.node_id.is_unique and len(metrics) == len(graph)
        assert metrics.degree.sum() == 2 * graph.number_of_edges()
        if len(graph):
            assert abs(metrics.pagerank.sum() - 1) < 1e-6
        append(results["graph_checks"], [{"nodes": len(graph), "edges": graph.number_of_edges(),
                                           "degree_sum": int(metrics.degree.sum()),
                                           "selfloops": nx.number_of_selfloops(graph)}], graph=name)
        all_metrics[name] = metrics
        base = metrics.set_index("node_id").community_id.to_dict()
        append(results["structure"], [structure(graph) | category_assortativity(graph, data.groups)], graph=name, scope="all")
        append(results["edges"], [
            {"source_id": a, "target_id": b, "weight": e["weight"], "common_count": e.get("common_count")}
            for a, b, e in graph.edges(data=True)
        ], graph=name)
        enriched = metrics.merge(pd.DataFrame([data.identity(n) for n in graph],
                                columns=["node_id", "entity_id", "labels", "name", "group"]), on="node_id")
        append(results["metrics"], enriched.to_dict("records"), graph=name, time_basis="snapshot")
        append(results["components"], [{"size": len(c)} for c in components(graph)], graph=name)
        append(results["distances"], distances(graph, params), graph=name, scope="all")
        for scope in ("ITMO", "non_ITMO_flag", "unknown"):
            print(f"  induced scope={scope}", flush=True)
            subset = [n for n in graph if data.groups[n] == scope]
            inner = graph.subgraph(subset).copy()
            inner.graph.clear()
            append(results["structure"], [structure(inner)], graph=name, scope=scope)
            cl = nx.clustering(inner)
            append(results["induced_metrics"], [
                {"node_id": n, "degree": inner.degree(n), "strength": inner.degree(n, weight="weight"),
                 "clustering": cl[n]} for n in inner
            ], graph=name, scope=scope)
            append(results["distances"], distances(inner, params), graph=name, scope=scope)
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
            runs, assignments = community_runs(graph, params, base)
            append(results["community_runs"], runs, graph=name)
            append(results["community_assignments"], assignments, graph=name)
        if name in {"coauthors", "codevelopers", "repositories_authors", "repositories_developers"}:
            append(results["removal"], removal_experiment(graph, metrics, params), graph=name)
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
    append(results["consortium_sizes"], [
        {"authors": n, "publications": count} for n, count in sorted(Counter(len(data.authors.get(p, ())) for p in data.by_label["Publication"]).items())
    ])
    compare_partitions(all_metrics, results["cross_graph_communities"])
    for name, rows in results.items():
        save(name, rows)
    teams, members, departments = repository_teams(
        data, networks["coauthors"], all_metrics["coauthors"].set_index("node_id").community_id.to_dict()
    )
    save("repository_teams", teams)
    save("team_members", members)
    save("team_departments", departments)
    save("author_roles", author_roles(data))
    coauthor_pairs = {frozenset((a, b)) for a, b in networks["coauthors"].edges()}
    developer_pairs = {frozenset((a, b)) for a, b in networks["codevelopers"].edges()}
    overlap = coauthor_pairs & developer_pairs
    save("collaboration_overlap", [{"coauthor_pairs": len(coauthor_pairs),
         "codeveloper_pairs": len(developer_pairs), "common_pairs": len(overlap),
         "jaccard": len(overlap) / len(coauthor_pairs | developer_pairs) if coauthor_pairs | developer_pairs else None}])
    contributors = {p for ps in data.developers.values() for p in ps}
    known_people = pd.DataFrame([{"person_id": data.nodes[n]["id"], "group": data.groups[n],
         "has_contribution": n in contributors} for n in sorted(data.by_label["Person"])])
    save("person_code_coverage", known_people)
    capture_topics(data, save)
    print("Retrospective snapshots", flush=True)
    temporal(data, save)
    popularity = []
    for name in ("repositories_authors", "repositories_developers"):
        df = all_metrics[name].merge(pd.DataFrame(teams), on="node_id")
        for scope, group in [("all", df)] + list(df.groupby("group")):
            for metric in ("degree", "strength", "pagerank", "betweenness", "core_number"):
                for target in ("stars_num", "forks_num"):
                    pairs = group[[metric, target]].apply(pd.to_numeric, errors="coerce").dropna()
                    rho = pairs[metric].corr(pairs[target], method="spearman") if len(pairs) > 1 else None
                    popularity.append({"graph": name, "scope": scope, "metric": metric, "target": target,
                                       "N": len(pairs), "spearman": rho})
    save("popularity", popularity)
    (out / "manifest.json").write_text(json.dumps({
        "snapshot": snapshot.name, "time_basis": "snapshot", "historical_features_available": False,
        "parameters": params, "networkx": nx.__version__, "pandas": pd.__version__,
        "source": str(snapshot.relative_to(ROOT)), "node_count": len(data.nodes), "relationship_count": len(data.edges),
    }, indent=2), encoding="utf-8")
    print(out)


def compare_partitions(metrics, rows):
    from sklearn.metrics import adjusted_rand_score, normalized_mutual_info_score

    for a, b in [("coauthors", "coauthors_fractional"), ("coauthors", "coauthors_small"),
                 ("coauthors", "codevelopers"), ("repositories_authors", "repositories_developers")]:
        x = metrics[a].set_index("node_id").community_id
        y = metrics[b].set_index("node_id").community_id
        common = x.index.intersection(y.index)
        if len(common):
            rows.append({"graph_a": a, "graph_b": b, "N": len(common),
                         "ARI": adjusted_rand_score(x.loc[common], y.loc[common]),
                         "NMI": normalized_mutual_info_score(x.loc[common], y.loc[common])})


def capture_topics(data, save):
    from itertools import combinations

    from sklearn.metrics.pairwise import cosine_similarity

    pubs = [data.nodes[p] for p in data.by_label["Publication"]]
    deps = [data.nodes[d] for d in data.by_label["Department"]]
    links = [(data.nodes[p]["id"], data.nodes[d]["id"]) for p, ds in data.produced.items() for d in ds]
    topics, coverage, years = department_topics(pubs, deps, links)
    save("department_topics", topics)
    save("department_topic_coverage", coverage)
    save("department_topic_years", years)
    pairs = []
    if not topics.empty:
        matrix = topics.pivot(index="department_id", columns="field", values="fractional_share_pct").fillna(0)
        similarity = cosine_similarity(matrix)
        graph = data.graph("Department", data.produced)
        for i, j in combinations(range(len(matrix)), 2):
            a, b = matrix.index[i], matrix.index[j]
            u, v = data.keys[("Department", a)], data.keys[("Department", b)]
            pairs.append({"department_a": a, "department_b": b, "cosine": similarity[i, j],
                          "shared_publications": graph[u][v]["common_count"] if graph.has_edge(u, v) else 0})
    save("department_topic_similarity", pairs)


def temporal(data, save):
    # Publication dates in a current capture cannot establish when a record became available.
    years = {}
    for pub in data.by_label["Publication"]:
        value = pd.to_numeric(data.nodes[pub].get("year"), errors="coerce")
        if pd.notna(value) and 1800 <= value <= 2200 and float(value).is_integer():
            years[pub] = int(value)
    rows = []
    for year in sorted(set(years.values())):
        events = {p: a for p, a in data.authors.items() if p in years and years[p] <= year}
        people = set().union(*events.values()) if events else set()
        graph = collaboration_graph(people, events)
        rows.append({"year": year, "time_basis": "retrospective_publication_year",
                     "eligible_for_prediction": False, "undated_publications": len(data.by_label["Publication"]) - len(years),
                     **structure(graph)})
    save("retrospective_coauthorship", rows)


if __name__ == "__main__":
    main()
