"""Self-check of the sandbox query layer against the local dump.

Run:
  uv run python analysis/07_5_graph_visualization/test_graph_service.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE))
from graph_service import Graph  # noqa: E402


def main() -> None:
    graph = Graph()
    meta = graph.meta()
    assert meta["nodes"] == len(graph.nodes) > 40_000, meta["nodes"]
    assert meta["relationships"] == len(graph.edges) > 100_000, meta["relationships"]

    hits = graph.search("fedot")["items"]
    assert hits, "search finds nothing"
    assert any(item["label"] == "Repository" for item in hits), hits[:3]

    card = graph.node_card(hits[0]["id"])
    assert card["label"] == hits[0]["label"]
    assert "properties" in card and "degree" in card

    neighbors = graph.neighbors(hits[0]["id"], limit=100_000)
    assert neighbors["total"] == len(neighbors["items"]) == card["degree"]["in"] + card["degree"]["out"]

    edge = next(edge for edge in graph.edges if edge["confirmed"])
    between = graph.edges_between([edge["source"], edge["target"]])["items"]
    assert any(item["rel_id"] == edge["id"] for item in between), edge

    paths = graph.paths(edge["source"], edge["target"], max_len=1)["paths"]
    assert paths and paths[0]["edges"][0]["rel_id"] == edge["id"], paths

    for missing in ("/api/none", ):
        try:
            graph.node_card(missing)
        except KeyError:
            pass
        else:
            raise AssertionError(f"{missing} should raise KeyError")
    print("ok:", meta["nodes"], "nodes,", meta["relationships"], "relationships")


if __name__ == "__main__":
    main()
