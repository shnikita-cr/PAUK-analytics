"""Prepare the datasets to report to PAUK, as one markdown file.

Reads the extracted JSONL plus `out/selection.json`, so the result is
reproducible from a snapshot, and writes `out/issue_pauk.md`. The graph defects
found in the study belong to PAUK; the issue is opened by the researcher after
checking the file against a live snapshot.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import json

from config import TABLES, stage_data  # noqa: E402

DATA = TABLES
OUT = stage_data("08_research_paper")
OUT.mkdir(parents=True, exist_ok=True)


def load(name: str) -> list[dict]:
    with (DATA / f"{name}.jsonl").open(encoding="utf-8") as fh:
        return [json.loads(line) for line in fh]


def cell(value) -> str:
    return str(value if value is not None else "").replace("|", "\\|")


def main() -> None:
    mentions = load("mentions")
    publications = {row["id"]: row for row in load("publications")}
    selection = set(json.loads(((stage_data("01_descriptive_analytics") / "selection.json")).read_text(encoding="utf-8"))["repo_ids"])

    def pub(publication_id: str) -> str:
        row = publications.get(publication_id) or {}
        title = (row.get("title") or "")[:90]
        doi = row.get("doi") or ""
        return f"{title} ({doi})" if doi else title

    candidates = [row for row in mentions if row["target_label"] == "LinkCandidate"]
    undecided = [row for row in mentions if row["is_relevant"] is None]
    false_itmo = [
        row for row in mentions
        if row["is_relevant"] is False and row["target_id"] in selection
    ]

    lines = [
        "# Данные для issue в PAUK\n",
        "Снимок 2026-12-12. Сгенерировано `issue.py`; перед заведением issue "
        "проверить на живом снимке.\n",
        f"## 1. Неразрешённые `LinkCandidate`: {len(candidates)}\n",
        "Ссылки на код, не сведённые к узлу `Repository`; пара «публикация и её URL».\n",
        "| Публикация | URL-кандидат | `is_relevant` |",
        "|---|---|---|",
    ]
    for row in sorted(candidates, key=lambda r: r["publication_id"]):
        urls = " ".join(row.get("candidate_urls") or [row["target_id"]])
        lines.append(f"| {cell(pub(row['publication_id']))} | {cell(urls)} | {cell(row['is_relevant'])} |")

    nulls_ambiguous = [row for row in undecided if row.get("llm_confidence") is None]
    nulls_other = [row for row in undecided if row.get("llm_confidence") is not None]
    lines += [
        f"\n## 2. Связи `is_relevant = null`: {len(undecided)}\n",
        f"`ambiguous_url_extraction` без решения: {len(nulls_ambiguous)}; "
        f"с уверенностью, но без решения: {len(nulls_other)}.\n",
        "| Публикация | Цель | `llm_reason` | `llm_confidence` |",
        "|---|---|---|---|",
    ]
    for row in undecided:
        reason = (str(row.get("llm_reason") or ""))[:80]
        lines.append(
            f"| {cell(pub(row['publication_id']))} | {cell(row['target_id'])} "
            f"| {cell(reason)} | {cell(row.get('llm_confidence'))} |"
        )

    lines += [
        f"\n## 3. Связи `is_relevant = false` в выборке ИТМО: {len(false_itmo)}\n",
        "Публикация приводит репозиторий только в библиографии; проверяем, "
        "нельзя ли считать такое упоминание использованием.\n",
        "| Публикация | Репозиторий | `llm_confidence` | `llm_reason` |",
        "|---|---|---|---|",
    ]
    for row in false_itmo:
        reason = (str(row.get("llm_reason") or ""))[:160]
        lines.append(
            f"| {cell(pub(row['publication_id']))} | {cell(row['target_id'])} "
            f"| {cell(row.get('llm_confidence'))} | {cell(reason)} |"
        )

    path = (stage_data("08_research_paper") / "issue_pauk.md")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"issue data -> {path}")
    print(f"  candidates: {len(candidates)}")
    print(f"  null: {len(undecided)} ({len(nulls_ambiguous)} ambiguous, {len(nulls_other)} other)")
    print(f"  false in ITMO selection: {len(false_itmo)}")


if __name__ == "__main__":
    main()
