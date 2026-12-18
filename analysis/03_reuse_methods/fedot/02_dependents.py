"""Where the named FEDOT-derived repositories sit on GitHub.

The REST endpoint `/dependency-graph/dependents` is gone: on 2026-12-17 it
answers 404 for `requests/requests` too, so the dependents part writes nothing
anymore and the family check below stays the useful part. Imports of FEDOT are
covered for the whole selection by `analysis/03_reuse_methods/imports_deps/02_downstream.py`.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import base64
import json

import gh  # noqa: E402
from config import stage_data  # noqa: E402

OUT = stage_data("03_reuse_methods")

TARGETS = [
    "aimclub/FEDOT",
    "aimclub/FEDOT.LLM",
    "aimclub/Fedot.Industrial",
    "ITMO-NSS-team/FEDOT.MAS-Demo",
    "ITMO-NSS-team/FEDOT.Alts",
    "ITMO-NSS-team/FEDOT.Algs",
    "ITMO-NSS-team/FEDOT-benchmarks",
    "ITMO-NSS-team/Fedot-TS-Benchmark",
]
FILES = ("requirements.txt", "pyproject.toml", "setup.py", "setup.cfg", "environment.yml")


def main() -> None:
    report = []
    for full_name in TARGETS:
        owner, name = full_name.split("/", 1)
        status, meta = gh.get(f"{gh.API}/repos/{owner}/{name}")
        row = {
            "repo": full_name,
            "status": status,
            "exists": status == 200,
            "fork": None,
            "parent": None,
            "stars": None,
            "pushed_at": None,
            "default_branch": None,
            "deps": {},
        }
        if status == 200 and isinstance(meta, dict):
            row.update({
                "fork": meta.get("fork"),
                "parent": (meta.get("parent") or {}).get("full_name"),
                "stars": meta.get("stargazers_count"),
                "pushed_at": meta.get("pushed_at"),
                "default_branch": meta.get("default_branch"),
            })
            for filename in FILES:
                code, payload = gh.get(f"{gh.API}/repos/{owner}/{name}/contents/{filename}")
                if code != 200 or not isinstance(payload, dict):
                    continue
                content = base64.b64decode(payload.get("content") or "").decode("utf-8", "replace")
                hits = [line.strip() for line in content.splitlines() if "fedot" in line.casefold()]
                row["deps"][filename] = hits[:3]
        report.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)

    status, dependents = gh.get(
        f"{gh.API}/repos/aimclub/FEDOT/dependency-graph/dependents", params={"per_page": 100}
    )
    print(f"FEDOT dependents API: HTTP {status}")
    if status == 200 and isinstance(dependents, dict):
        print("  total:", dependents.get("total_count"), "sample:", [r.get("name") for r in dependents.get("repositories") or []][:10])
        (stage_data("03_reuse_methods") / "fedot_dependents.json").write_text(json.dumps(dependents, ensure_ascii=False), encoding="utf-8")
    (stage_data("03_reuse_methods") / "fedot_family_github.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
