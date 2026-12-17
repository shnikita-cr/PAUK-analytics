"""Computations behind the descriptive analytics notebooks.

Everything reads the JSONL dump of the graph query set
(`analysis/notebooks/data-exploration/queries`, refreshed by `dump_queries.py`),
so a notebook needs no live graph and every table keeps the dump's date.

The ITMO selection uses the graph's own marker: `Person.is_itmo`. A repository
counts as ITMO when it has an ITMO developer (`CONTRIBUTED_TO`) or a publication
link to a paper with an ITMO author. Both components are reported next to the
result, because the whole graph is ITMO-centred and the author signal covers
almost every repository.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from scipy.stats import gaussian_kde, spearmanr

ROOT = Path(__file__).resolve().parents[2]
EXPLORATION = ROOT / "analysis" / "notebooks" / "data-exploration"
OUT = ROOT / "data" / "01_descriptive_analytics"
# Person-level research metrics come from outside the graph: `Person.h_index` is empty
# in the dump (PAUK issue #302). The separate extract keeps h_index,
# works_count and cited_by_count for every OpenAlex author id of a person.
OPENALEX_PEOPLE = ROOT / "data" / "openalex_people.jsonl"
sys.path.insert(0, str(EXPLORATION))

import graph_report  # noqa: E402

PROFILE = graph_report.load_profile("pauk")
MONO = LinearSegmentedColormap.from_list("mono", ["#dbe9f6", "#08306b"])
SELECTIONS = ("all", "itmo")

# One place for metric names, so the metrics table, the concentration table, the
# correlation chart and the report call the same count the same way. `METRIC_NAMES`
# is the name of the quantity, `METRIC_UNITS` the unit of count for a value axis.
METRIC_NAMES = {
    "stars_num": "звёзды GitHub",
    "forks_num": "форки GitHub",
    "topics_count": "темы GitHub",
    "contributors": "разработчики репозитория",
    "authors": "авторы работ репозитория",
    "implements": "работы по IMPLEMENTS",
    "mentions": "работы по MENTIONS_LINK",
    "papers": "работы по обеим связям",
    "departments": "подразделения авторов работ",
}
METRIC_UNITS = {
    "stars_num": "звёзд",
    "forks_num": "форков",
    "topics_count": "тем",
    "contributors": "разработчиков",
    "authors": "авторов работ",
    "implements": "работ по IMPLEMENTS",
    "mentions": "работ по MENTIONS_LINK",
    "papers": "работ по обеим связям",
    "departments": "подразделений",
}
PERSON_METRIC_NAMES = {
    "papers": "работ написано",
    "repositories": "научных репозиториев",
    "repos_by_author": "репозиториев как автор",
    "repos_by_developer": "репозиториев как разработчик",
}

# `Matrix.cypher` returns a fixed column order and `matrix()` assigns these names
# by position, because one alias in the query file is an unreadable generated
# token that copies of the query keep. The length assert makes a changed
# projection fail loudly instead of shifting every column silently.
MATRIX_COLUMNS = [
    "repo_id", "repo", "language", "license", "stars_num", "forks_num", "topics_count",
    "contributors_prop_count", "has_readme", "archived", "is_fork", "last_updated", "owners",
    "owner_type", "owner_orgs", "owner_users", "owners_with_company", "owners_with_location",
    "implements", "implements_year_min", "implements_year_max", "implements_with_code",
    "mentions", "mentions_relevant", "mentions_irrelevant", "mentions_confidence_mean",
    "mentions_year_min", "mentions_year_max", "contributors", "contributor_owners",
    "contributors_itmo", "contributors_h_index_max", "contributors_h_index_mean",
    "contributors_works_max", "contributors_works_mean", "contributors_cited_max",
    "authors", "authors_itmo", "authors_h_index_max", "authors_h_index_mean",
    "authors_works_max", "authors_cited_max", "papers", "departments",
]

EDGE_TYPES = [
    "AUTHORED", "BELONGS_TO", "CONTRIBUTED_TO", "IMPLEMENTS", "IS_VERSION",
    "MENTIONS_LINK", "OWNED_BY", "PART_OF", "PRODUCED_BY",
]


def table(group: str, name: str, index: int = 0) -> pd.DataFrame:
    """One statement of one `.cypher` file, read from the saved dump."""
    results = graph_report.load_results(PROFILE, PROFILE.cypher_dir / group / f"{name}.cypher")
    return results[index].frame


def matrix() -> pd.DataFrame:
    """One row per repository with every graph signal around it, plus ITMO flags."""
    frame = table("joins", "Matrix")
    assert len(frame.columns) == len(MATRIX_COLUMNS), "Matrix.cypher changed its projection"
    frame.columns = MATRIX_COLUMNS
    frame["itmo_developer"] = frame["contributors_itmo"] > 0
    frame["itmo_author"] = frame["authors_itmo"] > 0
    frame["is_itmo"] = frame["itmo_developer"] | frame["itmo_author"]
    frame["scientific"] = (frame["implements"] > 0) | (frame["mentions"] > 0)
    return frame


def persons() -> pd.DataFrame:
    """Every person node."""
    return table("shared/fields", "Person", 1)


def publications() -> pd.DataFrame:
    """Every publication node."""
    return table("shared/fields", "Publication", 1)


def required_fields(label: str) -> dict[str, bool]:
    """Mandatory flag per field of one label, from the graph schema query."""
    schema = table("shared/fields", "All_fields")
    part = schema.loc[schema["label"] == label]
    return dict(zip(part["field"], part["is_required"], strict=False))


def field_coverage(label: str) -> pd.DataFrame:
    """Per field of one label: filled count and share, plus the mandatory flag."""
    results = graph_report.load_results(PROFILE, PROFILE.cypher_dir / "shared" / "fields" / f"{label}.cypher")
    presence = results[0].frame
    projection = results[1].frame if len(results) > 1 else pd.DataFrame()
    summary = graph_report.field_summary(presence, projection, required_fields(label))
    return summary.loc[summary["present"] > 0].reset_index(drop=True)


def itmo_person_ids() -> set[str]:
    """Identifiers of the people the graph itself marks as ITMO."""
    people = persons()
    return set(people.loc[people["is_itmo"].fillna(False), "id"])


def itmo_publication_ids() -> set[str]:
    """Publications with at least one author the graph marks as ITMO."""
    edges = table("shared/relationships", "AUTHORED", 1)
    return set(edges.loc[edges["from_id"].isin(itmo_person_ids()), "to_id"])


def openalex_metrics() -> pd.DataFrame:
    """Per person: OpenAlex research metrics, one row per graph person id.

    The graph leaves `Person.h_index` empty, so the metrics come from the
    separate OpenAlex extract, which lists every graph person sharing an author id.
    """
    rows = []
    with OPENALEX_PEOPLE.open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            for person_id in record.get("person_ids", []):
                rows.append({
                    "id": person_id, "h_index": record.get("h_index"),
                    "works_count": record.get("works_count"),
                    "cited_by_count": record.get("cited_by_count"),
                })
    return pd.DataFrame(rows).drop_duplicates(subset="id")


def research_metrics_coverage() -> pd.DataFrame:
    """Persons with an OpenAlex id and research metrics, selection by selection."""
    people = person_flags()
    metrics = openalex_metrics().set_index("id")
    has_id = people["openalex_id"].map(graph_report.is_filled)
    rows = []
    for selection in SELECTIONS:
        mask = mask_for(people, selection)
        part = people[mask]
        rows.append({
            "selection": selection, "persons": int(len(part)),
            "with_openalex_id": int(has_id[mask].sum()),
            "with_metrics": int(part["id"].isin(metrics.index).sum()),
            "with_h_index": int(part["id"].isin(metrics.index[metrics["h_index"].notna()]).sum()),
        })
    frame = pd.DataFrame(rows)
    for column in ("with_openalex_id", "with_metrics", "with_h_index"):
        frame[column + "_share"] = (frame[column] / frame["persons"]).round(4)
    return frame


def person_flags() -> pd.DataFrame:
    """Every person with the two selections' membership as a column."""
    people = persons().copy()
    people["selected_all"] = True
    people["selected_itmo"] = people["is_itmo"].fillna(False)
    return people


