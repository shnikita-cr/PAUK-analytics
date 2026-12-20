"""Read one local graph capture and build collaboration graphs."""

from __future__ import annotations

import json
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import networkx as nx


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def invert(groups: dict) -> dict:
    result = defaultdict(set)
    for key, values in groups.items():
        for value in values:
            result[value].add(key)
    return dict(result)


class GraphData:
    def __init__(self, nodes: list[dict], edges: list[dict], catalog: set[str]):
        self.nodes = {}
        self.by_label = defaultdict(set)
        self.keys = {}
        for row in nodes:
            label = sorted(row["labels"])
            props = row["properties"]
            key = row["node_id"]
            if key in self.nodes:
                raise ValueError(f"Duplicate node: {key}")
            self.nodes[key] = props | {"labels": label, "element_id": key}
            for name in label:
                self.by_label[name].add(key)
                if name in {"Person", "Repository", "Publication", "Department", "Organization"}:
                    identity = (name, props.get("id"))
                    if identity[1] is None or identity in self.keys:
                        raise ValueError(f"Missing or duplicate entity ID: {identity}")
                    self.keys[identity] = key
        self.edges = edges
        edge_ids = set()
        for row in edges:
            key = row["relationship_id"]
            if key in edge_ids:
                raise ValueError(f"Duplicate relationship ID: {key}")
            edge_ids.add(key)
            for end in ("source", "target"):
                if row[f"{end}_id"] not in self.nodes:
                    raise ValueError(f"Missing endpoint: {row[f'{end}_id']}")
                if sorted(row[f"{end}_labels"]) != self.nodes[row[f"{end}_id"]]["labels"]:
                    raise ValueError(f"Endpoint label mismatch: {key}")
        self.authors = invert(self.links("AUTHORED", "Person", "Publication"))
        self.developers = invert(self.links("CONTRIBUTED_TO", "Person", "Repository"))
        self.implements = self.links("IMPLEMENTS", "Repository", "Publication")
        self.membership = self.links("BELONGS_TO", "Person", "Department")
        self.produced = self.links("PRODUCED_BY", "Publication", "Department")
        self.repo_authors = {
            repo: set().union(*(self.authors.get(pub, set()) for pub in pubs))
            for repo, pubs in self.implements.items()
        }
        self.organization = {}
        for d in self.by_label["Department"]:
            org_id = self.nodes[d].get("organization_id")
            org = self.keys.get(("Organization", org_id))
            if org is not None:
                self.organization[d] = org
        self.groups = self.classify(catalog)

    def links(self, relation: str, source: str, target: str) -> dict:
        result = defaultdict(set)
        for row in self.edges:
            a, b = row["source_id"], row["target_id"]
            if row["relationship_type"] == relation and a in self.by_label[source] and b in self.by_label[target]:
                result[a].add(b)
        return dict(result)

    def classify(self, catalog: set[str]) -> dict:
        groups = {key: "unknown" for key in self.nodes}
        logins = defaultdict(list)
        for key in self.by_label["Person"]:
            props = self.nodes[key]
            flag = props.get("is_itmo")
            groups[key] = "ITMO" if flag is True else "non_ITMO_flag" if flag is False else "unknown"
            login = props.get("github")
            if isinstance(login, str) and login.strip():
                logins[login.strip().lower()].append(groups[key])
        owners = self.links("OWNED_BY", "Repository", "GitHubProfile")
        for repo, profiles in owners.items():
            flags = set()
            for profile in profiles:
                props = self.nodes[profile]
                login = str(props.get("login") or "").strip().lower()
                if login in catalog:
                    flags.add("ITMO")
                elif str(props.get("type")).lower() != "organization":
                    known = set(logins.get(login, [])) - {"unknown"}
                    if len(known) == 1:
                        flags.update(known)
            if len(flags) == 1:
                groups[repo] = flags.pop()
        for department, people in invert(self.membership).items():
            if any(groups[p] == "ITMO" for p in people):
                groups[department] = "ITMO"
        for department, org in self.organization.items():
            if groups[department] == "ITMO":
                groups[org] = "ITMO"
        for publication, people in self.authors.items():
            if any(groups[p] == "ITMO" for p in people):
                groups[publication] = "ITMO"
        return groups

    def graph(self, label: str, events: dict, *, mode: str = "count", limit: int | None = None):
        return collaboration_graph(self.by_label[label], events, mode=mode, limit=limit)

    def networks(self, params: dict):
        from functools import partial

        yield "coauthors", partial(self.graph, "Person", self.authors)
        yield "coauthors_fractional", partial(self.graph, "Person", self.authors, mode="fractional")
        yield "coauthors_small", partial(self.graph, "Person", self.authors, limit=params["consortium_author_limit"])
        yield "codevelopers", partial(self.graph, "Person", self.developers)
        yield "repositories_authors", lambda: self.graph("Repository", invert(self.repo_authors))
        yield "repositories_developers", lambda: self.graph("Repository", invert(self.developers))
        yield "departments", partial(self.graph, "Department", self.produced)
        yield "organizations", lambda: self.graph("Organization", {
            pub: {self.organization[d] for d in deps if d in self.organization}
            for pub, deps in self.produced.items()
        })
        yield "departments_membership_snapshot", lambda: self.graph("Department", {
            pub: set().union(*(self.membership.get(p, set()) for p in authors))
            for pub, authors in self.authors.items()
        })
        for cap in params["consortium_alternative_limits"]:
            yield f"coauthors_limit_{cap}", partial(self.graph, "Person", self.authors, limit=cap)
        yield "science_code", self.heterogeneous

    def heterogeneous(self):
        heterogeneous = nx.DiGraph()
        heterogeneous.add_nodes_from(sorted(self.nodes))
        for row in self.edges:
            a, b = row["source_id"], row["target_id"]
            if a == b:
                continue
            if heterogeneous.has_edge(a, b):
                heterogeneous[a][b]["weight"] += 1
            else:
                heterogeneous.add_edge(a, b, weight=1)
        return heterogeneous

    def identity(self, node: str) -> dict:
        props = self.nodes[node]
        return {
            "node_id": node, "entity_id": props.get("id"), "labels": "|".join(props["labels"]),
            "name": props.get("name_en") or props.get("name_ru") or props.get("name") or props.get("title"),
            "group": self.groups[node],
        }


