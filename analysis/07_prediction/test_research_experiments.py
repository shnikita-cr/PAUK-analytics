"""Check annual graph boundaries, topic weights and model evaluation."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

import networkx as nx
import pandas as pd
from historical_graph import annual_features, topic_profile
from research_experiments import evaluate_experiments, fields_for, scores_for


def data():
    return {
        "repositories": [{"id": "r"}, {"id": "s"}],
        "publications": [{"id": "p", "year": 2020, "fields": ["AI", "Math"]},
                         {"id": "q", "year": 2022, "fields": ["Physics"]}],
        "authored": [{"publication_id": "p", "person_id": "a"},
                     {"publication_id": "p", "person_id": "b"},
                     {"publication_id": "q", "person_id": "b"},
                     {"publication_id": "q", "person_id": "c"}],
        "implements": [{"repo_id": "r", "publication_id": "p"},
                       {"repo_id": "s", "publication_id": "q"}],
    }


class ResearchTests(unittest.TestCase):
    def test_graph_and_cache_respect_year(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = [(year, frame, set(graph)) for year, frame, graph, *_ in
                      annual_features(data(), [2020, 2022], Path(tmp), include_graph=True)]
            self.assertEqual(set(result[0][2]), {"a", "b"})
            self.assertEqual(set(result[1][2]), {"a", "b", "c"})
            self.assertTrue(pd.isna(result[0][1].set_index("repo_id").loc["s", "graph_degree_mean"]))
            self.assertEqual(result[1][1].set_index("repo_id").loc["s", "graph_degree_mean"], 1.5)
            files = list(Path(tmp).glob("*.csv"))
            self.assertEqual(len(files), 2)
            times = {p: p.stat().st_mtime_ns for p in files}
            list(annual_features(data(), [2020, 2022], Path(tmp)))
            self.assertEqual(times, {p: p.stat().st_mtime_ns for p in files})

    def test_topics(self):
        profile = topic_profile([{"fields": ["AI", "Math"]}, {"fields": ["AI"]}, {}])
        import json

        self.assertEqual(json.loads(profile["topic_profile"]), {"AI": .75, "Math": .25})
        self.assertAlmostEqual(profile["topic_coverage"], 2 / 3)

    def test_common_folds(self):
        frame = pd.DataFrame([{"repo_id": str(i), "year": year, "age_years": i,
                               "title_text": "machine learning" if i else "math",
                               "target_fork": i % 2} for year in (2020, 2021, 2022) for i in range(6)])
        metrics, predictions, _ = evaluate_experiments(frame, models=("logistic",), sets=("GH", "GH+T"))
        self.assertEqual(set(metrics.fold), {"2021", "2022"})
        self.assertEqual(len(predictions[predictions.features.eq("GH")]), 12)
        self.assertIn("graph_degree_mean", fields_for("G"))
        self.assertEqual(scores_for(pd.Series([0, 1]), [.2, .8], .5)["f1"], 1)

    @unittest.skipUnless(importlib.util.find_spec("torch"), "GraphSAGE extra")
    def test_graphsage_forward(self):
        import torch
        from gnn_experiment import network, save_snapshot, tensor_graph

        graph = nx.Graph()
        graph.add_edge("a", "b", weight=1.)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            save_snapshot(path, graph, {"p": {}}, {"p": {"a", "b"}},
                          {"r": {"p"}}, ["r"])
            adj, pool, x, _ = tensor_graph(path, torch, "cpu")
            logits = network(torch, 0)(adj, pool, x, torch.empty((1, 0)), torch.tensor([0]))
            self.assertEqual(tuple(logits.shape), (1,))
            logits.sum().backward()

    @unittest.skipUnless(importlib.util.find_spec("torch"), "GraphSAGE extra")
    def test_graphsage_training(self):
        import torch
        from gnn_experiment import run_target, save_snapshot

        graph = nx.Graph()
        graph.add_edge("a", "b", weight=1.)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for year in (2020, 2021, 2022):
                save_snapshot(root / str(year), graph, {"p": {}}, {"p": {"a", "b"}},
                              {"r": {"p"}, "s": set()}, ["r", "s"])
            frame = pd.DataFrame([{"repo_id": rid, "year": year, "target_fork": label}
                                  for year in (2020, 2021, 2022) for rid, label in (("r", 1), ("s", 0))])
            metrics, predictions = run_target(frame, "target_fork", "GNN-G", 42, root, torch, "cpu", 1)
            self.assertEqual(len(metrics), 2)
            self.assertEqual(len(predictions), 4)


if __name__ == "__main__":
    unittest.main()
