"""Cross-channel reuse table for RQ2: forks, implements, mentions, citations.

One row per (repository, consumer publication) with a flag for the channel
that found it, plus a repository-level overlap matrix printed to the console.
Reverse citations are treated as evidence of scientific uptake, never of code
use: a paper citing the source publication may not have run the program.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
OUT = DATA / "out"


def load_json(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def load_lines(name: str) -> list[dict]:
    path = DATA / name
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    population = set(load_json("population.json")["repo_ids"])
    forks = load_json("forks_classified.json")
    implements = load_lines("implements.jsonl")
    mentions = load_lines("mentions.jsonl")
    cited_path = DATA / "openalex_cited_by.jsonl"
    cited = load_lines("openalex_cited_by.jsonl") if cited_path.is_file() else []
    if not cited:
        print("warning: no openalex_cited_by.jsonl yet, citation column will be empty")

    consumers: dict[tuple[str, str], dict[str, bool]] = defaultdict(
        lambda: {"implements": False, "mentions": False, "cites": False, "cites_in_graph": False}
    )
    for row in implements:
        if row["repo_id"] in population:
            consumers[(row["repo_id"], row["publication_id"])]["implements"] = True
    for row in mentions:
        if row["target_label"] == "Repository" and row["target_id"] in population and row.get("is_relevant"):
            consumers[(row["target_id"], row["publication_id"])]["mentions"] = True
    for row in cited:
        for repo_id in row["source_repos"]:
            if repo_id in population:
                flags = consumers[(repo_id, row["citing_id"])]
                flags["cites"] = True
                flags["cites_in_graph"] = bool(row["in_graph"])

    repos: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for (repo_id, pub_id), flags in consumers.items():
        for channel, hit in flags.items():
            if hit:
                repos[repo_id][channel].add(pub_id)
    for row in forks:
        if row["repo_id"] in population and row.get("is_modified"):
            repos[row["repo_id"]]["changed_forks"].add(row["fork_owner"])

    channels = ["changed_forks", "implements", "mentions", "cites", "cites_in_graph"]
    with (OUT / "reuse_consumers.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["repo_id", "consumer_id", *channels])
        for (repo_id, consumer), flags in sorted(consumers.items()):
            writer.writerow([repo_id, consumer, *(int(flags[c]) for c in channels[:4]), int(flags["cites_in_graph"])])

    overlap = {a: {b: 0 for b in channels} for a in channels}
    for repo_channels in repos.values():
        present = [c for c in channels if repo_channels.get(c)]
        for a in present:
            for b in present:
                overlap[a][b] += 1

    print("consumer rows:", len(consumers), "| repositories with any channel:", len(repos))
    print("\nrepos per channel:")
    for c in channels:
        print(f"  {c}: {sum(1 for r in repos.values() if r.get(c))}")
    print("\nchannel overlap matrix (rows of repositories):")
    print("  " + " | ".join(f"{c[:12]:>12}" for c in channels))
    for a in channels:
        print(f"{a[:14]:>14} " + " | ".join(f"{overlap[a][b]:>12}" for b in channels))

    github_only = sum(
        1 for r in repos.values() if r.get("changed_forks") and not (r.get("implements") or r.get("mentions") or r.get("cites"))
    )
    science_only = sum(1 for r in repos.values() if (r.get("implements") or r.get("mentions")) and not r.get("changed_forks"))
    print(f"\nchanged forks but no scientific channel: {github_only} repositories")
    print(f"scientific channel but no changed forks: {science_only} repositories")


if __name__ == "__main__":
    main()
