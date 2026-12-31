"""Build one snapshot row per graph repository and keep target coverage separate."""
import json
import re
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

import pandas as pd
from matrix_sources import SIGNALS, indexed, name_key, signal_records, sources

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import NEO4J, stage_data  # noqa: E402
from neo4j_client import snapshot_directory  # noqa: E402

OUT = stage_data("07_prediction")
GROUPS = {
    "scientometrics": ["publication_count", "publication_year_span", "citing_works"],
    "github": ["age_days", "stars", "forks", "upstream_commits"],
    "graph": ["author_degree_mean", "author_pagerank_mean", "author_betweenness_mean",
              "author_core_number_mean", "author_clustering_mean", "coauthor_density"],
    "people": ["authors", "developers", "intersection", "jaccard", "department_count",
               "itmo_author_share", "contact_mean"],
    "text": ["title_words", "description_words", "title_text"],
}


def snapshot_tables():
    snapshot = snapshot_directory().relative_to(NEO4J)
    graph = stage_data("02_graph_analytics") / snapshot
    manifest = json.loads((graph / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("snapshot") != snapshot.name:
        raise ValueError("Graph capture does not match the active snapshot")
    social = stage_data("05_social_analytics") / snapshot / "contacts_dataset.csv"
    return graph, social


def mean_or_none(values):
    values = [float(v) for v in values if pd.notna(v)]
    return sum(values) / len(values) if values else None


def team_features(graph, social):
    teams = pd.read_csv(graph / "repository_teams.csv", dtype={"repo_id": str})
    members = pd.read_csv(graph / "team_members.csv", dtype={"repo_id": str, "person_id": str})
    nodes = pd.read_csv(graph / "node_features.csv", dtype={"entity_id": str})
    authors = nodes[nodes.graph.eq("coauthors")].set_index("entity_id")
    if not authors.index.is_unique:
        raise ValueError("Duplicate coauthor entity IDs")
    contacts = pd.read_csv(social, dtype={"person_id": str}).set_index("person_id")
    if not contacts.index.is_unique:
        raise ValueError("Duplicate social person IDs")
    result = {}
    for row in teams.to_dict("records"):
        rid = row["repo_id"]
        part = members[members.repo_id.eq(rid)]
        part = part[part.author.astype(str).str.lower().isin(["true", "1"])]
        people = part.person_id.tolist()
        ids = authors.index.intersection(people)
        values = {f"author_{field}_mean": mean_or_none(authors.loc[ids, field])
                  for field in ("degree", "pagerank", "betweenness", "core_number", "clustering")}
        values.update({k: row.get(k) for k in
                       ("authors", "developers", "intersection", "jaccard", "department_count", "coauthor_density")})
        known = contacts.reindex(people)["itmo"].dropna().astype(str).str.lower()
        values["itmo_author_share"] = known.isin(["true", "1"]).mean() if len(known) else None
        values["contact_mean"] = mean_or_none(contacts.reindex(people)["contacts"])
        result[rid] = values
    return result


def build(data, teams, at):
    repos = indexed(data["repositories"], "id")
    ownership = indexed(data["ownership"], "id")
    pubs = indexed(data["publications"], "id")
    forks = indexed(data["fork_lists"], "repo_id")
    mongo = indexed(data.get("mongo_repositories", []), "id")
    corpus = {name_key(r.get("full_name")): r for r in data["corpus"] if r.get("full_name")}
    links = defaultdict(set)
    citing = defaultdict(set)
    for row in data["implements"]:
        links[row["repo_id"]].add(row["publication_id"])
    for row in data["citations"]:
        for rid in row["source_repos"]:
            citing[rid].add(row["citing_id"])
    signals = signal_records(data)
    from matrix_sources import STAGE, read_json

    from cache import digest
    manifest = STAGE / "repository_events" / "manifest.json"
    captures = {(r["repo_id"], r.get("kind")): r for r in (read_json(manifest) if manifest.exists() else [])}
    rows = []
    for rid, repo in sorted(repos.items()):
        meta = ownership.get(rid, {})
        listing = forks.get(rid, {})
        years = [int(pubs[p]["year"]) for p in links[rid] if p in pubs and pubs[p].get("year")]
        title = " ".join(str(pubs[p].get("title") or "") for p in sorted(links[rid]) if p in pubs).strip()
        labels = signals[rid][0]
        commit_capture = captures.get((rid, "commit"), {})
        metadata_path = STAGE / "repository_events" / digest(rid) / "repository.json"
        metadata = read_json(metadata_path) if manifest.exists() and metadata_path.exists() else {}
        fields = metadata.get("fields") or {}
        # The graph node stores import time; dated captures hold the real creation date.
        created = fields.get("created_at") or listing.get("created_at") or repo.get("created_at")
        age = (at - date.fromisoformat(created[:10])).days if created else None
        name = name_key(repo.get("url") or f"{meta.get('owner', '')}/{meta.get('name', '')}")
        description = (fields.get("description") or mongo.get(rid, {}).get("description")
                       or corpus.get(name, {}).get("description") or "")
        row = {
            "repo_id": rid, "name": name,
            "selected": int(rid in data["selection"]), "publication_count": len(links[rid]),
            "publication_year_span": max(years) - min(years) if years else None,
            "citing_works": len(citing[rid]) if citing[rid] or labels.get("citation") == 0 else None,
            "age_days": age, "stars": repo.get("stars_num"), "forks": repo.get("forks_num"),
            "upstream_commits": commit_capture.get("records") if commit_capture.get("complete") else None,
            "title_text": (title + " " + description).strip(),
            "description_words": len(re.findall(r"\w+", description)) if description else None, "title_words": len(re.findall(r"\w+", title)) if title else None,
            **teams.get(rid, {}),
            **{f"target_{k}": labels.get(k) for k in SIGNALS},
        }
        observed = [labels.get(k) for k in SIGNALS]
        row["target_any_signal"] = 1 if 1 in observed else (0 if all(v == 0 for v in observed) else None)
        rows.append(row)
    frame = pd.DataFrame(rows)
    for fields in GROUPS.values():
        for field in fields:
            if field not in frame:
                frame[field] = None
    return frame


def main():
    from dotenv import dotenv_values

    from config import ROOT

    # The collection date is a snapshot boundary, not a guessed current date.
    env = dotenv_values(ROOT / ".env")
    from os import environ
    through = environ.get("PAUK_OBSERVED_THROUGH") or env.get("PAUK_OBSERVED_THROUGH")
    if not through:
        raise ValueError("Set PAUK_OBSERVED_THROUGH")
    at = date.fromisoformat(through)
    graph, social = snapshot_tables()
    data = sources()
    frame = build(data, team_features(graph, social), at)
    OUT.mkdir(parents=True, exist_ok=True)
    frame.to_csv(OUT / "feature_matrix.csv", index=False)
    targets = [c for c in frame if c.startswith("target_")]
    coverage = [{"target": c, "known": int(frame[c].notna().sum()), "positive": int(frame[c].eq(1).sum()),
                 "negative": int(frame[c].eq(0).sum()), "total": len(frame)} for c in targets]
    pd.DataFrame(coverage).to_csv(OUT / "target_coverage.csv", index=False)
    (OUT / "feature_groups.json").write_text(json.dumps(GROUPS, indent=2), encoding="utf-8")
    print(f"Repository matrix: {len(frame)} rows, {frame.selected.sum()} selected")


if __name__ == "__main__":
    main()
