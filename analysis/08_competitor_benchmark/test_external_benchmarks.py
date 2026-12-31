import unittest

import pandas as pd
from gitscholar_external import historical_graph


class ExternalGraphTests(unittest.TestCase):
    def test_prior_coauthors_exclude_self_and_future(self):
        authors = pd.DataFrame([
            {"corpusid": 1, "author": 10, "year": 2019},
            {"corpusid": 1, "author": 20, "year": 2019},
            {"corpusid": 2, "author": 10, "year": 2020},
            {"corpusid": 2, "author": 30, "year": 2020},
        ])
        result = historical_graph(authors, 2020, [10, 30]).set_index("author")
        self.assertEqual(result.loc[10, "degree"], 1)
        self.assertEqual(result.loc[30, "degree"], 0)
        self.assertEqual(result.loc[10, "strength"], 1)