def publication_flags() -> pd.DataFrame:
    """Every publication with the two selections' membership as a column."""
    papers = publications().copy()
    papers["selected_all"] = True
    papers["selected_itmo"] = papers["id"].isin(itmo_publication_ids())
    return papers


def repository_flags() -> pd.DataFrame:
    """Every repository with the two selections' membership as a column."""
    repos = matrix()
    repos["selected_all"] = True
    repos["selected_itmo"] = repos["is_itmo"]
    return repos


def mask_for(frame: pd.DataFrame, selection: str) -> pd.Series:
    """The membership column of one selection, checked against the known names."""
    if selection not in SELECTIONS:
        raise KeyError(f"unknown selection {selection!r}; expected one of {SELECTIONS}")
    return frame[f"selected_{selection}"].fillna(False)


def selection_sizes() -> pd.DataFrame:
    """Subjects per selection, plus the two ITMO repository signals apart."""
    repos, papers, people = repository_flags(), publication_flags(), person_flags()
    rows = []
    for selection in SELECTIONS:
        rows.append({
            "selection": selection,
            "repositories": int(mask_for(repos, selection).sum()),
            "publications": int(mask_for(papers, selection).sum()),
            "persons": int(mask_for(people, selection).sum()),
        })
    rows.append({
        "selection": "itmo, developers only",
        "repositories": int(repos["itmo_developer"].sum()),
        "publications": pd.NA,
        "persons": pd.NA,
    })
    return pd.DataFrame(rows).astype({"repositories": "Int64", "publications": "Int64", "persons": "Int64"})


