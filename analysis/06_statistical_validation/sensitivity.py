"""Compare strict vs broad selection (owner_basis sensitivity).

Run:
  uv run python analysis/06_statistical_validation/sensitivity.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import csv
import json

from config import TABLES, stage_data  # noqa: E402

DATA = TABLES
OUT = stage_data("06_statistical_validation")


def jlines(path: Path):
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            rows.append(json.loads(line))
    return rows


def pct(num: int, den: int) -> float | None:
    return 100 * num / den if den else None


def main() -> None:
    sel = json.loads(((stage_data("03_reuse_methods") / "selection.json")).read_text(encoding="utf-8"))
    basis = sel.get("owner_basis", {})
    broad = set(sel["repo_ids"])
    strict = {rid for rid in broad if basis.get(rid) != "login_or_profile"}
    weak = broad - strict

    forks = json.loads(((stage_data("03_reuse_methods") / "forks_classified.json")).read_text(encoding="utf-8"))
    changed = {f["repo_id"] for f in forks if f["category"] in ("derivative", "modified", "contribution")}

    mentions = jlines(DATA / "mentions.jsonl")
    ment = {r["target_id"] for r in mentions if r["target_label"] == "Repository" and r.get("is_relevant")}

    cited = jlines(DATA / "openalex_cited_by.jsonl")
    cited_repos = set()
    for r in cited:
        cited_repos |= set(r.get("source_repos") or [])

    ds = jlines(stage_data("03_reuse_methods") / "code_downstream.jsonl")
    hit = set()
    for row in ds:
        ext = set()
        for q in row["queries"].values():
            ext |= {c["repo"] for c in q.get("downstream", [])}
        if ext:
            hit.add(row["repo_id"])

    rows = []
    for name, s in [
        ("broad", broad),
        ("strict", strict),
        ("login_or_profile", weak),
    ]:
        n = len(s)
        rows.append([name, n, len(s & changed), pct(len(s & changed), n),
                     len(s & ment), pct(len(s & ment), n),
                     len(s & cited_repos), pct(len(s & cited_repos), n),
                     len(s & hit), pct(len(s & hit), n)])

    OUT.mkdir(parents=True, exist_ok=True)
    headers = ["selection", "repositories", "changed_forks", "changed_forks_pct",
               "mentions", "mentions_pct", "citations", "citations_pct",
               "code_search_hits", "code_search_hits_pct"]
    with (OUT / "sensitivity.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(rows)
    with (OUT / "repository_signals.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["repo_id", "owner_basis", "strict", "changed_fork", "mention",
                         "citation", "code_search_hit"])
        writer.writerows((rid, basis.get(rid), rid in strict, rid in changed, rid in ment,
                          rid in cited_repos, rid in hit) for rid in sorted(broad))
    lines = ["# Selection sensitivity", "",
             "Strict excludes login_or_profile. Code search hits do not establish reuse.", "",
             "| " + " | ".join(headers) + " |",
             "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        values = ["" if value is None else f"{value:.1f}%" if i > 1 and i % 2 == 1 else str(value)
                  for i, value in enumerate(row)]
        lines.append("| " + " | ".join(values) + " |")
    out = OUT / "sensitivity.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("written:", out)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