def collaboration_graph(nodes, events: dict, *, mode: str = "count", limit: int | None = None) -> nx.Graph:
    graph = nx.Graph()
    graph.add_nodes_from(sorted(nodes))
    included = excluded = 0
    for event in sorted(events):
        participants = sorted(set(events[event]))
        if not set(participants) <= graph.nodes:
            raise ValueError("Unknown participant in collaboration graph")
        n = len(participants)
        if limit is not None and n > limit:
            excluded += 1
            continue
        included += 1
        weight = 1 / (n - 1) if mode == "fractional" and n > 1 else 1
        for a, b in combinations(participants, 2):
            if graph.has_edge(a, b):
                graph[a][b]["weight"] += weight
                graph[a][b]["common_count"] += 1
            else:
                graph.add_edge(a, b, weight=weight, common_count=1)
    graph.graph.update(events_included=included, events_excluded=excluded)
    return graph


def load_capture(snapshot: Path, catalog_path: Path) -> GraphData:
    directory = snapshot / "exports" / "02_graph_analytics"
    nodes, relationships = directory / "nodes.jsonl", directory / "relationships.jsonl"
    if not nodes.exists() and not relationships.exists():
        nodes = snapshot / "exports" / "common" / "nodes" / "All.jsonl"
        relationships = snapshot / "exports" / "common" / "relationships" / "All.jsonl"
    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    return GraphData(read_rows(nodes), read_rows(relationships), {x["login"].lower() for x in catalog["organizations"]})

