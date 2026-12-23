"""Compute stage 02 from saved local query results."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter
from importlib.metadata import version
from pathlib import Path

import duckdb
import networkx as nx
import pandas as pd
from graph_cache import merge_csv, operation_directory
from graph_data import collaboration_graph, load_capture
from graph_distances import COLUMNS, FEATURE_COLUMNS
from graph_features import node_features
from graph_metrics import (
    structure,
)
from graph_stage import GRAPH_TABLES, complete_shard, process_graph
from graph_teams import author_roles, repository_teams

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE.parent / "01_descriptive_analytics"))
from department_topics import department_topics  # noqa: E402

from config import NEO4J, ROOT, stage_data  # noqa: E402
from neo4j_client import snapshot_directory  # noqa: E402


def output_directory():
    return stage_data("02_graph_analytics") / snapshot_directory().relative_to(NEO4J)


def cache_directory(snapshot, out, params, *, graph_only=False):
    digest = hashlib.sha256()
    digest.update(json.dumps({k: v for k, v in params.items() if k != "betweenness_workers"},
                             sort_keys=True).encode())
    digest.update(repr(tuple(version(name) for name in ("networkx", "pandas", "numpy", "scipy",
                                                        "scikit-learn", "duckdb", "pyarrow"))).encode())
    stage = snapshot / "exports" / "02_graph_analytics"
    paths = [stage / "nodes.jsonl", stage / "relationships.jsonl"]
    if not any(p.exists() for p in paths):
        paths = [snapshot / "exports" / "common" / kind / "All.jsonl" for kind in ("nodes", "relationships")]
    paths.append(ROOT / "analysis" / "itmo_github_orgs.json")
    if graph_only:
        paths += [HERE / name for name in (
            "graph_cache.py", "graph_data.py", "graph_distances.py", "graph_metrics.py",
            "graph_stage.py", "graph_teams.py",
        )]
    else:
        paths.append(HERE.parent / "01_descriptive_analytics" / "department_topics.py")
        paths += sorted(p for p in HERE.glob("*.py") if not p.name.startswith("test_") and p.name != "graph_visuals.py")
    for path in paths:
        with path.open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
    directory = out / ".cache" / (("graphs-" if graph_only else "") + digest.hexdigest())
    directory.mkdir(parents=True, exist_ok=True)
    return directory


def export_distances(shards, shared, destination, *, features=False):
    temporary = destination.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow((*(FEATURE_COLUMNS if features else COLUMNS), "graph", "scope"))
        for shard in shards:
            for relative, name, scope in json.loads((shard / "distances.json").read_text()):
                path = shared / relative
                if features:
                    path = path.with_name("node_features.csv")
                with path.open(encoding="utf-8", newline="") as source:
                    reader = csv.reader(source)
                    next(reader)
                    writer.writerows((*row, name, scope) for row in reader)
    temporary.replace(destination)


def main():
    snapshot = snapshot_directory()
    out = output_directory()
    out.mkdir(parents=True, exist_ok=True)
    params = json.loads((HERE / "network_parameters.json").read_text())
    cache = cache_directory(snapshot, out, params)
    shared = operation_directory(out / ".cache")
    graph_cache = cache_directory(snapshot, out, params, graph_only=True)
    manifest_path = out / "manifest.json"
    if manifest_path.exists():
        previous = json.loads(manifest_path.read_text())
        if previous.get("cache_key") == cache.name and all((out / name).exists() for name in previous["outputs"]):
            print(f"Stage results cached: {out}", flush=True)
            return
    manifest_path.unlink(missing_ok=True)
    data = load_capture(snapshot, ROOT / "analysis" / "itmo_github_orgs.json")
    print("Building networks", flush=True)
    networks = data.networks(params)

    outputs = set()

    def save(name, rows):
        table = rows if isinstance(rows, pd.DataFrame) else pd.DataFrame(rows)
        destination = out / f"{name}.csv"
        temporary = destination.with_suffix(".tmp")
        table.to_csv(temporary, index=False)
        temporary.replace(destination)
        outputs.add(destination.name)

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
    outputs.add("typed_relationships.jsonl")
    all_metrics = {}
    shards = []
    for name, build_graph in networks:
        shard = graph_cache / name
        shard.mkdir(exist_ok=True)
        shards.append(shard)
        if complete_shard(shard, shared):
            print(f"{name}: cached", flush=True)
            metrics = pd.read_csv(shard / "metrics.csv", dtype={"node_id": str}, float_precision="round_trip")
            columns = ["node_id", "degree", "strength", "pagerank", "betweenness", "core_number",
                       "clustering", "community_id", "neighbor_communities", "component_id", "betweenness_samples"]
            all_metrics[name] = metrics[columns]
        else:
            graph = build_graph()
            all_metrics[name] = process_graph(name, graph, data, params, shard, out / ".cache", shared)
            del graph
    for name in GRAPH_TABLES:
        if name != "distances":
            merge_csv([shard / f"{name}.csv" for shard in shards], out / f"{name}.csv")
            outputs.add(f"{name}.csv")
    export_distances(shards, shared, out / "distances.csv")
    export_distances(shards, shared, out / "node_distances.csv", features=True)
    outputs.update(("distances.csv", "node_distances.csv"))
    save("consortium_sizes", [
        {"authors": n, "publications": count} for n, count in sorted(Counter(len(data.authors.get(p, ())) for p in data.by_label["Publication"]).items())
    ])
    comparisons = []
    compare_partitions(all_metrics, comparisons)
    save("cross_graph_communities", comparisons)
    coauthors = data.graph("Person", data.authors)
    teams, members, departments = repository_teams(
        data, coauthors, all_metrics["coauthors"].set_index("node_id").community_id.to_dict()
    )
    save("repository_teams", teams)
    save("team_members", members)
    save("team_departments", departments)
    nodes = node_features(pd.read_csv(out / "metrics.csv", dtype={"node_id": str, "entity_id": str},
                                     float_precision="round_trip"),
                          pd.read_csv(out / "node_distances.csv", dtype={"node_id": str},
                                      float_precision="round_trip"))
    save("node_features", nodes)
    save("author_roles", author_roles(data))
    codevelopers = data.graph("Person", data.developers)
    common = sum(coauthors.has_edge(a, b) for a, b in codevelopers.edges())
    a, b = coauthors.number_of_edges(), codevelopers.number_of_edges()
    save("collaboration_overlap", [{"coauthor_pairs": a, "codeveloper_pairs": b, "common_pairs": common,
         "jaccard": common / (a + b - common) if a + b - common else None}])
    del coauthors, codevelopers
    contributors = {p for ps in data.developers.values() for p in ps}
    known_people = pd.DataFrame([{"person_id": data.nodes[n]["id"], "group": data.groups[n],
         "has_contribution": n in contributors} for n in sorted(data.by_label["Person"])])
    save("person_code_coverage", known_people)
    capture_topics(data, save)
    print("Retrospective snapshots", flush=True)
    temporal(data, save, graph_cache / "retrospective-v1")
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
    manifest = out / "manifest.tmp"
    manifest.write_text(json.dumps({
        "snapshot": snapshot.name, "time_basis": "snapshot",
        "cache_key": cache.name, "distance_rounding": None, "duckdb": duckdb.__version__,
        "outputs": sorted(outputs),
        "parameters": params, "networkx": nx.__version__, "pandas": pd.__version__,
        "source": str(snapshot.relative_to(ROOT)), "node_count": len(data.nodes), "relationship_count": len(data.edges),
    }, indent=2), encoding="utf-8")
    manifest.replace(out / "manifest.json")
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


def temporal(data, save, cache=None):
    # Publication dates in a current capture cannot establish when a record became available.
    years = {}
    for pub in data.by_label["Publication"]:
        value = pd.to_numeric(data.nodes[pub].get("year"), errors="coerce")
        if pd.notna(value) and 1800 <= value <= 2200 and float(value).is_integer():
            years[pub] = int(value)
    rows = []
    for year in sorted(set(years.values())):
        path = cache / "years" / f"{year}.json" if cache else None
        if path and path.exists():
            rows.append(json.loads(path.read_text()))
            continue
        events = {p: a for p, a in data.authors.items() if p in years and years[p] <= year}
        people = set().union(*events.values()) if events else set()
        graph = collaboration_graph(people, events)
        rows.append({"year": year, "time_basis": "retrospective_publication_year",
                     "undated_publications": len(data.by_label["Publication"]) - len(years),
                     **structure(graph)})
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(rows[-1]))
            temporary.replace(path)
        del graph
    save("retrospective_coauthorship", rows)


if __name__ == "__main__":
    main()
