"""Export named queries or full local database snapshots."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / 'analysis' / 'common'))
from cache import digest, write_json
from config import ROOT, TABLES, table_filename
from data import save_full_table
from neo4j_client import query, snapshot_directory
from settings import required

# Analytical table per exported query: query path to (result index, table name).
TABLE_QUERIES = {f"shared/fields/{label}.cypher": (1, label) for label in (
    "Person", "Publication", "Repository", "Department", "Organization", "GitHubProfile", "LinkCandidate")}
TABLE_QUERIES.update({
    "shared/overview/Node_counts.cypher": (0, "Nodes"),
    "shared/overview/Relationship_counts.cypher": (0, "Relationships"),
    "shared/overview/Endpoints.cypher": (0, "Endpoints"),
    "joins/Matrix.cypher": (0, "RepositoryMatrix"),
    "joins/Intersections.cypher": (0, "Intersections"),
    "joins/Owners.cypher": (0, "OwnerLinks"),
    "joins/Implements.cypher": (0, "Implements"),
    "joins/Mentions.cypher": (0, "Mentions"),
    "joins/Contributions.cypher": (0, "RepoDevelopers"),
})


def build_tables(target: Path, projections: dict) -> None:
    import pandas as pd
    TABLES.mkdir(parents=True, exist_ok=True)
    for key, (index, label) in TABLE_QUERIES.items():
        entry = next(item for item in projections[key] if item["index"] == index)
        frame = pd.read_json(target / entry["file"], lines=True)
        # Analytical tables keep list and object properties as their literal text,
        # so a column that mixes a list with a scalar stays one parquet type.
        frame = frame.map(lambda value: str(value) if isinstance(value, (list, dict)) else value)
        frame.to_parquet(TABLES / table_filename(label), index=False)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', choices=['neo4j', 'mongo'], required=True)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument('--query')
    selection.add_argument('--stage')
    parser.add_argument('--refresh', action='store_true')
    args = parser.parse_args()
    if args.source == 'mongo':
        if args.query or args.stage:
            parser.error('Query and stage apply only to Neo4j')
        from urllib.parse import urlsplit
        from pymongo import MongoClient
        from mongo import documents
        uri, database = required('MONGO_URI'), required('MONGO_DB')
        if urlsplit(uri).hostname not in {"localhost", "127.0.0.1", "::1", "mongo"}:
            raise ValueError("Only local MongoDB is permitted")
        with MongoClient(uri) as client:
            names = client[database].list_collection_names()
        for name in names:
            documents(name, refresh=args.refresh, offline=False)
        return
    root = ROOT / 'queries'
    if args.query:
        paths = [root / (args.query + '.cypher')]
    else:
        folder = (root / (args.stage or 'common')).resolve()
        if not folder.is_relative_to(root):
            parser.error('Invalid stage')
        paths = sorted(folder.rglob('*.cypher'))
    if not paths:
        parser.error('No queries found')
    target = snapshot_directory()
    entries = {}
    projections = {}
    for path in paths:
        name = path.relative_to(root).with_suffix('').as_posix()
        result = query(name, refresh=args.refresh, offline=False)
        rows = result['rows']
        output = target / 'exports' / (name + '.jsonl')
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('w', encoding='utf-8') as stream:
            for row in rows:
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        entries[name] = {'rows': len(rows), 'query_hash': digest(path.read_text()), 'file': str(output.relative_to(target))}
        if name.startswith('common/'):
            _, kind, label = name.split('/')
            save_full_table(kind, label, rows)
        if name.startswith('01_descriptive_analytics/') and '__' in path.stem:
            relative = path.relative_to(root / '01_descriptive_analytics')
            stem, index = relative.stem.rsplit('__', 1)
            key = (relative.parent / (stem + '.cypher')).as_posix()
            projections.setdefault(key, []).append({'index': int(index), 'file': str(output.relative_to(target)),
                'rows': len(rows), 'missing': sorted({match for notice in result['notices'] for match in re.findall(r'property `([^`]+)` does not exist', notice)}), 'query': path.read_text()})
        print(name, len(rows))
    if args.stage == "01_descriptive_analytics":
        for group in projections.values():
            group.sort(key=lambda item: item["index"])
        write_json(target / "manifest.json", {"captured_at": required("NEO4J_SNAPSHOT"), "queries": projections})
        build_tables(target, projections)
    write_json(target / ('manifest-' + digest(sorted(entries)) + '.json'), entries)


if __name__ == '__main__':
    main()
