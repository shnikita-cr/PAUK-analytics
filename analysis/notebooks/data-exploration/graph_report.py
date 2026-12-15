"""Run the read-only Cypher query set against a graph and summarise the tables.

Graph-agnostic: no label, relationship type or path of a particular university
is baked in. A graph is picked by name from `graphs.toml`; the queries come from
the `.cypher` files in that profile's folder. `dump_queries.py` saves the result
of every statement to JSONL; the notebooks read those files and need no live
graph connection.

Credentials come from the project `.env`, loaded by `python-dotenv`.
"""

from __future__ import annotations

import json
import logging
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from neo4j import Driver, GraphDatabase, ResultSummary

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CONFIG = HERE / "graphs.toml"
QUERY_DATA = ROOT / "data" / "graph-queries"

load_dotenv(ROOT / ".env")

# A projection over a property the graph lacks makes the driver log one warning
# per field, which floods the notebook. They are collected into `QueryResult`
# instead, so only the names reach the reader.
_MISSING_PROPERTY = re.compile(r"property `([^`]+)` does not exist")


@dataclass(frozen=True)
class Profile:
    """Where one graph lives and where its queries are kept."""

    name: str
    uri: str
    database: str
    cypher_dir: Path
    user: str
    password: str


@dataclass(frozen=True)
class QueryResult:
    """One statement's table and the properties it names but the graph lacks."""

    statement: str
    frame: pd.DataFrame
    missing: tuple[str, ...]


def load_profile(name: str, config: Path = CONFIG) -> Profile:
    """Connection settings for the graph called `name`."""
    with config.open("rb") as fh:
        profiles = tomllib.load(fh)
    if name not in profiles:
        known = ", ".join(sorted(profiles)) or "none"
        raise KeyError(f"profile {name!r} not found in {config} (known: {known})")
    section = profiles[name]
    password_env = section.get("password_env", "NEO4J_PASSWORD")
    if password_env not in os.environ:
        raise KeyError(f"{password_env} is unset; export the project .env first: set -a; . ./.env; set +a")
    return Profile(
        name=name,
        uri=section["uri"],
        database=section.get("database", "neo4j"),
        cypher_dir=(config.parent / section.get("cypher_dir", ".")).resolve(),
        user=os.environ.get("NEO4J_USER", "neo4j"),
        password=os.environ[password_env],
    )


def connect(profile: Profile) -> Driver:
    """A driver for `profile`; the caller closes it."""
    logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)
    return GraphDatabase.driver(profile.uri, auth=(profile.user, profile.password))


def read_statements(path: Path) -> list[str]:
    """A `.cypher` file as separate runnable statements."""
    return [stmt.strip() for stmt in path.read_text(encoding="utf-8").split(";") if stmt.strip()]


def run(driver: Driver, profile: Profile, query: str, **params: object) -> QueryResult:
    """One query against the profile's database, with its absent-field report."""
    records, summary, _ = driver.execute_query(query, database_=profile.database, **params)
    frame = pd.DataFrame([record.data() for record in records])
    return QueryResult(statement=query, frame=frame, missing=_missing_properties(summary))


def query_files(profile: Profile, group: str) -> list[Path]:
    """The `.cypher` files of one folder under `cypher_dir`.

    A group can be nested (`shared/fields`) so a notebook can name the folder it
    reads without the caller having to build a path.
    """
    folder = profile.cypher_dir / group
    return sorted(folder.glob("*.cypher")) if folder.is_dir() else []


def run_file(driver: Driver, profile: Profile, path: Path) -> list[QueryResult]:
    """Every statement of a file, in order, with its result table."""
    return [run(driver, profile, statement) for statement in read_statements(path)]


def run_group(driver: Driver, profile: Profile, group: str) -> dict[str, list[QueryResult]]:
    """A whole subfolder keyed by file name, so a section can loop over it."""
    return {path.stem: run_file(driver, profile, path) for path in query_files(profile, group)}


def query_dir(profile: Profile) -> Path:
    """Where one profile's query results are kept."""
    return QUERY_DATA / profile.name


def result_path(profile: Profile, path: Path, index: int) -> Path:
    """The JSONL file of one statement in one `.cypher` file."""
    relative = path.relative_to(profile.cypher_dir).with_suffix("")
    return query_dir(profile) / relative.parent / f"{relative.name}__{index}.jsonl"


