"""Check graph reuse, dated topic context and percentage exports."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import networkx as nx
import pandas as pd
from historical_graph import annual_features, graph_key
from stage02_metrics import load_stage02

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from metric_percentages import percentage_table  # noqa: E402


class ValidationTests(unittest.TestCase):
    def test_department_and_author_cutoff(self):
        data = {
            "repositories": [{"id": "r"}],
            "publications": [{"id": "p", "year": 2020, "fields": ["Math"]},
                             {"id": "q", "year": 2022, "fields": ["Physics"]}],
            "authored": [{"publication_id": p, "person_id": "a"} for p in ("p", "q")],
            "implements": [{"repo_id": "r", "publication_id": "p"}],
            "publication_departments": [{"publication_id": p, "department_id": "d"} for p in ("p", "q")],
        }
        frames = dict(annual_features(data, [2020, 2022]))
        first, last = (frames[y].iloc[0] for y in (2020, 2022))
        self.assertEqual(json.loads(first.department_topic_profile), {"Math": 1})
        self.assertEqual(json.loads(last.department_topic_profile), {"Math": .5, "Physics": .5})
        self.assertEqual(json.loads(first.author_topic_profile), {"Math": 1})

    def test_stage02_signature(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.json").write_text(json.dumps({"networkx": nx.__version__, "parameters": {"seed": 42, "baseline_resolution": 1}}))
            pd.DataFrame([{"graph": "coauthors_fractional", "node_id": node, "entity_id": node,
                           "degree": 1, "strength": 1, "pagerank": .5, "core_number": 1, "betweenness": 0,
                           "clustering": 0, "community_id": 0, "hops_mean_distance": 1,
                           "hops_reachable_ratio": 1} for node in ("a", "b")]).to_csv(
                               root / "node_features.csv", index=False)
            pd.DataFrame([{"graph": "coauthors_fractional", "source_id": "a", "target_id": "b",
                           "weight": 1.}]).to_csv(root / "edges.csv", index=False)
            graph = nx.Graph()
            graph.add_edge("a", "b", weight=1.)
            signature, metrics = load_stage02(root, graph_key)
            self.assertEqual(signature, graph_key(graph))
            self.assertEqual(metrics.loc["a", "mean_hops"], 1)
            graph["a"]["b"]["weight"] = 2.
            self.assertNotEqual(signature, graph_key(graph))

    def test_percentages(self):
        frame = percentage_table(pd.DataFrame({"average_precision": [.42], "mean_ap_delta": [.03]}))
        self.assertEqual(frame.average_precision_pct.iloc[0], 42)
        self.assertEqual(frame.mean_ap_delta_pp.iloc[0], 3)


if __name__ == "__main__":
    unittest.main()