def edge_table() -> pd.DataFrame:
    """Per relationship type: links, unique start nodes, unique end nodes.

    The ready-made relationship queries select the relationship's own `id`, not the
    node id, for edges whose start or end is a `Repository`, so that side comes back
    null. Those sides are counted from the join tables instead.
    """
    counts = table("shared/overview", "Relationship_counts").set_index("type")["count"]
    repository_side = {
        ("OWNED_BY", "start_nodes"): repository_owners()["repo_id"],
        ("IMPLEMENTS", "start_nodes"): implements()["repo_id"],
        ("CONTRIBUTED_TO", "end_nodes"): contributions()["repo_id"],
    }
    rows = []
    for edge in EDGE_TYPES:
        ends = table("shared/relationships", edge, 1)
        values = {
            "start_nodes": int(ends["from_id"].nunique()) if not ends.empty else 0,
            "end_nodes": int(ends["to_id"].nunique()) if not ends.empty else 0,
        }
        for key in ("start_nodes", "end_nodes"):
            source = repository_side.get((edge, key))
            if not values[key] and source is not None:
                values[key] = int(source.nunique())
        rows.append({"edge": edge, "links": int(counts.get(edge, 0)), **values})
    return pd.DataFrame(rows).sort_values("links", ascending=False, ignore_index=True)


def node_table() -> pd.DataFrame:
    """Node counts per label, largest first."""
    return table("shared/overview", "Node_counts").sort_values("count", ascending=False, ignore_index=True)


def endpoint_table() -> pd.DataFrame:
    """Link counts per (start label, relationship, end label) triple."""
    return table("shared/overview", "Endpoints").sort_values("count", ascending=False, ignore_index=True)


def intersections() -> pd.DataFrame:
    """How many repositories sit in each relationship, from `Intersections`."""
    return table("joins", "Intersections")


def intersection_table() -> pd.DataFrame:
    """Every combination of the three scientific and the ownership link."""
    frame = intersections()
    combination = frame.groupby(["implemented", "mentioned", "contributed"]).size()
    rows = [
        {
            "implemented": bool(a), "mentioned": bool(b), "contributed": bool(c),
            "repositories": int(combination.get((a, b, c), 0)),
        }
        for a in (True, False) for b in (True, False) for c in (True, False)
    ]
    table_rows = pd.DataFrame(rows)
    total = int(table_rows["repositories"].sum())
    if total != len(frame):
        raise ValueError(f"combinations cover {total} repositories, the graph has {len(frame)}")
    return table_rows


def languages() -> pd.DataFrame:
    """Repositories per language with their GitHub totals."""
    return table("repositories", "By_language")


def links() -> pd.DataFrame:
    """Per repository: contributions, implementations, mentions and their sum."""
    return table("repositories", "Links", 1)


def owners() -> pd.DataFrame:
    """Repositories per owner account with stars and forks."""
    return table("repositories", "Owners")


def repository_owners() -> pd.DataFrame:
    """One row per repository and owner account of `OWNED_BY`."""
    return table("joins", "Owners")


def contributions() -> pd.DataFrame:
    """Developer and repository pairs with the developer's ITMO mark."""
    return table("joins", "Contributions")


def departments() -> pd.DataFrame:
    """Repository and department pairs of the linked publications."""
    return table("joins", "Departments")


