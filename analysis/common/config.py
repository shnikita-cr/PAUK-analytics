"""Repository configuration and locations of shared data."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
DATA = ROOT / "data"
TABLES = DATA / "tables"
NEO4J = DATA / "source" / "neo4j"
MONGO = DATA / "source" / "mongo"
GITHUB = DATA / "source" / "github"
OPENALEX = DATA / "source" / "openalex"


def stage_data(stage: str) -> Path:
    return DATA / stage


NODE_LABELS = frozenset(['Person', 'Repository', 'Publication', 'Department', 'GitHubProfile', 'LinkCandidate', 'Organization'])

def table_filename(name: str) -> str:
    return f"node_{name}.parquet" if name in NODE_LABELS else f"{name}.parquet"