def save_results(
    profile: Profile,
    results_by_path: dict[Path, list[QueryResult]],
    captured_at: str,
) -> None:
    """Write every statement's rows to JSONL with one manifest for the dump."""
    manifest = {
        "profile": profile.name,
        "uri": profile.uri,
        "database": profile.database,
        "captured_at": captured_at,
        "queries": {},
    }
    for path, results in results_by_path.items():
        statements = []
        for index, result in enumerate(results):
            target = result_path(profile, path, index)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("w", encoding="utf-8", newline="\n") as fh:
                for row in result.frame.to_dict(orient="records"):
                    fh.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
            statements.append({
                "index": index,
                "file": target.relative_to(query_dir(profile)).as_posix(),
                "rows": len(result.frame),
                "missing": list(result.missing),
                "query": result.statement,
            })
        manifest["queries"][path.relative_to(profile.cypher_dir).as_posix()] = statements
    manifest_path = query_dir(profile) / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")


def load_results(profile: Profile, path: Path) -> list[QueryResult]:
    """One `.cypher` file's statements, restored from the JSONL dump."""
    manifest_path = query_dir(profile) / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"no query dump for {profile.name}; run dump_queries.py first")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    key = path.relative_to(profile.cypher_dir).as_posix()
    if key not in manifest["queries"]:
        raise KeyError(f"{key} is absent from the {profile.name} query dump")
    results = []
    for statement in manifest["queries"][key]:
        target = query_dir(profile) / statement["file"]
        with target.open(encoding="utf-8") as fh:
            rows = [json.loads(line) for line in fh if line.strip()]
        results.append(QueryResult(
            statement=statement["query"],
            frame=pd.DataFrame(rows),
            missing=tuple(statement["missing"]),
        ))
    return results


def load_group(profile: Profile, group: str) -> dict[str, list[QueryResult]]:
    """A subfolder read from JSONL, in the same shape as `run_group`."""
    return {path.stem: load_results(profile, path) for path in query_files(profile, group)}


def _missing_properties(summary: ResultSummary) -> tuple[str, ...]:
    """Names of properties a statement referenced but the graph does not have."""
    names: list[str] = []
    for status in summary.gql_status_objects:
        found = _MISSING_PROPERTY.search(status.status_description or "")
        if found:
            names.append(found.group(1))
    return tuple(dict.fromkeys(names))


def is_filled(value: object) -> bool:
    """True when a cell carries a real value: not null and not an empty container."""
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) > 0
    if value is None:
        return False
    if isinstance(value, float) and pd.isna(value):
        return False
    return not (isinstance(value, str) and not value.strip())


def field_coverage(frame: pd.DataFrame) -> pd.DataFrame:
    """Per column: filled count, total rows and filled share, best filled first."""
    total = len(frame)
    rows = []
    for column in frame.columns:
        filled = int(frame[column].map(is_filled).sum())
        share = round(filled / total, 4) if total else 0.0
        rows.append({"field": column, "filled": filled, "total": total, "share": share})
    return pd.DataFrame(rows).sort_values("filled", ascending=False, ignore_index=True)


def field_summary(
    presence: pd.DataFrame, rows: pd.DataFrame, required: dict[str, bool] | None = None
) -> pd.DataFrame:
    """Presence (a `keys(n)` query) and filled coverage (a projection) in one table.

    The first two columns of `presence` are read as field name and count.
    `required` carries the mandatory flag per field, as the schema query reports
    it; without it the table has no such column and the plot stays one colour.
    """
    total = len(rows)
    coverage = field_coverage(rows).set_index("field")
    if presence.shape[1] >= 2:
        present = presence.set_index(presence.columns[0])[presence.columns[1]].rename("present")
        summary = coverage.join(present, how="outer")
    else:
        summary = coverage.assign(present=0)
    summary["total"] = summary["total"].fillna(total).astype(int)
    summary["filled"] = summary["filled"].fillna(0).astype(int)
    summary["present"] = summary["present"].fillna(0).astype(int)
    summary["share"] = (summary["filled"] / summary["total"]).round(4)
    columns = ["field", "present", "filled", "total", "share"]
    if required is not None:
        summary["required"] = [bool(required.get(field, False)) for field in summary.index]
        columns.insert(1, "required")
    return (
        summary.reset_index()
        .rename(columns={"index": "field"})
        .loc[:, columns]
        .sort_values("filled", ascending=False, ignore_index=True)
    )


def frequent_values(frame: pd.DataFrame, max_distinct: int = 25, top: int = 5) -> pd.DataFrame:
    """Top values of every low-cardinality column; empty when nothing qualifies.

    Columns whose every value is unique are skipped: they carry an identifier,
    not a distribution.
    """
    rows = []
    for column in frame.columns:
        values = [v for v in frame[column] if is_filled(v) and isinstance(v, (str, int, float, bool))]
        distinct = pd.Series(values).nunique()
        if not 0 < distinct <= max_distinct or distinct == len(values):
            continue
        for value, count in pd.Series(values).value_counts().head(top).items():
            rows.append({"field": column, "value": value, "count": int(count), "distinct": distinct})
    return pd.DataFrame(rows)


