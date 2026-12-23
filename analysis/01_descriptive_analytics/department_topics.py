"""Scientific fields of publications linked to departments by PRODUCED_BY."""

import ast
import json
from collections import defaultdict
from pathlib import Path

import pandas as pd


def records(path):
    with Path(path).open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def fields_of(value):
    """Keep source categories; do not infer topics from publication titles."""
    if value is None or value == "":
        return set()
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return set()
        if value.startswith(("[", "{")):
            try:
                value = json.loads(value)
            except json.JSONDecodeError:
                value = ast.literal_eval(value)
        else:
            value = [value]
    if not isinstance(value, (list, tuple)) or not all(isinstance(x, str) for x in value):
        raise ValueError(f"Unsupported Publication.fields structure: {type(value).__name__}")
    return {x.strip() for x in value if x.strip()}


def department_topics(publications, departments, links):
    pubs = {p["id"]: p for p in publications}
    deps = {d["id"]: d for d in departments}
    if len(pubs) != len(publications) or len(deps) != len(departments) or None in pubs or None in deps:
        raise ValueError("Missing or duplicate publication or department ID")
    by_department = defaultdict(set)
    for p, d in links:
        if p not in pubs or d not in deps:
            raise ValueError("Unknown publication or department ID")
        by_department[d].add(p)
    rows, coverage, years = [], [], []
    for d, dep in deps.items():
        label = dep.get("name_en") or dep.get("name_ru") or str(d)
        counts = defaultdict(int)
        fractional = defaultdict(float)
        temporal = defaultdict(int)
        tagged = 0
        for p in by_department[d]:
            topics = fields_of(pubs[p].get("fields"))
            tagged += bool(topics)
            for topic in topics:
                counts[topic] += 1
                fractional[topic] += 1 / len(topics)
                temporal[(pubs[p].get("year"), topic)] += 1
        total = len(by_department[d])
        coverage.append({"department_id": d, "department": label, "publications": total,
                         "tagged": tagged, "missing_fields": total - tagged,
                         "tagged_share_pct": 100 * tagged / total if total else None})
        for field, count in counts.items():
            rows.append({"department_id": d, "department": label, "field": field, "publications": count,
                         "share_of_tagged_pct": 100 * count / tagged, "fractional_share_pct": 100 * fractional[field] / tagged})
        for (year, field), count in temporal.items():
            years.append({"department_id": d, "department": label, "year": year, "field": field,
                          "publications": count})
    return (
        pd.DataFrame(rows, columns=["department_id", "department", "field", "publications", "share_of_tagged_pct", "fractional_share_pct"]),
        pd.DataFrame(coverage, columns=["department_id", "department", "publications", "tagged", "missing_fields", "tagged_share_pct"]),
        pd.DataFrame(years, columns=["department_id", "department", "year", "field", "publications"]),
    )


def from_stage_one(snapshot):
    root = Path(snapshot) / "exports" / "01_descriptive_analytics" / "shared"
    publications = records(root / "fields" / "Publication__1.jsonl")
    departments = records(root / "fields" / "Department__1.jsonl")
    links = records(root / "relationships" / "PRODUCED_BY__1.jsonl")
    return department_topics(publications, departments, [(r["from_id"], r["to_id"]) for r in links])


def output_directory(snapshot):
    from config import NEO4J, stage_data

    return stage_data("01_descriptive_analytics") / snapshot.relative_to(NEO4J) / "department_topics"


def save_stage_one(snapshot):
    out = output_directory(snapshot)
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in zip(("fields", "coverage", "years"), from_stage_one(snapshot), strict=True):
        destination = out / f"{name}.csv"
        temporary = destination.with_suffix(".tmp")
        frame.to_csv(temporary, index=False)
        temporary.replace(destination)
