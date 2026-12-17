"""Independent re-checks of the stage's totals.

Each number is recomputed straight from the graph query dump, by a different route
than `stage.py`, and compared with the table the notebooks wrote into
`data/01_descriptive_analytics`. Nothing from `stage` is imported here.

Every line prints both numbers and PASS or FAIL; the script exits non-zero if any
check fails, so a repeat run needs no manual reading.

Run: uv run python analysis/01_descriptive_analytics/checks.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
DUMP = ROOT / "data" / "graph-queries" / "pauk"
DATA = ROOT / "data" / "01_descriptive_analytics"
OPENALEX_PEOPLE = ROOT / "data" / "openalex_people.jsonl"
MANIFEST = json.loads((DUMP / "manifest.json").read_text(encoding="utf-8"))

FAILURES: list[str] = []


def dump_paths(query: str) -> list[Path]:
    """Files of one `.cypher` file, by its query path or, failing that, by name."""
    entries = MANIFEST["queries"].get(query)
    if entries:
        return [DUMP / entry["file"] for entry in entries]
    found = sorted(DUMP.rglob(Path(query).name.replace(".cypher", "__*.jsonl")))
    if not found:
        raise KeyError(f"no dump for {query}")
    return found


def rows(query: str, index: int = 1) -> pd.DataFrame:
    """One statement of one `.cypher` file as a table."""
    path = dump_paths(query)[index]
    if not path.stat().st_size:
        return pd.DataFrame()
    return pd.read_json(path, lines=True)


def csv(name: str, folder: str = "graph") -> pd.DataFrame:
    """A table the notebooks wrote."""
    return pd.read_csv(DATA / folder / f"{name}.csv")


def filled(value) -> bool:
    """Filled means: not missing, not an empty string, not an empty list."""
    if value is None or (isinstance(value, float) and value != value):
        return False
    if isinstance(value, (str, list, dict, tuple, set)):
        return len(value) > 0
    return True


def as_bool(value) -> bool:
    """Graph booleans arrive as true/false, sometimes as text."""
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() == "true"
    return bool(value)


def check(label: str, left, right) -> None:
    ok = left == right
    if not ok:
        FAILURES.append(label)
    print(f"{'PASS' if ok else 'FAIL'}  {label}: {left} == {right}")


def main() -> None:
    sizes = csv("selection_sizes").set_index("selection")
    nodes, edges = csv("nodes"), csv("edges")
    matrix = rows("joins/Matrix.cypher", 0)
    people = rows("shared/fields/Person.cypher", 1)
    papers = rows("shared/fields/Publication.cypher", 1)
    authored = rows("shared/relationships/AUTHORED.cypher", 1)
    authors = rows("joins/Authors.cypher", 0)
    contributions = rows("joins/Contributions.cypher", 0)
    belongs = rows("shared/relationships/BELONGS_TO.cypher", 1)
    owners = rows("joins/Owners.cypher", 0)

    check("узлы: сумма по меткам", int(nodes["count"].sum()),
          int(rows("shared/overview/Node_counts.cypher", 0)["count"].sum()))
    check("рёбра: сумма по типам", int(edges["links"].sum()),
          int(rows("shared/overview/Relationship_counts.cypher", 0)["count"].sum()))
    check("репозитории: весь граф", int(sizes.loc["all", "repositories"]), len(matrix))
    check("работы: весь граф", int(sizes.loc["all", "publications"]), len(papers))
    check("люди: весь граф", int(sizes.loc["all", "persons"]), len(people))
    check("люди: отбор ИТМО", int(sizes.loc["itmo", "persons"]),
          int(people["is_itmo"].map(as_bool).sum()))

    combinations = csv("intersections")
    check("сочетания признаков: сумма", int(combinations["repositories"].sum()), len(matrix))
    raw_groups = rows("joins/Intersections.cypher", 0)
    for name, column in (("научная работа", "implemented"), ("упоминание", "mentioned"),
                         ("разработчики", "contributed")):
        check(f"сочетания, признак «{name}»",
              int(combinations.loc[combinations[column].map(as_bool), "repositories"].sum()),
              int(raw_groups[column].map(as_bool).sum()))

    metrics = csv("person_metrics", "all").set_index("metric")
    authored_by_person = authored.groupby("from_id").size()
    pair_counts = pd.concat([
        authors[["person_id", "repo_id"]], contributions[["person_id", "repo_id"]],
    ]).drop_duplicates().groupby("person_id").size()
    check("метрики людей: число строк", int(metrics.loc["papers", "rows"]), len(people))
    check("метрики людей: работ, доля без работ", round(float(metrics.loc["papers", "zero_share"]), 4),
          round(1 - len(authored_by_person) / len(people), 4))
    check("метрики людей: работ, максимум", float(metrics.loc["papers", "max"]),
          float(authored_by_person.max()))
    check("метрики людей: репозиториев, доля без репозиториев",
          round(float(metrics.loc["repositories", "zero_share"]), 4),
          round(1 - len(pair_counts) / len(people), 4))
    check("метрики людей: репозиториев, максимум", float(metrics.loc["repositories", "max"]),
          float(pair_counts.max()))
    check("метрики людей: авторы работ есть среди людей",
          int((~authored["from_id"].isin(set(people["id"]))).sum()), 0)

    roles = csv("role_overlap").set_index("selection")
    for selection in ("all", "itmo"):
        parts = roles.loc[selection]
        check(f"роли людей: сумма частей, {selection}",
              int(parts["authors"] + parts["developers"] - parts["both"] + parts["neither"]),
              int(sizes.loc[selection, "persons"]))
    check("роли людей: разработчиков", int(roles.loc["all", "developers"]),
          int(contributions["person_id"].nunique()))
    check("роли людей: авторов", int(roles.loc["all", "authors"]), int(authors["person_id"].nunique()))

    departments = csv("departments")
    check("подразделения: людей всего", int(departments["persons"].sum()), len(belongs))
    check("подразделения: узлов с людьми", len(departments), belongs["to_id"].nunique())

    check("рёбра OWNED_BY: связей", int(edges.loc[edges["edge"] == "OWNED_BY", "links"].iloc[0]),
          len(rows("shared/relationships/OWNED_BY.cypher", 1)))
    check("рёбра OWNED_BY: репозиториев",
          int(edges.loc[edges["edge"] == "OWNED_BY", "start_nodes"].iloc[0]), owners["repo_id"].nunique())

    years = csv("publication_years")
    check("годы работ: сумма и работа без года",
          int(years["publications"].sum()) + int(papers["year"].map(filled).eq(False).sum()), len(papers))

    languages = csv("languages")
    check("языки: репозиториев с языком", int(languages["repositories"].sum()),
          int(matrix["language"].map(filled).sum()))
    check("языки: репозиториев без языка", len(matrix) - int(languages["repositories"].sum()),
          int(matrix["language"].map(filled).eq(False).sum()))

    openalex = [json.loads(line) for line in OPENALEX_PEOPLE.read_text(encoding="utf-8").splitlines() if line]
    openalex_ids = {person_id for record in openalex for person_id in record.get("person_ids", [])}
    coverage = csv("research_metrics_coverage").set_index("selection")
    check("наукометрия: людей с метриками", int(coverage.loc["all", "with_metrics"]),
          len(set(people["id"]) & openalex_ids))
    check("наукометрия: строк выгрузки", len(openalex), 27015)

    identifiers = csv("identifier_coverage").set_index("field")
    check("идентификаторы: доля с GitHub", round(float(identifiers.loc["github", "all"]), 4),
          round(float(people["github"].map(filled).mean()), 4))
    check("идентификаторы: доля с OpenAlex", round(float(identifiers.loc["openalex_id", "all"]), 4),
          round(float(people["openalex_id"].map(filled).mean()), 4))

    print()
    if FAILURES:
        print(f"проверок не прошло: {len(FAILURES)}")
        for label in FAILURES:
            print("  ", label)
        raise SystemExit(1)
    print("все проверки пройдены")


if __name__ == "__main__":
    main()
