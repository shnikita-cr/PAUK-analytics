"""Prepare descriptive tables from an explicitly selected local query export."""
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

sys.path.insert(0, str(Path(__file__).resolve().parent / 'analysis' / 'common'))
from config import TABLES, NEO4J, table_filename
from neo4j_client import snapshot_directory


def main() -> None:
    import pandas as pd
    source = snapshot_directory()
    manifest = json.loads((source / 'manifest.json').read_text())
    # Keep the original analytical schema, which differs from the full graph tables.
    mapping = {f'shared/fields/{label}.cypher': (1, label) for label in
               ('Person', 'Publication', 'Repository', 'Department', 'Organization', 'GitHubProfile', 'LinkCandidate')}
    mapping.update({'shared/overview/Node_counts.cypher': (0, 'Nodes'),
                    'shared/overview/Relationship_counts.cypher': (0, 'Relationships'),
                    'shared/overview/Endpoints.cypher': (0, 'Endpoints'),
                    'joins/Matrix.cypher': (0, 'RepositoryMatrix'),
                    'joins/Intersections.cypher': (0, 'Intersections'),
                    'joins/Owners.cypher': (0, 'OwnerLinks'),
                    'joins/Implements.cypher': (0, 'Implements'),
                    'joins/Mentions.cypher': (0, 'Mentions'),
                    'joins/Contributions.cypher': (0, 'RepoDevelopers')})
    # Do not mix the active analytical tables of different snapshots.
    if TABLES.exists() and any(p.is_file() for p in TABLES.iterdir()):
        raise FileExistsError(f'Move existing analytical tables before activation: {TABLES}')
    if (NEO4J / 'pauk').exists():
        raise FileExistsError(f'Move existing projection snapshot before activation: {NEO4J / "pauk"}')
    TABLES.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=TABLES.parent) as temp:
        prepared = Path(temp) / 'tables'
        prepared.mkdir()
        for key, (index, label) in mapping.items():
            entry = manifest['queries'][key][index]
            frame = pd.read_json(source / entry['file'], lines=True)
            frame.to_parquet(prepared / table_filename(label), index=False)
        projection = Path(temp) / 'projection'
        projection.mkdir()
        for entries in manifest['queries'].values():
            for entry in entries:
                original = source / entry['file']
                relative = Path(entry['file']).relative_to('exports/01_descriptive_analytics')
                dest = projection / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(original, dest)
                entry['file'] = relative.as_posix()
        (projection / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False))
        TABLES.mkdir(exist_ok=True)
        for file in prepared.iterdir():
            file.replace(TABLES / file.name)
        shutil.move(str(projection), NEO4J / 'pauk')


if __name__ == '__main__':
    main()
