"""Read local sources and preserve coverage when constructing reuse targets."""
import json
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import TABLES, stage_data  # noqa: E402

STAGE = stage_data("03_reuse_methods")
SIGNALS = ("fork", "modified_fork", "derivative", "import_hit", "dependency_hit",
           "mention", "citation", "owner_commit")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_lines(path):
    with path.open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def name_key(value):
    value = (value or "").strip().rstrip("/").removesuffix(".git")
    if "://" in value:
        value = urlparse(value).path.strip("/")
    return value.casefold()


def sources():
    """Read the full graph repository list and the available observations."""
    return {
        "repositories": read_lines(TABLES / "graph_repositories.jsonl"),
        "ownership": read_json(TABLES / "repo_ownership.json"),
        "selection": set(read_json(STAGE / "selection.json")["repo_ids"]),
        "fork_lists": read_json(TABLES / "forks_by_repo.json"),
        "classified": read_json(STAGE / "forks_classified.json"),
        "comparisons": read_json(TABLES / "fork_compare.json"),
        "downstream": read_lines(STAGE / "code_downstream.jsonl"),
        "mentions": read_lines(TABLES / "mentions.jsonl"),
        "implements": read_lines(TABLES / "implements.jsonl"),
        "citations": read_lines(TABLES / "openalex_cited_by.jsonl"),
        "publications": read_lines(TABLES / "publications.jsonl"),
        "authored": read_lines(TABLES / "authored.jsonl"),
        "corpus": read_lines(TABLES / "corpus.jsonl"),
        "stars": read_json(STAGE / "star_history.json"),
    }


def indexed(rows, key):
    result = {}
    for row in rows:
        value = row[key]
        if value in result:
            raise ValueError(f"Duplicate {key}: {value}")
        result[value] = row
    return result


def signal_records(data):
    """Return snapshot labels and dated events separately. Unknown coverage stays null."""
    ids = indexed(data["repositories"], "id")
    lists = indexed(data["fork_lists"], "repo_id")
    downstream = indexed(data["downstream"], "repo_id")
    compares = {(r["repo_id"], name_key(r.get("fork_owner", "") + "/" +
                 (r.get("fork_name") or "").split("/")[-1])): r for r in data["comparisons"]
                if r.get("fork_owner") and r.get("fork_name")}
    classified = defaultdict(list)
    for row in data["classified"]:
        classified[row["repo_id"]].append(row)
    mentions = defaultdict(list)
    for row in data["mentions"]:
        if row.get("target_label") == "Repository":
            mentions[row["target_id"]].append(row)
    publications = indexed(data["publications"], "id")
    citations = defaultdict(list)
    for row in data["citations"]:
        for rid in row["source_repos"]:
            citations[rid].append(row)
    output = {}
    for rid in ids:
        listing = lists.get(rid, {})
        forks = listing.get("forks", [])
        complete = (listing.get("api_status") == 200 and listing.get("api_forks") == len(forks)
                    and len({f.get("id") for f in forks}) == len(forks))
        classified_rows = classified[rid]
        known = complete and len(classified_rows) == len(forks) and all(
            r.get("status") == 200 for r in classified_rows)
        commit_known = complete
        commit = False
        for fork in forks:
            key = name_key(f"{fork.get('owner', '')}/{(fork.get('name') or '').split('/')[-1]}")
            comp = compares.get((rid, key), {})
            commits = comp.get("commits") or []
            commit_known &= (comp.get("status") == 200 and comp.get("total_commits") == len(commits))
            commit |= any((c.get("login") or "").casefold() == (fork.get("owner") or "").casefold()
                          and bool(fork.get("owner")) for c in commits)
        query = downstream.get(rid)
        kinds = set((query or {}).get("queries", {}))
        hits = {kind for kind, group in (query or {}).get("queries", {}).items() if group.get("downstream")}
        relevant = [r for r in mentions[rid] if r.get("is_relevant") is True]
        labels = {
            "fork": 1 if forks else (0 if complete else None),
            "modified_fork": 1 if any(r.get("is_modified") for r in classified_rows) else (0 if known else None),
            "derivative": 1 if any(r.get("is_derivative") for r in classified_rows) else (0 if known else None),
            "owner_commit": 1 if commit else (0 if commit_known else None),
            "import_hit": 1 if hits & {"import", "from"} else (0 if {"import", "from"} <= kinds else None),
            "dependency_hit": 1 if hits & {"requirement", "pyproject"} else
                              (0 if {"requirement", "pyproject"} <= kinds else None),
            "mention": 1 if relevant else (None if any(r.get("is_relevant") is None for r in mentions[rid]) else 0),
            "citation": 1 if citations[rid] else None,
        }
        # The citation export omits successful empty queries, so absence cannot establish zero.
        events = defaultdict(list)
        for fork in forks:
            if fork.get("created_at"):
                events["fork"].append(fork["created_at"][:10])
        for row in classified_rows:
            if row.get("first_own_commit"):
                when = row["first_own_commit"][:10]
                if row.get("is_modified"):
                    events["modified_fork"].append(when)
                # A first owner commit dates activity, not the functional change.
                events["owner_commit"].append(when)
        for row in relevant:
            pub = publications.get(row.get("publication_id"), {})
            if pub.get("year"):
                events["mention"].append(f"{int(pub['year']):04d}-12-31")
        for row in citations[rid]:
            if row.get("year"):
                events["citation"].append(f"{int(row['year']):04d}-12-31")
        output[rid] = (labels, dict(events), {
            "fork": complete, "modified_fork": known, "owner_commit": commit_known,
            "mention": labels["mention"] is not None, "citation": False,
        })
    return output
