"""Full graph tables derived from saved query rows."""
import json
from pathlib import Path

from config import ROOT
from neo4j_client import snapshot_directory


def full_tables_directory() -> Path:
    return ROOT / 'data' / 'tables' / snapshot_directory().relative_to(ROOT / 'data' / 'source' / 'neo4j') / 'full'


def save_full_table(kind: str, label: str, rows: list[dict]) -> Path:
    import pandas as pd
    prefix = 'node' if kind == 'nodes' else 'rel'
    target = full_tables_directory() / f'{prefix}_{label}.parquet'
    target.parent.mkdir(parents=True, exist_ok=True)
    # A JSON property map retains heterogeneous fields without Arrow type coercion.
    records = [{**row, 'properties': json.dumps(row['properties'], ensure_ascii=False)} for row in rows]
    columns = (["node_id", "labels", "properties"] if kind == "nodes" else
               ["relationship_id", "source_id", "target_id", "source_labels", "target_labels", "relationship_type", "properties"])
    pd.DataFrame(records, columns=columns).to_parquet(target, index=False)
    return target


def load_nodes(label: str):
    import pandas as pd
    return pd.read_parquet(full_tables_directory() / f'node_{label}.parquet')


def load_relationships(label: str):
    import pandas as pd
    return pd.read_parquet(full_tables_directory() / f'rel_{label}.parquet')
