"""Read-only query layer over the local Neo4j dump for the stage 07.5 sandbox.

The dump holds a few tens of thousands of nodes and relationships, so the whole
graph stays in memory and every query answers from it. Nothing here writes to the
dump; the sandbox only reads it.

Run the interactive sandbox with:
  uv run python analysis/07_5_graph_visualization/server.py
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from data import load_nodes, load_relationships  # noqa: E402

TITLE_KEYS = ("name_en", "name", "name_ru", "name_raw", "title", "login", "url", "id")
DATE_KEYS = ("date", "event_date", "publication_date", "year")
# MENTIONS_LINK is a candidate relation unless the classifier marked it relevant.
CANDIDATE_TYPES = {"MENTIONS_LINK"}


def _decode(value: object) -> object:
    """Node and relationship properties are stored as JSON strings."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _as_list(value: object) -> list:
    return list(value) if value is not None else []


class Graph:
    """In-memory view of the dump with search, neighbour and path queries."""

    def __init__(self) -> None:
        nodes = load_nodes("All")
        rels = load_relationships("All")
        self.nodes: dict[str, dict] = {}
        self._search_text: dict[str, str] = {}
        for row in nodes.itertuples():
            labels = [str(value) for value in _as_list(row.labels)]
            properties = _decode(row.properties)
            properties = properties if isinstance(properties, dict) else {}
            node = {
                "id": row.node_id,
                "labels": labels,
                "label": labels[0] if labels else "Node",
                "properties": properties,
            }
            self.nodes[row.node_id] = node
            self._search_text[row.node_id] = self._search_blob(node)

        self.out: dict[str, list[dict]] = defaultdict(list)
        self.inn: dict[str, list[dict]] = defaultdict(list)
        self.edges: list[dict] = []
        self.rel_types: set[str] = set()
        for row in rels.itertuples():
            properties = _decode(row.properties)
            properties = properties if isinstance(properties, dict) else {}
            rel_type = str(row.relationship_type)
            self.rel_types.add(rel_type)
            edge = {
                "id": row.relationship_id,
                "type": rel_type,
                "source": row.source_id,
                "target": row.target_id,
                "confirmed": not (rel_type in CANDIDATE_TYPES and properties.get("is_relevant") is not True),
                "date": self._date(properties),
                "properties": properties,
            }
            self.edges.append(edge)
            self.out[row.source_id].append(edge)
            self.inn[row.target_id].append(edge)

    @staticmethod
    def _date(properties: dict) -> str | None:
        for key in DATE_KEYS:
            value = properties.get(key)
            if value is not None:
                return str(value)
        return None

    def _search_blob(self, node: dict) -> str:
        parts = [node["id"], self.title_of(node)]
        for key in ("name_variants", "other_names", "topics"):
            value = node["properties"].get(key)
            if isinstance(value, list):
                parts.extend(str(item) for item in value)
        for key in ("doi", "openalex_id", "orcid"):
            value = node["properties"].get(key)
            if isinstance(value, str) and value:
                parts.append(value)
        return " ".join(parts).lower()

    @staticmethod
    def title_of(node: dict) -> str:
        properties = node["properties"]
        for key in TITLE_KEYS:
            value = properties.get(key)
            if isinstance(value, str) and value.strip():
                return value
        return node["id"]

    def summary(self, node: dict) -> dict:
        return {
            "id": node["id"],
            "label": node["label"],
            "title": self.title_of(node),
            "candidate": "LinkCandidate" in node["labels"],
        }

    def meta(self) -> dict:
        return {
            "nodes": len(self.nodes),
            "relationships": len(self.edges),
            "labels": sorted({node["label"] for node in self.nodes.values()}),
            "relationship_types": sorted(self.rel_types),
            "candidate_types": sorted(CANDIDATE_TYPES),
        }

    def search(self, query: str, limit: int = 30) -> dict:
        needle = query.strip().lower()
        if len(needle) < 2:
            return {"query": query, "items": []}
        hits = []
        for node_id, blob in self._search_text.items():
            position = blob.find(needle)
            if position >= 0:
                hits.append((position, len(blob), node_id))
        hits.sort()
        items = [self.summary(self.nodes[node_id]) for _, _, node_id in hits[: max(1, limit)]]
        return {"query": query, "items": items, "total": len(hits)}

    def node_card(self, node_id: str) -> dict:
        if node_id not in self.nodes:
            raise KeyError(node_id)
        node = self.nodes[node_id]
        card = self.summary(node)
        card["properties"] = node["properties"]
        card["labels"] = node["labels"]
        card["degree"] = {"in": len(self.inn.get(node_id, [])), "out": len(self.out.get(node_id, []))}
        return card

    def neighbors(self, node_id: str, direction: str = "both", rel_type: str = "",
                  include_candidates: bool = False, offset: int = 0, limit: int = 50) -> dict:
        if node_id not in self.nodes:
            raise KeyError(node_id)
        found: list[dict] = []
        if direction in ("out", "both"):
            found.extend(self.out.get(node_id, []))
        if direction in ("in", "both"):
            found.extend(self.inn.get(node_id, []))
        if rel_type:
            found = [edge for edge in found if edge["type"] == rel_type]
        if not include_candidates:
            found = [edge for edge in found if edge["confirmed"]]
        page = found[offset: offset + limit]
        return {
            "id": node_id,
            "total": len(found),
            "offset": offset,
            "limit": limit,
            "truncated": offset + limit < len(found),
            "items": [self._edge_view(edge, node_id) for edge in page],
        }

    def _edge_view(self, edge: dict, node_id: str) -> dict:
        outgoing = edge["source"] == node_id
        other = edge["target"] if outgoing else edge["source"]
        node = self.nodes.get(other)
        neighbor = self.summary(node) if node else {"id": other, "label": "Missing", "title": other, "candidate": False}
        return {
            "rel_id": edge["id"],
            "type": edge["type"],
            "direction": "out" if outgoing else "in",
            "confirmed": edge["confirmed"],
            "date": edge["date"],
            "neighbor": neighbor,
        }

    def edges_between(self, node_ids: list[str]) -> dict:
        wanted = set(node_ids)
        items = [
            {"rel_id": edge["id"], "type": edge["type"], "source": edge["source"],
             "target": edge["target"], "confirmed": edge["confirmed"]}
            for edge in self.edges
            if edge["source"] in wanted and edge["target"] in wanted
        ]
        return {"items": items, "total": len(items)}

    def paths(self, source: str, target: str, max_len: int = 3, limit: int = 10) -> dict:
        """Simple paths up to `max_len` edges, treated as undirected, with a step budget."""
        if source not in self.nodes or target not in self.nodes:
            raise KeyError(source if source not in self.nodes else target)
        max_len = max(1, min(int(max_len), 5))
        adjacency = self._undirected()
        results: list[list[dict]] = []
        steps: list[dict] = []
        visited = {source}
        budget = 200_000
        truncated = False

        def walk(node: str) -> None:
            nonlocal budget, truncated
            if len(results) >= limit or budget <= 0:
                truncated = truncated or budget <= 0
                return
            if node == target and steps:
                results.append([dict(step) for step in steps])
                return
            if len(steps) >= max_len:
                return
            for edge, other in adjacency.get(node, []):
                budget -= 1
                if other in visited:
                    continue
                visited.add(other)
                steps.append({"rel_id": edge["id"], "type": edge["type"], "source": node, "target": other})
                walk(other)
                steps.pop()
                visited.discard(other)

        walk(source)
        return {
            "source": source,
            "target": target,
            "max_len": max_len,
            "truncated": truncated,
            "paths": [self._path_view(path) for path in results],
        }

    def _undirected(self) -> dict[str, list[tuple[dict, str]]]:
        adjacency: dict[str, list[tuple[dict, str]]] = defaultdict(list)
        for edge in self.edges:
            if not edge["confirmed"]:
                continue
            adjacency[edge["source"]].append((edge, edge["target"]))
            adjacency[edge["target"]].append((edge, edge["source"]))
        return adjacency

    def _path_view(self, path: list[dict]) -> dict:
        nodes = [path[0]["source"]] + [step["target"] for step in path]
        return {
            "nodes": [self.summary(self.nodes[node_id]) if node_id in self.nodes
                      else {"id": node_id, "label": "Missing", "title": node_id, "candidate": False}
                      for node_id in nodes],
            "edges": [{"rel_id": step["rel_id"], "type": step["type"],
                       "source": step["source"], "target": step["target"]} for step in path],
        }
