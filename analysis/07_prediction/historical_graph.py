"""Exact annual coauthor metrics and publication topics for temporal experiments."""
import ast
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import networkx as nx
import pandas as pd

GRAPH_METRICS = ("degree", "strength", "pagerank", "betweenness", "core", "clustering",
                 "mean_hops", "reachable_share")
AGGREGATES = ("mean", "median", "max", "std")
AUTHOR_FIELDS = ["author_count", "author_papers_mean", "author_papers_max", "author_span_mean"]
GRAPH_FIELDS = [f"graph_{metric}_{stat}" for metric in GRAPH_METRICS for stat in AGGREGATES] + [
    "team_density", "community_count", "community_entropy"]
VERSION = "annual-coauthors-v3"
AI_FIELDS = {"artificial intelligence", "machine learning", "deep learning", "computer vision and pattern recognition"}


def fields_of(value):
    """Read the same string lists used by the publication export."""
    if isinstance(value, str):
        value = value.strip()
        if value.startswith("["):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = ast.literal_eval(value)
        elif value:
            value = [value]
    if not value:
        return set()
    if not isinstance(value, (list, tuple)) or not all(isinstance(x, str) for x in value):
        raise ValueError("Publication fields must contain a list of strings")
    return {x.strip() for x in value if x.strip()}


def topic_profile(papers):
    """Each tagged publication contributes one unit across its fields."""
    counts = Counter()
    tagged = 0
    for paper in papers:
        fields = fields_of(paper.get("fields"))
        if fields:
            tagged += 1
            for field in fields:
                counts[field] += 1 / len(fields)
    shares = {key: value / tagged for key, value in sorted(counts.items())} if tagged else {}
    return {"topic_profile": json.dumps(shares, sort_keys=True) if tagged else None, "topic_count": len(counts) if tagged else None,
            "topic_entropy": -sum(v * math.log(v) for v in shares.values()) if tagged else None,
            "topic_ai_share": sum(v for k, v in shares.items() if k.casefold() in AI_FIELDS) if tagged else None,
            "topic_coverage": tagged / len(papers) if papers else None}


def annual_graph(graph, *, seed=42, compatible=None, checkpoint=None):
    """Use inverse fractional weights for betweenness and unweighted hops for distance."""
    nodes = list(graph)
    if not nodes:
        return pd.DataFrame(columns=[*GRAPH_METRICS, "community"]).rename_axis("person_id")
    if compatible is not None:
        return compatible[[*GRAPH_METRICS, "community"]].copy()
    communities = nx.community.louvain_communities(graph, weight="weight", seed=seed)
    membership = {node: i for i, group in enumerate(communities) for node in group}
    degree = dict(graph.degree())
    strength = dict(graph.degree(weight="weight"))
    rank = nx.pagerank(graph, weight="weight")
    for _, _, edge in graph.edges(data=True):
        edge["distance"] = 1 / edge["weight"]
    if checkpoint:
        stage02 = str(Path(__file__).resolve().parents[1] / "02_graph_analytics")
        if stage02 not in sys.path:
            sys.path.insert(0, stage02)
        from graph_metrics import cpu_workers, exact_betweenness
        between = exact_betweenness(graph, checkpoint, workers=cpu_workers())
    else:
        between = nx.betweenness_centrality(graph, weight="distance")
    core = nx.core_number(graph)
    clustering = nx.clustering(graph)
    rows = []
    for node in nodes:
        distances = nx.single_source_shortest_path_length(graph, node)
        reachable = len(distances) - 1
        rows.append({"person_id": node, "degree": degree[node], "strength": strength[node],
                     "pagerank": rank[node], "betweenness": between[node], "core": core[node],
                     "clustering": clustering[node], "mean_hops": sum(distances.values()) / reachable if reachable else None,
                     "reachable_share": reachable / (len(nodes) - 1) if len(nodes) > 1 else 0,
                     "community": membership[node]})
    return pd.DataFrame(rows).set_index("person_id")


def team_summary(graph, metrics, people):
    """Aggregate only authors present in the annual graph."""
    ids = sorted(set(people) & set(metrics.index))
    result = dict.fromkeys(GRAPH_FIELDS)
    if not ids:
        return result
    part = metrics.loc[ids]
    for metric in GRAPH_METRICS:
        values = part[metric].dropna()
        if len(values):
            for stat in AGGREGATES:
                result[f"graph_{metric}_{stat}"] = float(values.std(ddof=0) if stat == "std" else getattr(values, stat)())
    counts = part.community.value_counts(normalize=True)
    result.update(team_density=nx.density(graph.subgraph(ids)), community_count=len(counts),
                  community_entropy=-sum(p * math.log(p) for p in counts))
    return result


