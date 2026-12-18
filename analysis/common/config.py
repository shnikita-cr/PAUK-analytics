"""Repository configuration and locations of shared data."""

from __future__ import annotations

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONFIG = tomllib.loads((ROOT / "config.toml").read_text(encoding="utf-8"))
TABLES = ROOT / CONFIG["paths"]["tables"]
NEO4J = ROOT / CONFIG["paths"]["neo4j"]
MONGO = ROOT / CONFIG["paths"]["mongo"]
GITHUB = ROOT / CONFIG["paths"]["github"]
OPENALEX = ROOT / CONFIG["paths"]["openalex"]


def stage_data(stage: str) -> Path:
    return ROOT / "data" / stage


def artifact(name: str) -> Path:
    """Resolve a named cross-stage result."""
    return ROOT / CONFIG["artifacts"][name]


NODE_LABELS = frozenset(['Person', 'Repository', 'Publication', 'Department', 'GitHubProfile', 'LinkCandidate', 'Organization'])

def table_filename(name: str) -> str:
    return f"node_{name}.parquet" if name in NODE_LABELS else f"{name}.parquet"
