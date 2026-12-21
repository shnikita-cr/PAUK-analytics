import tempfile
import unittest
from pathlib import Path

import pandas as pd
from graph_cache import operation_directory
from graph_features import node_features


class FeatureTest(unittest.TestCase):
    def test_features(self):
        metrics = pd.DataFrame([{'graph': 'coauthors', 'node_id': n, 'degree': d,
                                 'community_id': 0, 'component_id': 0} for n, d in [('a', 1), ('b', 3)]])
        nodes = node_features(metrics, pd.DataFrame())
        self.assertEqual(nodes.community_size.tolist(), [2, 2])
        self.assertEqual(nodes.component_size.tolist(), [2, 2])
        self.assertTrue(nodes.hops_mean_distance.isna().all())
        self.assertNotIn('eligible_for_prediction', nodes)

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
