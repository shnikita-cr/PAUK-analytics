"""Remove superseded query entry points after unpacking the update."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for name in ('dump_queries.py', 'graph_queries.py'):
    (ROOT / 'analysis' / '01_descriptive_analytics' / name).unlink(missing_ok=True)
