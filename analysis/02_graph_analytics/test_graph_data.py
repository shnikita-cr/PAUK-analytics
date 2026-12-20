"""Small graph with manually known structural properties."""

import unittest

from graph_data import collaboration_graph
from graph_metrics import centralities, structure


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
        params = {"exact_betweenness_limit": 10, "betweenness_sample": 3, "seed": 42, "baseline_resolution": 1.0}
        values = centralities(graph, params).set_index("node_id")
        self.assertAlmostEqual(values.loc["b", "betweenness"], 1 / 3)
        self.assertEqual(values.loc["a", "betweenness"], 0)
        self.assertEqual(values.loc["d", "core_number"], 0)
        self.assertEqual(values.loc["b", "core_number"], 1)
        self.assertAlmostEqual(values.pagerank.sum(), 1)


if __name__ == "__main__":
    unittest.main()
