"""Check permutation mechanics, folds, exclusions and leak sets on synthetic frames."""
import unittest

import numpy as np
import pandas as pd
from importance import (
    citation_regression_importance,
    excluded_fields,
    feature_set_evaluation,
    importance_items,
    permutation_importance,
    permuted,
    snapshot_folds,
    temporal_folds,
    usable_fields,
)
from sklearn.model_selection import StratifiedKFold

GRAPH_COLS = ["graph_degree_mean", "graph_pagerank_mean", "graph_betweenness_mean",
              "graph_core_mean", "graph_clustering_mean", "team_density", "community_entropy"]


def temporal_frame(seed=7, years=(2021, 2022, 2023), per_year=60):
    """Repos whose fork label follows a graph-degree signal plus noise."""
    rng = np.random.default_rng(seed)
    rows = []
    for year in years:
        for i in range(per_year):
            degree = rng.normal(2, 1)
            target = int(degree + rng.normal(0, 0.5) > 2.5)
            rows.append({"repo_id": f"r{year}_{i}", "year": year,
                         "age_years": rng.integers(1, 10),
                         "forks_to_year": rng.integers(0, 30),
                         "graph_degree_mean": degree,
                         "publication_count": rng.integers(0, 5),
                         "title_text": "alpha beta gamma" if target else "delta epsilon zeta",
                         "target_fork": target,
                         "target_citation": int(rng.random() < 0.3)})
    return pd.DataFrame(rows)


class PermutationTests(unittest.TestCase):
    def test_permuted_is_a_permutation_and_keeps_rows_aligned(self):
        frame = pd.DataFrame({"a": np.arange(10), "b": np.arange(10) * 2})
        result = permuted(frame, ["a", "b"], 42)
        order = np.random.default_rng(42).permutation(10)
        self.assertCountEqual(result.a, frame.a)
        self.assertTrue(np.array_equal(result.a.to_numpy(), frame.a.to_numpy()[order]))
        self.assertTrue(np.array_equal(result.b.to_numpy(), frame.b.to_numpy()[order]))

    def test_temporal_folds_do_not_leak(self):
        folds = list(temporal_folds(temporal_frame(), "target_fork"))
        self.assertTrue(folds)
        for fold, train, test in folds:
            self.assertEqual(fold, str(test.year.iloc[0]))
            self.assertTrue((train.year < test.year.iloc[0]).all())

    def test_snapshot_folds_match_model_evaluation(self):
        frame = temporal_frame()
        expected = list(StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
                         .split(frame, frame.target_fork))
        got = [(tr, te) for _, tr, te in snapshot_folds(frame, "target_fork")]
        self.assertEqual(len(got), len(expected))
        for (etr, ete), (gtr, gte) in zip(expected, got, strict=True):
            self.assertTrue(np.array_equal(frame.index[etr], gtr.index))
            self.assertTrue(np.array_equal(frame.index[ete], gte.index))

    def test_permutation_separates_signal_from_noise(self):
        result = permutation_importance(
            temporal_frame(), {"G": ["graph_degree_mean"], "GH": ["forks_to_year", "age_years"]},
            models=("logistic",), permute_seeds=(42, 43))
        drops = result.groupby("item").ap_drop.mean()
        self.assertGreater(drops["graph_degree_mean"], 0.05)
        self.assertGreater(drops["graph_degree_mean"], drops["forks_to_year"])

    def test_importance_items_include_groups_and_bundle(self):
        frame = pd.DataFrame({"topic_profile": ["{}"], "topic_count": [1],
                              "department_topic_profile": ["{}"]})
        items = importance_items(frame, {"TOPIC": ["topic_profile", "topic_count",
                                                 "department_topic_profile"]})
        names = {name for name, _, _ in items}
        self.assertIn("TOPIC_PROFILES", names)
        self.assertIn("TOPIC", names)


class SetTests(unittest.TestCase):
    def test_excluded_fields_mirror_model_evaluation(self):
        self.assertEqual(excluded_fields("target_fork", False), {"forks"})
        self.assertEqual(excluded_fields("target_citation", False), {"citing_works"})
        self.assertEqual(excluded_fields("target_any_signal", False), {"forks", "citing_works"})
        self.assertEqual(excluded_fields("target_fork", True), set())

    def test_usable_fields_drops_empty_text(self):
        self.assertNotIn("title_text", usable_fields(pd.DataFrame({"title_text": ["", ""]}),
                                                     ["title_text"]))
        self.assertIn("title_text", usable_fields(pd.DataFrame({"title_text": ["alpha beta"]}),
                                                  ["title_text"]))

    def test_feature_sets_exclude_the_right_fields(self):
        result = feature_set_evaluation(
            temporal_frame(),
            {"ALL": ["graph_degree_mean", "forks_to_year"],
             "ALL_without_forks": ["graph_degree_mean"]},
            models=("logistic",))
        self.assertEqual(set(result.features), {"ALL", "ALL_without_forks"})
        self.assertEqual(set(result.loc[result.features.eq("ALL"), "columns"].iloc[0].split(",")),
                         {"graph_degree_mean", "forks_to_year"})
        self.assertEqual(set(result.loc[result.features.eq("ALL_without_forks"), "columns"].iloc[0].split(",")),
                         {"graph_degree_mean"})

    def test_snapshot_excludes_forks_for_fork_targets(self):
        frame = temporal_frame()
        frame["forks"] = 3
        result = feature_set_evaluation(
            frame,
            {"ALL": ["forks", "graph_degree_mean"]},
            models=("logistic",), folds=snapshot_folds, temporal=False)
        fork_rows = result[result.target.eq("target_fork")]
        self.assertTrue(fork_rows["columns"].eq("graph_degree_mean").all())
        cited = result[result.target.eq("target_citation")]
        self.assertTrue(cited["columns"].str.contains("forks").all())


class CitationTests(unittest.TestCase):
    def test_citation_regression_importance_runs(self):
        rng = np.random.default_rng(3)
        papers = pd.DataFrame({
            "publication_id": [f"p{i}" for i in range(30)],
            "year": np.tile([2021, 2022, 2023], 10),
            "prior_citations": rng.integers(0, 5, 30),
            "author_papers": rng.integers(1, 4, 30),
            "gh_stars": rng.integers(0, 20, 30),
            "gh_forks": rng.integers(0, 5, 30),
            "gh_commits": rng.integers(0, 50, 30),
            "next_year_citations": rng.integers(0, 10, 30)})
        temporal = pd.DataFrame({col: rng.random(30) for col in GRAPH_COLS})
        temporal["repo_id"] = [f"r{i % 10}" for i in range(30)]
        temporal["year"] = np.tile([2021, 2022, 2023], 10)
        links = pd.DataFrame({"publication_id": papers.publication_id,
                              "repo_id": [f"r{i % 10}" for i in range(30)]})
        result = citation_regression_importance(papers, temporal, links)
        self.assertFalse(result.empty)
        self.assertTrue(np.isfinite(result.mae_change).all())
        self.assertEqual(set(result.model), {"ridge", "boosting"})
        self.assertIn("GRAPH", set(result.item))
        self.assertTrue(result.loc[result.item.eq("GRAPH"), "item_type"].eq("group").all())


if __name__ == "__main__":
    unittest.main()