def implements() -> pd.DataFrame:
    """Repository and publication pairs of `IMPLEMENTS`."""
    return table("joins", "Implements")


def mentions() -> pd.DataFrame:
    """Publication and repository pairs of `MENTIONS_LINK`."""
    return table("joins", "Mentions")


def authors() -> pd.DataFrame:
    """Repository and author pairs, one row per (repository, author) link."""
    return table("joins", "Authors")


def authored_edges() -> pd.DataFrame:
    """Every `AUTHORED` link, one row per person and publication."""
    return table("shared/relationships", "AUTHORED", 1)


def belongs_to_edges() -> pd.DataFrame:
    """Every `BELONGS_TO` link, one row per person and department."""
    return table("shared/relationships", "BELONGS_TO", 1)


def person_metrics() -> pd.DataFrame:
    """One row per person: authored papers and scientific repositories by role."""
    pairs = pd.concat([
        authors()[["person_id", "repo_id"]].rename(columns={"person_id": "id"}),
        contributions()[["person_id", "repo_id"]].rename(columns={"person_id": "id"}),
    ]).drop_duplicates()
    frame = person_flags().set_index("id")
    frame["papers"] = authored_edges().groupby("from_id").size().reindex(frame.index).fillna(0).astype(int)
    frame["repos_by_author"] = authors().groupby("person_id")["repo_id"].nunique().reindex(frame.index).fillna(0).astype(int)
    frame["repos_by_developer"] = contributions().groupby("person_id")["repo_id"].nunique().reindex(frame.index).fillna(0).astype(int)
    frame["repositories"] = pairs.groupby("id")["repo_id"].nunique().reindex(frame.index).fillna(0).astype(int)
    frame["is_author"] = frame["repos_by_author"] > 0
    frame["is_developer"] = frame["repos_by_developer"] > 0
    return frame.reset_index()


def role_overlap() -> pd.DataFrame:
    """People who are only authors, only developers, or both, selection by selection."""
    people = person_metrics()
    rows = []
    for selection in SELECTIONS:
        part = people[mask_for(people, selection)]
        rows.append({
            "selection": selection, "persons": int(len(part)),
            "authors": int(part["is_author"].sum()), "developers": int(part["is_developer"].sum()),
            "both": int((part["is_author"] & part["is_developer"]).sum()),
            "neither": int((~part["is_author"] & ~part["is_developer"]).sum()),
        })
    return pd.DataFrame(rows)


def department_composition() -> pd.DataFrame:
    """Persons per department, with the department names and kind."""
    names = table("shared/fields", "Department", 1).set_index("id")
    counts = belongs_to_edges().groupby("to_id").size().rename("persons")
    frame = names.reindex(counts.index)[["name_en", "name_ru", "kind"]].join(counts)
    return frame.sort_values("persons", ascending=False).reset_index(names="department_id")


def publication_years() -> pd.DataFrame:
    """Publications per year with the ITMO share, boundary years included."""
    papers = publication_flags()
    frame = pd.DataFrame({
        "year": pd.to_numeric(papers["year"], errors="coerce"),
        "selected_itmo": papers["selected_itmo"],
    }).dropna(subset=["year"])
    frame["year"] = frame["year"].astype(int)
    grouped = frame.groupby("year").agg(
        publications=("year", "size"), itmo=("selected_itmo", "sum")
    ).reset_index()
    grouped["itmo_share"] = (grouped["itmo"] / grouped["publications"]).round(4)
    return grouped


def value_counts_frame(frame: pd.DataFrame, column: str, name: str, selection: str = "all") -> pd.DataFrame:
    """Filled values of one column counted, with share of the selection."""
    part = frame[mask_for(frame, selection)] if f"selected_{selection}" in frame.columns else frame
    values = part[column].where(part[column].map(graph_report.is_filled), other="не указано")
    counts = values.value_counts(dropna=False).rename_axis(name).reset_index(name="count")
    counts["share"] = (counts["count"] / len(part)).round(4)
    return counts


