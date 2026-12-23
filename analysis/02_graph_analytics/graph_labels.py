"""Resolve graph labels from human-readable snapshot properties."""

import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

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


def repository_name(properties: dict) -> str | None:
    name = clean_name(properties.get("name"))
    if name:
        return name
    url = properties.get("url") or properties.get("html_url")
    if not isinstance(url, str):
        return None
    parsed = urlsplit(url if "://" in url else f"https://{url}")
    parts = [unquote(part) for part in parsed.path.split("/") if part]
    if parsed.hostname in {"github.com", "www.github.com"} and len(parts) >= 2:
        return clean_name(parts[1].removesuffix(".git"))
    if parsed.hostname and parts:
        return clean_name(parts[-1].removesuffix(".git"))
    return None


def local_names(source: Path, entities: pd.DataFrame, selected: set[str], *,
                repository_sources: tuple[Path, ...] = ()) -> dict[str, str]:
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
            name = (repository_name(props) if "Repository" in row["labels"] else
                    next((v for key in fields if (v := clean_name(props.get(key), identifiers))), None))
            if name:
                names[node] = name
    repositories = entities.loc[entities.node_id.isin(selected) & entities.labels.str.split("|").map(lambda labels: "Repository" in labels)]
    by_id = {str(row.entity_id): row.node_id for row in repositories.itertuples(index=False)}
    repository_nodes = set(by_id.values())
    for path in repository_sources:
        if not path.is_file() or path == source:
            continue
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                if not line.strip():
                    continue
                row = json.loads(line)
                props = row.get("properties", row)
                node = row.get("node_id") or by_id.get(str(props.get("id")))
                if node not in repository_nodes or node in names:
                    continue
                if name := repository_name(props):
                    names[node] = name
    return names


def compact_name(value: str | None, person: bool) -> str:
    name = clean_name(value) or "Name unavailable"
    words = name.split()
    if person and len(words) == 3 and all(re.fullmatch(r"[А-ЯЁа-яё-]+", word) for word in words):
        return f"{words[0]} {words[1]} {words[2][0]}."
    return name
