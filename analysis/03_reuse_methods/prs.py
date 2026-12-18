"""Collect every pull request opened into each upstream repository.

Grouping the upstream history by head owner finds contributions from all forks,
including those with no local commits. One paginated pass per upstream replaces
a separate filtered lookup per fork.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import TABLES  # noqa: E402


import json
from collections import defaultdict

import gh  # noqa: E402

DATA = TABLES


def head_owner(item: dict) -> str | None:
    head = item.get("head") or {}
    repo = head.get("repo") or {}
    login = (repo.get("owner") or {}).get("login")
    if login:
        return login
    label = head.get("label") or ""
    return label.split(":", 1)[0] if ":" in label else None


def main() -> None:
    rows = json.loads((DATA / "fork_compare.json").read_text(encoding="utf-8"))
    forks_by_upstream: dict[str, dict[str, str]] = defaultdict(dict)
    for row in rows:
        forks_by_upstream[row["upstream"]][row["fork_owner"]] = row["fork_name"]

    results = []
    for index, (upstream, fork_names) in enumerate(sorted(forks_by_upstream.items()), start=1):
        owner, repo = upstream.split("/", 1)
        key = f"upstream_pulls__{owner}__{repo}".lower()

        def fetch(owner=owner, repo=repo):
            pulls, pages = gh.paged(
                f"{gh.API}/repos/{owner}/{repo}/pulls", {"state": "all"}, limit=30
            )
            return {
                "status": 200 if pulls else 404,
                "pages": pages,
                "pulls": [
                    {
                        "number": item.get("number"),
                        "state": item.get("state"),
                        "merged_at": item.get("merged_at"),
                        "created_at": item.get("created_at"),
                        "title": item.get("title"),
                        "url": item.get("html_url"),
                        "head_owner": head_owner(item),
                    }
                    for item in pulls
                ],
            }

        record = gh.cached(key, fetch)
        grouped: dict[str, list[dict]] = defaultdict(list)
        for pull in record["pulls"]:
            if pull["head_owner"] in fork_names:
                grouped[pull["head_owner"]].append(pull)
        for fork_owner, fork_name in sorted(fork_names.items()):
            results.append({
                "upstream": upstream,
                "fork_owner": fork_owner,
                "fork_name": fork_name,
                "status": record["status"],
                "pages": record["pages"],
                "pulls": grouped.get(fork_owner, []),
            })
        print(
            f"[{index}/{len(forks_by_upstream)}] {upstream}: "
            f"{len(record['pulls'])} PR, pages={record['pages']}",
            flush=True,
        )

    (DATA / "fork_pulls.json").write_text(json.dumps(results, ensure_ascii=False), encoding="utf-8")
    with_prs = sum(1 for row in results if row["pulls"])
    print(f"upstreams: {len(results)} fork rows, {with_prs} with pull requests")


if __name__ == "__main__":
    main()
