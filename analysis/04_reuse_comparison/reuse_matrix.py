"""Cross-way reuse table for RQ2: forks, implements, mentions, citations.

One row per (repository, reusing publication) with a flag for the way that
found it, plus a repository-level overlap matrix printed to the console.
Reverse citations count as a confirmation of scientific application, never of code
use: a paper citing the source publication may not have run the program.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import csv
import json
from collections import defaultdict

from config import TABLES, stage_data  # noqa: E402

DATA = TABLES
OUT = stage_data("04_reuse_comparison")


def load_json(path: Path):
    return json.loads((path).read_text(encoding="utf-8"))


def load_lines(name: str) -> list[dict]:
    path = DATA / name
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def compute() -> dict:
    """Build the (repository, reusing publication) table and its overlaps."""
    selection = set(load_json(stage_data("03_reuse_methods") / "selection.json")["repo_ids"])
    forks = load_json(stage_data("03_reuse_methods") / "forks_classified.json")
    implements = load_lines("implements.jsonl")
    mentions = load_lines("mentions.jsonl")
    cited_path = DATA / "openalex_cited_by.jsonl"
    cited = load_lines("openalex_cited_by.jsonl") if cited_path.is_file() else []
    if not cited:
        print("warning: no openalex_cited_by.jsonl yet, citation column will be empty")

    publications = load_lines("publications.jsonl")
    doi_ids = defaultdict(set)
    for row in publications:
        if row.get("doi"):
            doi_ids[row["doi"].lower().removeprefix("https://doi.org/").removeprefix("http://doi.org/")].add(row["id"])
    ids = {row["id"] for row in publications}

    reuse_pairs: dict[tuple[str, str], dict[str, bool]] = defaultdict(
        lambda: {"changed_forks": False, "implements": False, "mentions": False, "cites": False, "cites_in_graph": False}
    )
    for row in implements:
        if row["repo_id"] in selection:
            reuse_pairs[(row["repo_id"], row["publication_id"])]["implements"] = True
    for row in mentions:
        if row["target_label"] == "Repository" and row["target_id"] in selection and row.get("is_relevant"):
            reuse_pairs[(row["target_id"], row["publication_id"])]["mentions"] = True
    for row in cited:
        for repo_id in row["source_repos"]:
            if repo_id in selection:
                matches = doi_ids.get((row.get("doi") or "").lower(), set())
                pub_id = row["citing_id"]
                if pub_id not in ids and len(matches) == 1:
                    pub_id = next(iter(matches))
                flags = reuse_pairs[(repo_id, pub_id)]
                flags["cites"] = True
                flags["cites_in_graph"] |= bool(row["in_graph"])

    repos: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for (repo_id, pub_id), flags in reuse_pairs.items():
        for way, hit in flags.items():
            if hit:
                repos[repo_id][way].add(pub_id)
    for row in forks:
        if row["repo_id"] in selection and row.get("is_modified"):
            repos[row["repo_id"]]["changed_forks"].add(row["fork_owner"])

    WAYS = ["changed_forks", "implements", "mentions", "cites", "cites_in_graph"]
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "reuse_matrix.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["repo_id", "publication_id", *WAYS])
        for (repo_id, pub_id), flags in sorted(reuse_pairs.items()):
            writer.writerow([repo_id, pub_id, *(int(flags[c]) for c in WAYS)])

    overlap = {a: {b: 0 for b in WAYS} for a in WAYS}
    for repo_flags in repos.values():
        present = [c for c in WAYS if repo_flags.get(c)]
        for a in present:
            for b in present:
                overlap[a][b] += 1

    with (OUT / "repository_reuse_counts.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["repo_id", "changed_fork_owners", *WAYS[1:]])
        for repo_id in sorted(selection):
            writer.writerow([repo_id, *(len(repos.get(repo_id, {}).get(way, ())) for way in WAYS)])

    with (OUT / "reuse_overlap.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["way_a", "way_b", "repositories"])
        writer.writerows((a, b, overlap[a][b]) for a in WAYS for b in WAYS)

    github_only = sum(
        1 for r in repos.values() if r.get("changed_forks") and not (r.get("mentions") or r.get("cites"))
    )
    science_only = sum(
        1 for r in repos.values() if (r.get("mentions") or r.get("cites")) and not r.get("changed_forks")
    )
    return {
        "selection": selection, "forks": forks, "reuse_pairs": reuse_pairs, "repos": repos,
        "overlap": overlap, "ways": WAYS, "github_only": github_only, "science_only": science_only,
    }


def main() -> None:
    """Console summary of the cross-way reuse matrix."""
    res = compute()
    print("reuse pairs:", len(res["reuse_pairs"]), "| repositories with any confirmation:", len(res["repos"]))
    print("\nrepos per way:")
    for c in res["ways"]:
        print(f"  {c}: {sum(1 for r in res['repos'].values() if r.get(c))}")
    print("\noverlap matrix (rows of repositories):")
    print("  " + " | ".join(f"{c[:12]:>12}" for c in res["ways"]))
    for a in res["ways"]:
        print(f"{a[:14]:>14} " + " | ".join(f"{res['overlap'][a][b]:>12}" for b in res["ways"]))
    print(f"\nchanged forks but no scientific confirmation: {res['github_only']} repositories")
    print(f"scientific confirmation but no changed forks: {res['science_only']} repositories")


if __name__ == "__main__":
    main()
