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
| analysis/07_5_graph_visualization | Interactive graph exploration |
| analysis/08_research_paper | Research reports |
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
property maps as JSON strings. Existing analytical projections have a separate
schema and are not overwritten by an export.

Existing notebooks continue to read the previously prepared analytical tables.
To activate a new projection export, first move the existing files directly
under `data/tables/` and `data/source/neo4j/pauk/` to a backup location, then
run `uv run python activate_snapshot.py`. OpenAlex enrichment and other
stage-specific tables must be regenerated for the new snapshot.

Use `uv run jupyter lab` and run descriptive notebooks in numeric order.
Do not query the running PAUK service. Use only a restored local database.
