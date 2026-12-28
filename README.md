# PAUK-analytics

Research on local PAUK MongoDB and Neo4j exports.

## Layout

| Location | Responsibility |
|---|---|
| analysis/common | Shared configuration, API helpers, Neo4j query cache and saved query reader |
| analysis/01_descriptive_analytics | Descriptive notebooks and extraction |
| analysis/02_graph_analytics | Graph and relationship analysis |
| analysis/03_reuse_methods | Forks, imports, dependencies and scientific reuse |
| analysis/04_reuse_comparison | Reuse comparisons |
| analysis/05_social_analytics | Social analysis |
| analysis/06_statistical_validation | Statistical checks |
| analysis/07_prediction | Feature table and experiments |
| analysis/08_competitor_benchmark | Comparisons with baseline methods |
| analysis/09_research_paper | Research reports |
| data/source | Raw database and API exports, query snapshots and caches |
| data/tables | Common extracted tables, node_ and rel_ Parquet tables |
| data/<stage> | Outputs from the corresponding stage |

The research sequence and acceptance checks are in local-instructions/00_Порядок_работы.md.
Data and local instructions stay out of git.

## Local use

Install dependencies with `uv sync`. Fill `.env` using `.env.example`.
Connection settings have no Python defaults. Set `NEO4J_SNAPSHOT` and
`MONGO_SNAPSHOT` to the actual restored dump identifiers.

```bash
uv run python export_data.py --source neo4j
uv run python export_data.py --source neo4j --stage 01_descriptive_analytics
uv run python export_data.py --source neo4j --query common/nodes/Person
uv run python export_data.py --source mongo
```

Use `--refresh` only for an unchanged restored snapshot; use a new snapshot ID
for a different dump. The Neo4j cache is isolated by URI, database, snapshot,
query text and parameters. Named Cypher files are under `queries/`.
The full export includes all node labels and relationship types through the
`All.cypher` queries, with complete property maps. Full Parquet tables keep
property maps as JSON strings. The descriptive stage also writes the analytical
tables as `data/tables/node_*.parquet`.

The descriptive export writes the query results under the snapshot
directory together with `manifest.json`, so the notebooks read the newest
snapshot without a separate activation step. OpenAlex enrichment and other
stage-specific tables must be regenerated for the new snapshot.

The reuse definition is in [docs/research/reuse-definition.md](docs/research/reuse-definition.md).
The full run order, folder by folder, is in `docs/run-order.md`. Export `.env`
into the shell with `set -a; . ./.env; set +a` before running a notebook, so the
`PYTHONUTF8=1` setting in `.env` reaches `jupyter execute`. Use
`uv run jupyter lab` and run descriptive notebooks in numeric order.
Do not query the running PAUK service. Use only a restored local database.