def repository_profile_counts(selection: str = "all") -> dict[str, pd.DataFrame]:
    """Repository categorical cuts used by the repository notebook."""
    repos = repository_flags()
    repos[mask_for(repos, selection)].copy()
    return {
        "language": value_counts_frame(repos, "language", "language", selection),
        "license": value_counts_frame(repos, "license", "license", selection),
        "owner_type": value_counts_frame(repos, "owner_type", "owner_type", selection),
        "archived": value_counts_frame(repos.assign(archived=repos["archived"].map(lambda v: "да" if str(v).lower() == "true" else "нет" if graph_report.is_filled(v) else "не указано")), "archived", "archived", selection),
        "is_fork": value_counts_frame(repos.assign(is_fork=repos["is_fork"].map(lambda v: "да" if str(v).lower() == "true" else "нет" if graph_report.is_filled(v) else "не указано")), "is_fork", "is_fork", selection),
    }


def publication_profile_counts() -> dict[str, pd.DataFrame]:
    """Publication categorical cuts."""
    papers = publication_flags()
    return {
        "type": value_counts_frame(papers, "type", "type"),
        "venue_type": value_counts_frame(papers, "venue_type", "venue_type"),
        "has_code": value_counts_frame(papers.assign(has_code=papers["has_code"].map(lambda v: "да" if str(v).lower() == "true" else "нет" if graph_report.is_filled(v) else "не указано")), "has_code", "has_code"),
    }


def top_repositories(metric: str, n: int = 15) -> pd.DataFrame:
    """Largest repositories by one metric, for reading actual examples."""
    repos = repository_flags()[["repo_id", "repo", "language", "stars_num", "forks_num",
                                "papers", "authors", "contributors", "is_itmo"]].copy()
    repos[metric] = pd.to_numeric(repos[metric], errors="coerce")
    return repos.sort_values(metric, ascending=False).head(n).reset_index(drop=True)


def top_people(metric: str, n: int = 15) -> pd.DataFrame:
    """People with the largest value of one person metric."""
    people = person_metrics()[["id", "name_en", "name_ru", "is_itmo", "papers",
                               "repositories", "repos_by_author", "repos_by_developer"]].copy()
    people[metric] = pd.to_numeric(people[metric], errors="coerce")
    return people.sort_values(metric, ascending=False).head(n).reset_index(drop=True)


def department_kinds() -> pd.DataFrame:
    """Departments by kind: total nodes and nodes that have people."""
    depts = table("shared/fields", "Department", 1)
    has_people = set(belongs_to_edges()["to_id"])
    depts = depts.copy()
    depts["has_people"] = depts["id"].isin(has_people)
    grouped = depts.groupby("kind", dropna=False).agg(
        departments=("id", "size"), with_people=("has_people", "sum")
    ).reset_index()
    grouped["kind"] = grouped["kind"].where(grouped["kind"].map(graph_report.is_filled), other="не указано")
    grouped["without_people"] = grouped["departments"] - grouped["with_people"]
    return grouped.sort_values("departments", ascending=False)


def density_keep(values: list | pd.Series, floor: float = 0.05) -> np.ndarray:
    """Boolean mask of the values that survive density-based outlier cleaning.

    With a 5% floor points from the sparse tail are dropped, while the upper tail
    of a skewed metric stays: an interquartile fence would cut it whole, because
    most repositories carry zero of any given signal.
    """
    arr = np.asarray(values, dtype=float)
    if arr.size == 0 or float(arr.std()) == 0.0:
        return np.ones(arr.size, dtype=bool)
    dens = gaussian_kde(arr)(arr)
    return dens >= floor * dens.max()


def describe_metrics(
    frame: pd.DataFrame, metrics: dict[str, str], mask: pd.Series | None = None
) -> pd.DataFrame:
    """Per metric: available values, missing and zero shares, quantiles, mean, max.

    `metrics` maps a column to its unit of count, which the notebook prints as is.
    """
    part = frame if mask is None else frame[mask]
    rows = []
    for column, unit in metrics.items():
        values = pd.to_numeric(part[column], errors="coerce")
        available = values.dropna()
        rows.append({
            "metric": column, "unit": unit, "rows": int(len(part)),
            "available": int(available.size), "missing_share": round(float(values.isna().mean()), 4),
            "zero_share": round(float((available == 0).mean()), 4) if available.size else None,
            "median": round(float(available.median()), 2) if available.size else None,
            "mean": round(float(available.mean()), 2) if available.size else None,
            "p25": round(float(available.quantile(0.25)), 2) if available.size else None,
            "p75": round(float(available.quantile(0.75)), 2) if available.size else None,
            "p90": round(float(available.quantile(0.90)), 2) if available.size else None,
            "p95": round(float(available.quantile(0.95)), 2) if available.size else None,
            "max": round(float(available.max()), 2) if available.size else None,
        })
    return pd.DataFrame(rows)


