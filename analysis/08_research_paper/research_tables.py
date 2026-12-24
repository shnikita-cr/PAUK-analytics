"""Build current research tables from stage-specific analytical results."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from scipy.stats import false_discovery_control, spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import NEO4J, TABLES, stage_data  # noqa: E402
from neo4j_client import snapshot_directory  # noqa: E402

OUT = stage_data("08_research_paper")
METRICS = ["degree", "strength", "pagerank", "betweenness", "core_number", "clustering",
           "hops_mean_distance", "hops_reachable_ratio", "inverse_weight_mean_distance"]


def selected_graph(teams, nodes, selected):
    subset = teams[teams.repo_id.isin(selected)].copy()
    for graph in ("repositories_authors", "repositories_developers"):
        current = nodes[nodes.graph.eq(graph)][["entity_id", *METRICS]].copy()
        current = current.rename(columns={"entity_id": "repo_id", **{c: f"{graph}_{c}" for c in METRICS}})
        subset = subset.merge(current, on="repo_id", how="left", validate="one_to_one")
    return pd.DataFrame({"repo_id": sorted(selected)}).merge(subset, on="repo_id", how="left",
                                                            validate="one_to_one")


def popularity_citations(result, cited):
    counts = {}
    for record in cited:
        for repo_id in record["source_repos"]:
            counts.setdefault(repo_id, set()).add(record["citing_id"])
    table = result.copy()
    # A zero requires a known successful source query; the existing citation export
    # has no coverage manifest for zero-result queries. Keep those counts missing.
    table["observed_citing_works"] = table.repo_id.map({rid: len(ids) for rid, ids in counts.items()})
    rows = []
    for field in ("stars_num", "forks_num", "authors", "developers", "author_developer_share_pct",
                  "repositories_authors_degree", "repositories_developers_degree"):
        pairs = table[[field, "observed_citing_works"]].dropna()
        if len(pairs) >= 3 and pairs[field].nunique() > 1 and pairs.observed_citing_works.nunique() > 1:
            rho, p_value = spearmanr(pairs[field], pairs.observed_citing_works)
        else:
            rho, p_value = None, None
        rows.append({"predictor": field, "n": len(pairs), "spearman": rho, "p_value": p_value})
    stats = pd.DataFrame(rows)
    valid = stats.p_value.notna()
    stats["p_fdr"] = float("nan")
    if valid.any():
        stats.loc[valid, "p_fdr"] = false_discovery_control(stats.loc[valid, "p_value"].astype(float))
    return table, stats


def paired_ablation(metrics):
    table = metrics[metrics.features.isin(["popularity", "popularity_activity", "popularity_science", "all"])]
    wide = table.pivot(index=["test_year", "model"], columns="features", values="average_precision").reset_index()
    if wide.empty:
        return wide
    return wide.assign(
        science_delta=wide["all"] - wide["popularity_activity"],
        activity_delta=wide["all"] - wide["popularity_science"],
        combined_delta=wide["all"] - wide["popularity"],
    )


def main():
    snapshot = snapshot_directory().relative_to(NEO4J)
    graph = stage_data("02_graph_analytics") / snapshot
    manifest = json.loads((graph / "manifest.json").read_text(encoding="utf-8"))
    if manifest["snapshot"] != snapshot.name or manifest["time_basis"] != "snapshot":
        raise ValueError("Graph capture mismatch")
    selected = set(json.loads((stage_data("03_reuse_methods") / "selection.json").read_text(
        encoding="utf-8"))["repo_ids"])
    teams = pd.read_csv(graph / "repository_teams.csv", dtype={"repo_id": str})
    nodes = pd.read_csv(graph / "node_features.csv", dtype={"entity_id": str})
    result = selected_graph(teams, nodes, selected)
    OUT.mkdir(parents=True, exist_ok=True)
    result.to_csv(OUT / "selected_repository_graph.csv", index=False)
    with (TABLES / "openalex_cited_by.jsonl").open(encoding="utf-8") as stream:
        cited = [json.loads(line) for line in stream if line.strip()]
    citation_table, citation_stats = popularity_citations(result, cited)
    citation_table.to_csv(OUT / "repository_citation_comparison.csv", index=False)
    citation_stats.to_csv(OUT / "popularity_citation_correlations.csv", index=False)
    status = {"graph_capture": str(snapshot), "graph_time_basis": "snapshot",
              "selected_repositories": len(selected), "matched_graph_repositories": int(result.node_id.notna().sum())}
    for stage, filename in (
        ("04_reuse_comparison", "benchmark_metrics.csv"),
        ("06_statistical_validation", "reuse_threshold_sensitivity.csv"),
        ("07_prediction", "temporal_metrics.csv"),
        ("05_social_analytics", str(snapshot / "correlations.csv")),
    ):
        path = stage_data(stage) / filename
        status[stage] = {"file": filename, "exists": path.is_file()}
        if path.is_file() and stage == "07_prediction":
            try:
                metrics = pd.read_csv(path)
            except pd.errors.EmptyDataError:
                status[stage]["evaluated_years"] = 0
            else:
                if not metrics.empty:
                    paired_ablation(metrics).to_csv(OUT / "temporal_ablation.csv", index=False)
                else:
                    (OUT / "temporal_ablation.csv").unlink(missing_ok=True)
                status[stage]["evaluated_years"] = int(metrics.test_year.nunique())
    (OUT / "research_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    print(OUT / "research_status.json")


if __name__ == "__main__":
    main()