def graph_key(graph):
    """Include isolated nodes, weights and algorithm version in the cache key."""
    digest = hashlib.sha256(VERSION.encode())
    for node in sorted(graph):
        digest.update(json.dumps(["node", node]).encode())
    for a, b, weight in sorted((min(a, b), max(a, b), d["weight"]) for a, b, d in graph.edges(data=True)):
        digest.update(json.dumps([a, b, weight]).encode())
    return digest.hexdigest()


def contextual_topics(papers, people, all_papers, departments, department_papers, author_papers):
    """Describe departments and authors using their publications through the cutoff."""
    dept_ids = set().union(*(departments[p["id"]] for p in papers)) if papers else set()
    result = {}
    for prefix, ids, index in (("department", dept_ids, department_papers),
                               ("author", people, author_papers)):
        pids = set().union(*(index[identity] for identity in ids)) if ids else set()
        profile = topic_profile([all_papers[pid] for pid in sorted(pids)])
        for field in ("profile", "count", "entropy"):
            result[f"{prefix}_topic_{field}"] = profile[f"topic_{field}"]
    return result


def annual_features(data, years, cache=None, *, include_graph=False, stage02=None):
    """Yield one repository feature table and the graph for each requested year."""
    authors, links, publications = defaultdict(set), defaultdict(set), defaultdict(list)
    departments = defaultdict(set)
    for row in data.get("publication_departments", []):
        departments[row["publication_id"]].add(row["department_id"])
    for row in data["authored"]:
        authors[row["publication_id"]].add(row["person_id"])
    for row in data["implements"]:
        links[row["repo_id"]].add(row["publication_id"])
    for paper in data["publications"]:
        if paper.get("year"):
            publications[int(paper["year"])].append(paper)
    compatible = None
    stage02_checked = False
    graph = nx.Graph()
    papers_by_id = {}
    for year in sorted(set(years)):
        if not papers_by_id:
            previous = min(publications, default=year) - 1
        for pub_year in sorted(y for y in publications if previous < y <= year):
            for paper in sorted(publications[pub_year], key=lambda p: p["id"]):
                pid = paper["id"]
                papers_by_id[pid] = paper
                people = sorted(authors[pid])
                graph.add_nodes_from(people)
                for a, b in combinations(people, 2):
                    old = graph.get_edge_data(a, b, {}).get("weight", 0)
                    graph.add_edge(a, b, weight=old + 1 / (len(people) - 1))
        previous = year
        key = graph_key(graph)
        path = cache / f"{key}.csv" if cache else None
        if path and path.exists():
            metrics = pd.read_csv(path, dtype={"person_id": str}).set_index("person_id")
        else:
            if stage02 is not None and not stage02_checked:
                from stage02_metrics import load_stage02
                compatible = load_stage02(stage02, graph_key)
                stage02_checked = True
            reused = compatible[1] if compatible and compatible[0] == key else None
            metrics = annual_graph(graph, compatible=reused,
                                   checkpoint=(cache / "brandes" / key) if cache else None)
            if path:
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.with_suffix(".tmp")
                metrics.to_csv(temporary, index_label="person_id")
                temporary.replace(path)
        author_years = defaultdict(list)
        department_papers, author_papers = defaultdict(set), defaultdict(set)
        for pid, paper in papers_by_id.items():
            for department in departments[pid]:
                department_papers[department].add(pid)
            for person in authors[pid]:
                author_years[person].append(int(paper["year"]))
                author_papers[person].add(pid)
        rows = []
        for rid in sorted(r["id"] for r in data["repositories"]):
            pids = links[rid]
            papers = [papers_by_id[p] for p in sorted(pids) if p in papers_by_id]
            people = set().union(*(authors[p["id"]] for p in papers)) if papers else set()
            counts = [len(author_years[p]) for p in people]
            spans = [max(author_years[p]) - min(author_years[p]) for p in people if author_years[p]]
            rows.append({"repo_id": rid, "year": year, **team_summary(graph, metrics, people), **topic_profile(papers),
                         **contextual_topics(papers, people, papers_by_id, departments, department_papers, author_papers),
                         "author_papers_mean": sum(counts) / len(counts) if counts else None,
                         "author_papers_max": max(counts) if counts else None,
                         "author_span_mean": sum(spans) / len(spans) if spans else None})
        if include_graph:
            yield year, pd.DataFrame(rows), graph, papers_by_id, authors, links
        else:
            yield year, pd.DataFrame(rows)
