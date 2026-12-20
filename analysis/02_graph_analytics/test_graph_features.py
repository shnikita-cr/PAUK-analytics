import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
from graph_cache import operation_directory
from graph_features import node_features, repository_features


class FeatureTest(unittest.TestCase):
    def test_features(self):
        metrics = pd.DataFrame([{'graph': 'coauthors', 'node_id': n, 'degree': d,
                                 'community_id': 0, 'component_id': 0} for n, d in [('a', 1), ('b', 3)]])
        nodes = node_features(metrics, pd.DataFrame())
        self.assertEqual(nodes.community_size.tolist(), [2, 2])
        data = SimpleNamespace(repo_authors={'r': {'a', 'b'}}, developers={'r': {'b'}})
        result = repository_features(data, [{'node_id': 'r', 'stars_num': 10}], nodes)
        self.assertEqual(result.coauthors_union_degree_mean.iloc[0], 2)
        self.assertEqual(result.coauthors_developers_degree_mean.iloc[0], 3)
        self.assertNotIn('stars_num', result)
        self.assertFalse(result.eligible_for_prediction.iloc[0])

    def test_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / 'old' / 'shared' / ('a' * 64) / 'clustering.json'
            source.parent.mkdir(parents=True)
            source.write_text('{}')
            target = operation_directory(root)
            self.assertEqual((target / ('a' * 64) / source.name).read_text(), '{}')
            self.assertEqual(operation_directory(root), target)


if __name__ == '__main__':
    unittest.main()
