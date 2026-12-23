"""Descriptive split: repositories with and without fork-based reuse.

Shows what separates the two groups, which is the first picture of what the
model has to explain.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import csv
import json
from statistics import median

from config import TABLES, stage_data  # noqa: E402

DATA = TABLES
OUT = stage_data("04_reuse_comparison")

selection = set(json.loads(((stage_data("03_reuse_methods") / "selection.json")).read_text(encoding="utf-8"))["repo_ids"])
forks = [f for f in json.loads(((stage_data("03_reuse_methods") / "forks_classified.json")).read_text(encoding="utf-8")) if f["repo_id"] in selection]
mongo = {row["id"]: row for row in (json.loads(line) for line in (DATA / "repositories.jsonl").open(encoding="utf-8"))}
graph = {row["id"]: row for row in (json.loads(line) for line in (DATA / "graph_repositories.jsonl").open(encoding="utf-8"))}
implements = {}
for row in (json.loads(line) for line in (DATA / "implements.jsonl").open(encoding="utf-8")):
    implements.setdefault(row["repo_id"], set()).add(row["publication_id"])

changed = {f["repo_id"] for f in forks if f["category"] in ("derivative", "modified", "contribution")}
derivative = {f["repo_id"] for f in forks if f["category"] == "derivative"}


def stats(ids, field):
    values = []
    for repo_id in ids:
        repo = graph.get(repo_id) or {}
        doc = mongo.get(repo_id) or {}
        value = repo.get(field, doc.get(field))
        if isinstance(value, (int, float)):
            values.append(value)
    return (round(median(values), 1), len(values)) if values else (None, 0)


groups = {
    "с изменениями": changed,
    "без изменений": selection - changed,
}
lines = []
OUT.mkdir(parents=True, exist_ok=True)
with (OUT / "repository_split.csv").open("w", encoding="utf-8", newline="") as stream:
    writer = csv.writer(stream)
    writer.writerow(("repo_id", "has_changed_fork", "has_derivative_fork", "stars_num", "forks_num",
                     "publication_count", "language"))
    for repo_id in sorted(selection):
        repo = graph.get(repo_id, {})
        doc = mongo.get(repo_id, {})
        writer.writerow((repo_id, repo_id in changed, repo_id in derivative,
                         repo.get("stars_num", doc.get("stars_num")),
                         repo.get("forks_num", doc.get("forks_num")),
                         len(implements.get(repo_id, ())), doc.get("language")))
for name, ids in groups.items():
    stars = stats(ids, "stars_num")
    forksn = stats(ids, "forks_num")
    pubs = median([len(implements.get(i, ())) for i in ids]) if ids else 0
    languages = {}
    for repo_id in ids:
        lang = (mongo.get(repo_id) or {}).get("language") or "нет"
        languages[lang] = languages.get(lang, 0) + 1
    top_lang = sorted(languages.items(), key=lambda kv: -kv[1])[:3]
    lines.append(f"{name}: репозиториев {len(ids)}, медиана stars {stars[0]}, медиана forks_num {forksn[0]}, "
                 f"медиана публикаций {pubs}, языки {top_lang}")

for line in lines:
    print(line)
print("repos with derivative:", len(derivative))
