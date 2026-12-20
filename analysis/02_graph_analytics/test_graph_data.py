"""Small graph with manually known structural properties."""

import tempfile
import unittest

import networkx as nx
from graph_data import collaboration_graph
from graph_metrics import centralities, distances, exact_betweenness, structure


class CollaborationTest(unittest.TestCase):
    def test_shared_events_and_isolate(self):
        events = {"p1": ["a", "b", "b"], "p2": ["a", "b", "c"]}
        graph = collaboration_graph(["a", "b", "c", "d"], events)
        self.assertEqual(graph["a"]["b"]["weight"], 2)
        self.assertEqual(graph["a"]["c"]["weight"], 1)
        self.assertEqual(graph.degree("d"), 0)
        self.assertEqual(structure(graph)["components"], 2)
        fractional = collaboration_graph(graph.nodes, events, mode="fractional")
        self.assertEqual(fractional.degree("a", weight="weight"), 2)
        self.assertEqual(fractional.degree("c", weight="weight"), 1)
        limited = collaboration_graph(graph.nodes, events, limit=2)
        self.assertEqual(limited.number_of_edges(), 1)
        self.assertEqual(limited.graph["events_excluded"], 1)

    def test_centrality_on_path(self):
        graph = collaboration_graph(["a", "b", "c", "d"], {"p1": ["a", "b"], "p2": ["b", "c"]})
        params = {"seed": 42, "baseline_resolution": 1.0}
        values = centralities(graph, params).set_index("node_id")
        self.assertAlmostEqual(values.loc["b", "betweenness"], 1 / 3)
        self.assertEqual(values.loc["a", "betweenness"], 0)
        self.assertEqual(values.loc["d", "core_number"], 0)
        self.assertEqual(values.loc["b", "core_number"], 1)
        self.assertAlmostEqual(values.pagerank.sum(), 1)


    def test_exact_batches_and_checkpoint(self):
        for graph in (nx.path_graph(40), nx.path_graph(40, create_using=nx.DiGraph)):
            nx.set_edge_attributes(graph, 1.0, "weight")
            nx.set_edge_attributes(graph, 1.0, "distance")
            expected = nx.betweenness_centrality(graph, weight="distance")
            with tempfile.TemporaryDirectory() as cache:
                for _ in range(2):
                    actual = exact_betweenness(graph, cache)
                    for node in graph:
                        self.assertAlmostEqual(actual[node], expected[node])
            rows = list(distances(graph, {}))
            pairs = sum(len(v) - 1 for _, v in nx.all_pairs_shortest_path_length(graph))
            for kind in ("hops", "inverse_weight"):
                self.assertEqual(sum(r["pairs"] for r in rows if r["distance_type"] == kind), pairs)


if __name__ == "__main__":
    unittest.main()