def concentration(frame: pd.DataFrame, metrics: dict[str, str], mask: pd.Series | None = None) -> pd.DataFrame:
    """Share of the total each metric's largest 5% and 10% of repositories hold."""
    part = frame if mask is None else frame[mask]
    rows = []
    for column, unit in metrics.items():
        values = pd.to_numeric(part[column], errors="coerce").dropna().clip(lower=0).sort_values(ascending=False)
        total = float(values.sum())
        row = {"metric": column, "unit": unit, "repositories": int(values.size), "total": total}
        for share in (0.05, 0.10):
            head = max(1, round(len(values) * share)) if len(values) else 0
            row[f"top_{int(share * 100)}_share"] = (
                round(100 * float(values.head(head).sum()) / total, 1) if total else None
            )
        rows.append(row)
    return pd.DataFrame(rows)


def clean_pair(frame: pd.DataFrame, column: str, mask: pd.Series | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Values of a metric before and after density cleaning."""
    part = frame if mask is None else frame[mask]
    values = pd.to_numeric(part[column], errors="coerce").dropna().to_numpy()
    return values, values[density_keep(values)]


def clean_table(frame: pd.DataFrame, metrics: dict[str, str], mask: pd.Series | None = None) -> pd.DataFrame:
    """Rows kept by density cleaning per metric, before and after, side by side."""
    rows = []
    for column, unit in metrics.items():
        before, after = clean_pair(frame, column, mask)
        rows.append({
            "metric": column, "unit": unit, "before": int(before.size), "after": int(after.size),
            "removed": int(before.size - after.size),
            "median_before": round(float(np.median(before)), 2) if before.size else None,
            "median_after": round(float(np.median(after)), 2) if after.size else None,
            "max_before": round(float(before.max()), 2) if before.size else None,
            "max_after": round(float(after.max()), 2) if after.size else None,
        })
    return pd.DataFrame(rows)


def spearman(frame: pd.DataFrame, left: str, right: str, mask: pd.Series | None = None) -> dict:
    """Spearman correlation over the pairs that carry both values."""
    part = frame if mask is None else frame[mask]
    both = part[[left, right]].apply(pd.to_numeric, errors="coerce").dropna()
    if len(both) < 3 or both[left].nunique() < 2 or both[right].nunique() < 2:
        return {"left": left, "right": right, "pairs": int(len(both)), "rho": None, "p": None}
    rho, p = spearmanr(both[left], both[right])
    return {"left": left, "right": right, "pairs": int(len(both)), "rho": round(float(rho), 3),
            "p": float(p)}


def identifier_coverage(people: pd.DataFrame | None = None) -> pd.DataFrame:
    """Share of people carrying each external identifier, selection by selection."""
    frame = person_flags() if people is None else people
    fields = ["github", "openalex_id", "orcid", "google_scholar", "degree", "email", "homepage"]
    rows = []
    for field in fields:
        row = {"field": field}
        for selection in SELECTIONS:
            part = frame[mask_for(frame, selection)]
            row[selection] = round(float(part[field].map(graph_report.is_filled).mean()), 4) if len(part) else None
        rows.append(row)
    return pd.DataFrame(rows)


def style() -> None:
    """Figure defaults: legible labels, one hue for the graph, roomy canvas."""
    plt.rcParams.update({
        "figure.dpi": 110, "savefig.dpi": 150, "figure.figsize": (11, 6.5),
        "font.size": 12, "axes.titlesize": 14, "axes.labelsize": 12,
        "axes.grid": True, "grid.alpha": 0.25, "axes.spines.top": False, "axes.spines.right": False,
    })


def save(fig: plt.Figure, name: str, selection: str) -> Path:
    """Write a figure under the stage's data folder and return its path."""
    target = OUT / selection / f"{name}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(target, bbox_inches="tight")
    plt.close(fig)
    return target


def write(frame: pd.DataFrame, name: str, selection: str) -> Path:
    """Write a table as CSV under the stage's data folder."""
    target = OUT / selection / f"{name}.csv"
    target.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(target, index=False)
    return target


def figure_path(name: str, selection: str) -> str:
    """Repo-relative path of a saved figure, for the markdown report."""
    return (OUT / selection / f"{name}.png").relative_to(ROOT).as_posix()
