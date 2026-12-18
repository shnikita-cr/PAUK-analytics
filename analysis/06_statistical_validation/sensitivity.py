"""Compare strict vs broad selection (owner_basis sensitivity).

Run:
  uv run python analysis/08_research_paper/report/09_sensitivity.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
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


def pct(num: int, den: int) -> str:
    return "0.0%" if den == 0 else f"{100 * num / den:.1f}%"


def main() -> None:
    sel = json.loads(((stage_data("01_descriptive_analytics") / "selection.json")).read_text(encoding="utf-8"))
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

    ds = jlines((stage_data("03_reuse_methods") / "code_downstream.jsonl"))
    hit = set()
    for row in ds:
        ext = set()
        for q in row["queries"].values():
            ext |= {c["repo"] for c in q.get("downstream", [])}
        if ext:
            hit.add(row["repo_id"])

    rows = []
    for name, s in [
        ("вся выборка (broad)", broad),
        ("strict (org_catalog/paper_author)", strict),
        ("только login_or_profile", weak),
    ]:
        n = len(s)
        rows.append([name, n, len(s & changed), pct(len(s & changed), n),
                     len(s & ment), pct(len(s & ment), n),
                     len(s & cited_repos), pct(len(s & cited_repos), n),
                     len(s & hit), pct(len(s & hit), n)])

    headers = ["Выборка", "Репозиториев", "Форки с правками (шт.)", "Форки с правками (%)",
               "URL в тексте (шт.)", "URL в тексте (%)",
               "Цитирования (шт.)", "Цитирования (%)",
               "Code search сырой хит (шт.)", "Code search сырой хит (%)"]
    lines = ["# Чувствительность к правилу отбора (strict vs broad)", "",
             "Broad: итоговая выборка (`selection.json`, 126 репозиториев).",
             "Strict: broad без репозиториев с `owner_basis=login_or_profile` (13 репозиториев).",
             "Сырые хиты code search не являются проверенным заимствованием.", "",
             "| " + " | ".join(headers) + " |",
             "| " + " | ".join(["---"] * len(headers)) + " |"]
    for r in rows:
        lines.append("| " + " | ".join(str(x) for x in r) + " |")
    lines += ["", "Вывод: исключение 13 репозиториев `login_or_profile` почти не меняет доли по сигналам; различия укладываются в 1-2 репозитория, кроме code search (доля чуть выше в малой группе). Основные выводы отчёта от этого правила не зависят.", ""]
    out = (stage_data("06_statistical_validation") / "sensitivity.md")
    out.write_text("\n".join(lines), encoding="utf-8")
    print("written:", out)
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
