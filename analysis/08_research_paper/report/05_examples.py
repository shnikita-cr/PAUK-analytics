"""Pick the examples quoted in the report.

Every example is printed with the fact that justifies it, so the report text
can be checked against the data one line at a time.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import json

from config import TABLES, stage_data  # noqa: E402

DATA = TABLES
OUT = stage_data("08_research_paper")
selection = set(json.loads(((stage_data("01_descriptive_analytics") / "selection.json")).read_text(encoding="utf-8"))["repo_ids"])
forks = [f for f in json.loads(((stage_data("03_reuse_methods") / "forks_classified.json")).read_text(encoding="utf-8")) if f["repo_id"] in selection]

print("--- unavailable (404) ---")
for f in [f for f in forks if f["status"] == 404][:5]:
    print(f"  {f['upstream']} <- {f['fork_owner']}/{f['fork_name']}")

print("--- divergence without owner commits ---")
for f in [f for f in forks if f["category"] == "unknown" and f["status"] == 200]:
    print(f"  {f['upstream']} <- {f['fork_owner']}/{f['fork_name']} ahead={f['ahead_by']} own={f['own_commits']}")

print("--- pushed after creation but no divergence (FEDOT) ---")
count = 0
for f in forks:
    if f["upstream"] == "aimclub/FEDOT" and f["category"] == "inactive" and f["fork_pushed_at"] != f["fork_created_at"]:
        print(f"  {f['fork_url']} created={f['fork_created_at'][:10]} pushed={f['fork_pushed_at'][:10]} ahead=0")
        count += 1
        if count >= 4:
            break

print("--- merged contributions ---")
for f in forks:
    if f["pr_merged"]:
        pr = [p for p in f["prs"] if p.get("merged_at")][0]
        print(f"  {f['upstream']} <- {f['fork_owner']} PR #{pr['number']} {pr['url']}")
