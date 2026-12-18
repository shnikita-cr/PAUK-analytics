"""Named read-only Cypher queries with isolated snapshot caches."""
import json
from pathlib import Path
from urllib.parse import urlsplit

from cache import cached, digest
from config import NEO4J, ROOT
from settings import required


def snapshot_directory(snapshot: str | None = None) -> Path:
    uri = required('NEO4J_URI')
    database = required('NEO4J_DATABASE')
    snapshot = snapshot or required('NEO4J_SNAPSHOT')
    for value in (database, snapshot):
        if not value or Path(value).name != value or value in ('.', '..') or '\\' in value:
            raise ValueError('Invalid database or snapshot name')
    return NEO4J / digest(uri) / database / snapshot


def query(name: str, *, snapshot: str | None = None, parameters: dict | None = None,
          refresh: bool = False, offline: bool = True) -> dict:
    root = ROOT / 'queries'
    path = (root / (name + '.cypher')).resolve()
    if not path.is_relative_to(root):
        raise ValueError('Query outside queries directory')
    cypher = path.read_text(encoding='utf-8')
    params = parameters or {}
    target = snapshot_directory(snapshot) / 'queries' / (digest([cypher, params]) + '.json')

    def fetch() -> dict:
        from neo4j import GraphDatabase, RoutingControl
        uri = required('NEO4J_URI')
        if urlsplit(uri).hostname not in {'localhost', '127.0.0.1', '::1', 'neo4j'}:
            raise ValueError('Only local Neo4j is permitted')
        with GraphDatabase.driver(uri, auth=(required('NEO4J_USER'), required('NEO4J_PASSWORD'))) as driver:
            records, summary, _ = driver.execute_query(cypher, parameters_=params,
                database_=required('NEO4J_DATABASE'), routing_=RoutingControl.READ)
            if summary.counters.contains_updates or summary.counters.contains_system_updates:
                raise RuntimeError('Unexpected write query')
            return {'rows': json.loads(json.dumps([record.data() for record in records], default=str)),
                    'notices': [status.status_description for status in summary.gql_status_objects]}
    return cached(target, fetch, refresh=refresh, offline=offline)
