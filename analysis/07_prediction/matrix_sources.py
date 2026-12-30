"""Read local sources and preserve coverage when constructing reuse targets."""
import json
import sys
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from repository_rows import unique_repositories  # noqa: E402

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


def publication_departments():
    """Read publication dates and department links from the stage 01 snapshot."""
    from neo4j_client import snapshot_directory

    path = snapshot_directory() / "exports" / "01_descriptive_analytics" / "shared" / "relationships" / "PRODUCED_BY__1.jsonl"
    return [{"publication_id": r["from_id"], "department_id": r["to_id"]}
            for r in read_lines(path)] if path.exists() else []


def sources():
    """Read the full graph repository list and the available observations."""
    return {
        "repositories": unique_repositories(read_lines(TABLES / "graph_repositories.jsonl")),
        "mongo_repositories": read_lines(TABLES / "repositories.jsonl"),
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
        "publication_departments": publication_departments(),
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
    manifest_path = STAGE / "repository_events" / "manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else []
    captures = {(r["repo_id"], r.get("kind")): r for r in manifest}
    full_path = STAGE / "repository_events" / "fork_signals_manifest.json"
    full = {r["repo_id"]: r for r in (read_json(full_path) if full_path.exists() else [])}
    citation_path = STAGE / "citation_coverage.json"
    citation_rows = read_json(citation_path) if citation_path.exists() else []
    citation_sources = {r["source"]: r for r in citation_rows if r.get("dated_complete")}
    repo_pubs = defaultdict(set)
    for link in data["implements"]:
        repo_pubs[link["repo_id"]].add(link["publication_id"])
    from cache import digest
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
        queries = (query or {}).get("queries", {})
        hits = {kind for kind, group in queries.items() if group.get("downstream")}
        relevant = [r for r in mentions[rid] if r.get("is_relevant") is True]
        citation_known = bool(repo_pubs[rid]) and repo_pubs[rid] <= citation_sources.keys()
        labels = {
            "fork": 1 if forks else (0 if complete else None),
            "modified_fork": 1 if any(r.get("is_modified") for r in classified_rows) else (0 if known else None),
            "derivative": 1 if any(r.get("is_derivative") for r in classified_rows) else (0 if known else None),
            "owner_commit": 1 if commit else (0 if commit_known else None),
            "import_hit": 1 if hits & {"import", "from"} else (0 if all(queries.get(k, {}).get("complete", False) for k in ("import", "from")) else None),
            "dependency_hit": 1 if hits & {"requirement", "pyproject"} else
                              (0 if all(queries.get(k, {}).get("complete", False) for k in ("requirement", "pyproject")) else None),
            "mention": 1 if relevant else (None if any(r.get("is_relevant") is None for r in mentions[rid]) else 0),
            "citation": 1 if citations[rid] else (0 if citation_known else None),
        }
        cap = captures.get((rid, "fork"), {})
        if cap.get("complete"):
            labels["fork"] = int(cap["records"] > 0)
            complete = True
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
        if rid in full:
            detail = read_json(STAGE / "repository_events" / digest(rid) / "fork_signals.json")
            if detail["capture"] != full[rid]["capture"]:
                raise ValueError(f"Fork capture mismatch: {rid}")
            for signal, field in (("modified_fork", "modified"), ("derivative", "derivative")):
                hit = any(f.get(field) for f in detail["forks"])
                labels[signal] = 1 if hit else (0 if detail["complete"] else None)
                events[signal] = [f["first_own_commit"][:10] for f in detail["forks"]
                                  if f.get(field) and f.get("first_own_commit")]
            known = detail["complete"]
            events["owner_commit"] = [f["first_own_commit"][:10] for f in detail["forks"]
                                      if f.get("first_own_commit")]
            labels["owner_commit"] = 1 if events["owner_commit"] else (0 if known else None)
            commit_known = known
            # A functional change has no exact date in the comparison response.
        for row in relevant:
            pub = publications.get(row.get("publication_id"), {})
            if pub.get("year"):
                events["mention"].append(f"{int(pub['year']):04d}-12-31")
        for row in citations[rid]:
            if row.get("year"):
                events["citation"].append(f"{int(row['year']):04d}-12-31")
        output[rid] = (labels, dict(events), {
            "fork": complete, "modified_fork": known, "owner_commit": commit_known,
            "mention": labels["mention"] is not None, "citation": citation_known,
        })
    return output
