"""Resolve graph labels from human-readable snapshot properties."""

import json
import re
from pathlib import Path

import pandas as pd

_IDENTIFIER = re.compile(r"(?:[0-9]+|[0-9a-f]{24,}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|[0-9]+:[^:]+:[0-9]+)", re.I)


def clean_name(value, identifiers=()) -> str | None:
    if not isinstance(value, str):
        return None
    name = " ".join(value.split())
    if not name or name.casefold() in {"nan", "none", "null", "unknown", "n/a"}:
        return None
    if name in identifiers or _IDENTIFIER.fullmatch(name):
        return None
    return name


def local_names(source: Path, entities: pd.DataFrame, selected: set[str]) -> dict[str, str]:
    names = {}
    for row in entities.loc[entities.node_id.isin(selected)].itertuples(index=False):
        value = clean_name(row.name, (row.node_id, str(getattr(row, "entity_id", ""))))
        if value:
            names[row.node_id] = value
    with source.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            row = json.loads(line)
            node = row["node_id"]
            if node not in selected:
                continue
            props = row["properties"]
            fields = ("name_ru", "name_en", "name", "github", "login") if "Person" in row["labels"] else (
                "name", "title", "name_en", "name_ru", "login",
            )
            identifiers = (node, str(props.get("id", "")))
            name = next((v for key in fields if (v := clean_name(props.get(key), identifiers))), None)
            if name:
                names[node] = name
    return names


def compact_name(value: str | None, person: bool) -> str:
    name = clean_name(value) or "Name unavailable"
    words = name.split()
    if person and len(words) == 3 and all(re.fullmatch(r"[А-ЯЁа-яё-]+", word) for word in words):
        return f"{words[0]} {words[1]} {words[2][0]}."
    return name
