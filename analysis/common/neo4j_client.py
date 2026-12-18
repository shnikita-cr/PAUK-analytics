"""Local, read-only Neo4j queries with a snapshot-specific disk cache."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from config import CONFIG, NEO4J, ROOT  # noqa: E402


def query(
    cypher: str,
    *,
    snapshot: str,
    profile: str = "pauk",
    database: str | None = None,
    parameters: dict | None = None,
) -> dict:
    """Return rows and missing-property notices; cache exact query inputs."""
    if not snapshot.strip():
        raise ValueError("A snapshot identifier is required")
    settings = CONFIG["neo4j"][profile]
    uri = settings["uri"]
    if urlsplit(uri).hostname not in {"localhost", "127.0.0.1", "::1", "neo4j"}:
        raise ValueError("Only local Neo4j is permitted")
    database = database or settings["database"]
    parameters = parameters or {}
    key = json.dumps([profile, uri, database, snapshot, cypher, parameters],
                     sort_keys=True, ensure_ascii=False, allow_nan=False)
    target = NEO4J / "cache" / (hashlib.sha256(key.encode()).hexdigest() + ".json")
    if target.is_file():
        return json.loads(target.read_text(encoding="utf-8"))

    from dotenv import load_dotenv
    from neo4j import GraphDatabase, RoutingControl

    load_dotenv(ROOT / ".env")
    with GraphDatabase.driver(uri, auth=(os.getenv("NEO4J_USER", "neo4j"),
                                           os.environ[settings["password_env"]])) as driver:
        records, summary, _ = driver.execute_query(
            cypher, parameters_=parameters, database_=database, routing_=RoutingControl.READ
        )
        if summary.counters.contains_updates or summary.counters.contains_system_updates:
            raise RuntimeError("Query returned update counters; refusing to cache")
        result = {"rows": [record.data() for record in records],
                  "notices": [status.status_description for status in summary.gql_status_objects]}
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent, delete=False) as stream:
        temporary = Path(stream.name)
        json.dump(result, stream, ensure_ascii=False, default=str)
    try:
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)
    return json.loads(target.read_text(encoding="utf-8"))
