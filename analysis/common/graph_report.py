"""Read saved graph query results without connecting to Neo4j."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from neo4j_client import snapshot_directory


@dataclass(frozen=True)
class QueryResult:
    statement: str
    frame: pd.DataFrame
    missing: tuple[str, ...]


def manifest() -> dict:
    return json.loads((snapshot_directory() / "manifest.json").read_text(encoding="utf-8"))


def load_results(key: str) -> list[QueryResult]:
    entries = manifest()["queries"][key]
    results = []
    for entry in entries:
        path = snapshot_directory() / entry["file"]
        with path.open(encoding="utf-8") as stream:
            rows = [json.loads(line) for line in stream if line.strip()]
        results.append(QueryResult(entry["query"], pd.DataFrame(rows), tuple(entry["missing"])))
    return results


def load_group(group: str) -> dict[str, list[QueryResult]]:
    return {Path(key).stem: load_results(key)
            for key in manifest()["queries"] if str(Path(key).parent).replace("\\", "/") == group}


def is_filled(value: object) -> bool:
    """True when a cell carries a real value: not null and not an empty container."""
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) > 0
    if value is None or value is pd.NA or value is pd.NaT:
        return False
    if isinstance(value, float) and pd.isna(value):
        return False
    return not (isinstance(value, str) and not value.strip())


def field_coverage(frame: pd.DataFrame) -> pd.DataFrame:
    """Per column: filled count, total rows and filled share, best filled first."""
    total = len(frame)
    rows = []
    for column in frame.columns:
        # Iterate values instead of Series.map: on an Arrow-backed string column
        # map goes through astype(object), which crashes pyarrow on long text.
        filled = sum(is_filled(value) for value in frame[column])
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
