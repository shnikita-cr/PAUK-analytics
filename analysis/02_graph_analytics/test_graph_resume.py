"""Check distance checkpoints and exact disk aggregation."""

import csv
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import networkx as nx
from graph_cache import graph_keys
from graph_distances import distance_files
from graph_metrics import removal_experiment


class DistanceResumeTest(unittest.TestCase):
    def test_interrupted_distance_and_reuse(self):
        graph = nx.path_graph([str(i) for i in range(40)])
        graph.add_node("isolated")
        nx.set_edge_attributes(graph, 2.0, "weight")
        with tempfile.TemporaryDirectory() as directory:
            from graph_distances import shortest_path

            calls = 0

            def interrupted(*args, **kwargs):
                nonlocal calls
                calls += 1
                if calls == 2:
                    raise MemoryError("test interruption")
                return shortest_path(*args, **kwargs)

            with patch("graph_distances.shortest_path", side_effect=interrupted), self.assertRaises(MemoryError):
                list(distance_files(graph, directory))
            self.assertEqual(len(list(Path(directory).rglob("*.parquet"))), 1)
            with patch("graph_distances.shortest_path", wraps=shortest_path) as calculate:
                paths = list(distance_files(graph, directory))
                self.assertEqual(calculate.call_count, 3)
            for path, weighted in zip(paths, (False, True), strict=True):
                expected = Counter()
                for node in graph:
                    distances = nx.single_source_dijkstra_path_length(graph, node,
                        weight=lambda a, b, e, weighted=weighted: 1 / e["weight"] if weighted else 1)
                    expected.update(d for target, d in distances.items() if target != node)
                with path.open(newline="") as stream:
                    rows = list(csv.DictReader(stream))
                self.assertEqual({float(r["distance"]): int(r["pairs"]) for r in rows}, expected)
                self.assertTrue(all(int(r["reachable_pairs"]) == 40 * 39 for r in rows))
            with patch("graph_distances.shortest_path", side_effect=AssertionError("recomputed")):
                self.assertEqual(paths, list(distance_files(graph, directory)))
            previous = graph_keys(graph)
            nx.set_edge_attributes(graph, 3.0, "weight")
            self.assertEqual(previous[0], graph_keys(graph)[0])
            self.assertNotEqual(previous[1], graph_keys(graph)[1])
            with patch("graph_distances.shortest_path", wraps=shortest_path) as calculate:
                self.assertEqual(list(distance_files(graph, directory))[0], paths[0])
                self.assertEqual(calculate.call_count, 2)

    def test_resume_final_aggregation(self):
        graph = nx.path_graph([str(i) for i in range(40)])
        nx.set_edge_attributes(graph, 1.0, "weight")
        with tempfile.TemporaryDirectory() as directory:
            from graph_distances import _aggregate, shortest_path

            with patch("graph_distances._aggregate", side_effect=MemoryError), self.assertRaises(MemoryError):
                list(distance_files(graph, directory))
            self.assertEqual(len(list(Path(directory).rglob("*.features.csv"))), 2)
            self.assertEqual(len(list(Path(directory).rglob("*.parquet"))), 2)
            with patch("graph_distances.shortest_path", wraps=shortest_path) as calculate:
                with patch("graph_distances._aggregate", wraps=_aggregate):
                    paths = list(distance_files(graph, directory))
                self.assertEqual(calculate.call_count, 2)
            with patch("graph_distances.shortest_path", side_effect=AssertionError("recomputed")):
                self.assertEqual(paths, list(distance_files(graph, directory)))

    def test_node_features(self):
        graph = nx.path_graph(["a", "b", "c"])
        graph.add_node("isolated")
        nx.set_edge_attributes(graph, 2.0, "weight")
        with tempfile.TemporaryDirectory() as directory:
            for path, scale in zip(distance_files(graph, directory), (1.0, 0.5), strict=True):
                with path.with_name("node_features.csv").open(newline="") as stream:
                    rows = {r["node_id"]: r for r in csv.DictReader(stream)}
                self.assertEqual(len(rows), 4)
                self.assertEqual(float(rows["a"]["mean_distance"]), 1.5 * scale)
                self.assertEqual(float(rows["a"]["median_distance"]), 1.5 * scale)
                self.assertEqual(float(rows["a"]["std_distance"]), 0.5 * scale)
                self.assertEqual(float(rows["a"]["max_distance"]), 2 * scale)
                self.assertAlmostEqual(float(rows["a"]["reachable_ratio"]), 2 / 3)
                self.assertEqual(float(rows["a"]["harmonic_centrality"]), 1.5 / scale)
                self.assertEqual(rows["isolated"]["mean_distance"], "")
                self.assertEqual(int(rows["isolated"]["reachable_count"]), 0)

    def test_distinct_float_distances(self):
        graph = nx.DiGraph()
        graph.add_weighted_edges_from([("a", "b", 1.0), ("a", "c", 1.000000001)])
        with tempfile.TemporaryDirectory() as directory:
            _, weighted = list(distance_files(graph, directory))
            with weighted.open(newline="") as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 2)
            self.assertEqual({float(r["distance"]) for r in rows}, {1.0, 1 / 1.000000001})

    def test_removal(self):
        import pandas as pd

        graph = nx.path_graph(["a", "b", "c", "d", "e"])
        nx.set_edge_attributes(graph, 1.0, "weight")
        metrics = pd.DataFrame({"node_id": list(graph), "betweenness": [0, 1, 2, 1, 0],
                                "community_id": [0, 0, 1, 1, 1]})
        params = {"seed": 42, "removal_fraction": .2, "removal_repeats": 0}
        rows = removal_experiment(graph, metrics, params)
        self.assertEqual([row["largest_after"] for row in rows], [2, 3])


if __name__ == "__main__":
    unittest.main()
