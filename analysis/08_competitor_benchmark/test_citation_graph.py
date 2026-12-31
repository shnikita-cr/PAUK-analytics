import unittest

import pandas as pd
from citation_graph import GRAPH, attach


class CitationGraphTests(unittest.TestCase):
    def test_join_uses_exact_year(self):
        papers = pd.DataFrame([{"publication_id": "p", "year": 2020}])
        links = pd.DataFrame([{"publication_id": "p", "repo_id": "r"}])
        annual = pd.DataFrame([{"repo_id": "r", "year": year, **dict.fromkeys(GRAPH, year)}
                               for year in (2020, 2021)])
        self.assertEqual(attach(papers, annual, links).iloc[0].graph_degree_mean, 2020)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            attach(papers, pd.concat([annual, annual]), links)
