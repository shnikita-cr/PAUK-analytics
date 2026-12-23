"""Parallel exact Brandes and legacy prefix checkpoint compatibility."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import networkx as nx
from graph_metrics import exact_betweenness


class ParallelBrandesTest(unittest.TestCase):
    def test_resume_legacy_prefix(self):
        for graph in (nx.cycle_graph(70), nx.cycle_graph(70, create_using=nx.DiGraph)):
            graph.add_node(100)
            for a, b in graph.edges:
                graph[a][b]['distance'] = 1.0 if a % 3 else 0.5
            nodes = list(graph)
            digest = hashlib.sha256()
            digest.update(repr((nx.__version__, graph.is_directed(), nodes)).encode())
            for a, b, edge in graph.edges(data=True):
                digest.update(repr((a, b, edge['distance'])).encode())
            prefix = nx.betweenness_centrality_subset(graph, nodes[:32], nodes, normalized=True, weight='distance')
            expected = nx.betweenness_centrality(graph, weight='distance')
            with tempfile.TemporaryDirectory() as cache:
                path = Path(cache) / f'betweenness-{digest.hexdigest()}.json'
                path.write_text(json.dumps({'offset': 32, 'scores': list(prefix.values())}))
                actual = exact_betweenness(graph, cache, workers=2)
                self.assertEqual(json.loads(path.read_text())['offset'], len(nodes))
                for node in nodes:
                    self.assertAlmostEqual(actual[node], expected[node], places=12)
                self.assertEqual(actual, exact_betweenness(graph, cache, workers=2))


if __name__ == '__main__':
    unittest.main()