def column_kinds(frame: pd.DataFrame) -> dict[str, str]:
    """What each column holds: `numeric`, `date`, `list`, `bool` or `text`.

    A column counts as a date when almost every filled value parses as one, which
    is how a date kept as a string is told from a name or a description.
    """
    return {column: _kind(frame[column]) for column in frame.columns}


def _kind(series: pd.Series) -> str:
    """The kind of one column, judged from the values it holds."""
    values = [value for value in series if is_filled(value)]
    if not values:
        return "text"
    if all(isinstance(value, (list, tuple, set)) for value in values):
        return "list"
    if all(isinstance(value, bool) for value in values):
        return "bool"
    if all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values):
        return "numeric"
    parsed = pd.to_datetime(pd.Series([str(value) for value in values]), format="mixed", errors="coerce", utc=True)
    return "date" if parsed.notna().mean() >= 0.9 else "text"


def timeline(frame: pd.DataFrame, field: str) -> pd.DataFrame:
    """A date column counted by year, oldest first; unparsable values dropped."""
    stamped = frame[field].map(lambda value: str(value) if is_filled(value) else None)
    years = pd.to_datetime(stamped, format="mixed", errors="coerce", utc=True).dt.year.dropna().astype(int)
    counts = years.value_counts().sort_index()
    return pd.DataFrame({"year": counts.index, "count": counts.to_numpy()})


def list_lengths(frame: pd.DataFrame, field: str) -> pd.DataFrame:
    """How many items each list value carries, as a distribution."""
    lengths = frame[field].map(lambda value: len(value) if isinstance(value, (list, tuple, set)) else None)
    counts = lengths.dropna().astype(int).value_counts().sort_index()
    return pd.DataFrame({"length": counts.index, "count": counts.to_numpy()})


def group_characteristics(frame: pd.DataFrame, group_column: str, fields: list[str]) -> pd.DataFrame:
    """Per group: its size, the mean and median of each numeric field, and the
    share of true among the filled values of each flag.

    `frame` holds one row per subject, already carrying the grouping column, so
    the same table serves every cut: group the subjects, then read the fields
    that describe them. Kinds the summariser cannot compress (text, dates,
    lists) are left out of the result.
    """
    kinds = column_kinds(frame[fields]) if fields else {}
    rows: list[dict[str, object]] = []
    for group, part in frame.groupby(group_column, dropna=False, sort=False):
        row: dict[str, object] = {group_column: group, "rows": len(part)}
        for field in fields:
            kind = kinds.get(field)
            if kind == "numeric":
                values = pd.to_numeric(part[field], errors="coerce")
                row[f"{field}_mean"] = round(float(values.mean()), 1)
                row[f"{field}_median"] = round(float(values.median()), 1)
            elif kind == "bool":
                filled = part[field].dropna()
                row[f"{field}_share"] = round(float(filled.mean()), 3) if len(filled) else None
        rows.append(row)
    return pd.DataFrame(rows)


def endpoint_pairs(frame: pd.DataFrame) -> pd.DataFrame:
    """Counts per (from label, to label) pair; empty unless both columns are present."""
    if not {"from_type", "to_type"} <= set(frame.columns):
        return pd.DataFrame()
    labelled = frame.assign(
        from_type=frame["from_type"].map(_label),
        to_type=frame["to_type"].map(_label),
    )
    return (
        labelled.groupby(["from_type", "to_type"], dropna=False)
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False, ignore_index=True)
    )


def mentions_label(frame: pd.DataFrame, label: str) -> pd.DataFrame:
    """Rows of an endpoint projection whose `from_type` or `to_type` is `label`.

    The columns hold either a single label (an `Endpoints`-style query) or a
    list (the raw `labels()` of a per-type query), so both are accepted.
    """
    if not {"from_type", "to_type"} <= set(frame.columns):
        return frame.iloc[0:0]

    def carries(value: object) -> bool:
        parts = value if isinstance(value, (list, tuple)) else [value]
        return label in [str(part) for part in parts]

    mask = frame["from_type"].map(carries) | frame["to_type"].map(carries)
    return frame[mask].reset_index(drop=True)


def _label(value: object) -> str:
    """Neo4j `labels()` arrives as a list; flatten it to a readable string."""
    return ",".join(str(part) for part in value) if isinstance(value, (list, tuple)) else str(value)
