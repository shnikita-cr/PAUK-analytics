"""Downstream projects by code search: imports (stage 3.2) and declarations (3.3).

For every Python project in the selection the script asks GitHub code search
who imports the module and who declares the package as a dependency. One query
is issued once even when several repositories share a module name. Searches
have a stricter rate limit than the rest of the API, hence the sleep.

The dependency-graph API endpoint of GitHub was retired (it answers 404 for
every repository as of 2026-12-17), so code search over requirement files is
the remaining way to see declared dependencies.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import json
import re
import time

import requests

import gh  # noqa: E402
from config import TABLES, stage_data  # noqa: E402

OUT = stage_data("03_reuse_methods")
SLEEP = 7
HEADERS = {
    "Authorization": f"Bearer {gh.TOKEN}",
    "Accept": "application/vnd.github+json",
    "User-Agent": "pauk-analytics",
}


def repo_name(url: str) -> str | None:
    m = re.match(r"https://github\.com/([^/]+)/([^/#?]+)", url or "")
    return f"{m.group(1)}/{m.group(2).removesuffix('.git')}" if m else None


def module_names(full: str, package: str | None) -> list[str]:
    base = (package or full.split("/")[1]).lower()
    out = []
    for v in (base, base.replace("-", "_"), base.replace(".", "_"), base.replace(".", "-")):
        if re.fullmatch(r"[a-z][a-z0-9_-]{2,}", v) and v not in out:
            out.append(v)
    return out[:3]


def search(q: str) -> tuple[int, list[dict], bool]:
    status = 0
    for _ in range(3):
        try:
            r = requests.get(
                "https://api.github.com/search/code", params={"q": q, "per_page": 100},
                headers=HEADERS, timeout=60,
            )
        except requests.RequestException:
            time.sleep(30)
            continue
        status = r.status_code
        if status in (403, 429):
            time.sleep(int(r.headers.get("retry-after") or 30))
            continue
        if not r.ok:
            return status, [], False
        payload = r.json()
        items = payload.get("items") or []
        complete = not payload.get("incomplete_results", True) and payload.get("total_count") == len(items)
        return status, items, complete
    return status, [], False


def main() -> None:
    sel = json.loads(((stage_data("03_reuse_methods") / "selection.json")).read_text(encoding="utf-8"))
    packages = {r["repo_id"]: r.get("package")
                for r in json.loads(((stage_data("03_reuse_methods") / "pypi_names.json")).read_text(encoding="utf-8"))}
    graph = {}
    for line in (TABLES / "graph_repositories.jsonl").open(encoding="utf-8"):
        row = json.loads(line)
        graph[row["id"]] = row
    corpus = set(sel["repo_ids"])
    forks = json.loads(((stage_data("03_reuse_methods") / "forks_classified.json")).read_text(encoding="utf-8"))
    fork_names = set()
    for f in forks if isinstance(forks, list) else forks.values():
        name = f.get("fork_url") or f"{f.get('fork_owner', '')}/{f.get('fork_name', '')}"
        m = re.search(r"github\.com/([^/]+/[^/#?]+)", name)
        fork_names.add((m.group(1) if m else name).lower().removesuffix(".git"))

    rows = []
    seen_queries: dict[str, tuple[int, list[dict], bool]] = {}
    for repo_id in sel["repo_ids"]:
        meta = graph.get(repo_id) or {}
        full = repo_name(meta.get("url") or "")
        if not full or (meta.get("language") or "").lower() not in ("python", ""):
            continue
        owner = full.split("/")[0].lower()
        kinds = {}
        for mod in module_names(full, packages.get(repo_id)):
            for kind, q in (
                ("import", f'"import {mod}" language:python'),
                ("from", f'"from {mod} import" language:python'),
                ("requirement", f"{mod} filename:requirements.txt"),
                ("pyproject", f"{mod} filename:pyproject.toml"),
            ):
                if q not in seen_queries:
                    seen_queries[q] = search(q)
                    print(f"[{len(seen_queries)}] {q} -> {seen_queries[q][0]}", flush=True)
                    time.sleep(SLEEP)
                _, items, complete = seen_queries[q]
                kinds.setdefault(kind, {"repos": {}, "complete": True})
                kinds[kind]["complete"] &= complete
                for it in items:
                    name = it["repository"]["full_name"]
                    if name.lower() == full.lower():
                        continue
                    same_owner = name.split("/")[0].lower() == owner
                    kinds[kind]["repos"][name] = same_owner
        rows.append({"repo_id": repo_id, "full_name": full,
                     "queries": {k: {"complete": v["complete"], "downstream": [{"repo": r, "same_owner": o}
                                                   for r, o in v["repos"].items()]}
                                 for k, v in kinds.items()}})

    with (stage_data("03_reuse_methods") / "code_downstream.jsonl").open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    print("\nитоги по внешним заимствующим проектам (другие владельцы):")
    for row in rows:
        ext = set()
        for v in row["queries"].values():
            ext |= {c["repo"] for c in v["downstream"] if not c["same_owner"]}
        if ext:
            known = sum(1 for e in ext if e.lower() in fork_names)
            inc = sum(1 for e in ext if "github_" + e.lower().replace("/", "_") in corpus)
            print(f"  {row['full_name']}: внешних {len(ext)} | уже в списке форков {known} | внутри выборки {inc}")
    print(f"записано: {OUT / 'code_downstream.jsonl'}")


if __name__ == "__main__":
    main()
