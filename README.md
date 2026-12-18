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

Install project dependencies with `uv sync`. The one-time layout migration is
`uv run python migrate_layout.py`. It moves saved data, converts the compact
CSV tables to Parquet, creates relational Parquet tables from saved query
projections, and moves superseded paths into `tmp/layout-backup/`.
The original JSONL graph snapshot remains available.

Use `uv run jupyter lab` and run the descriptive notebooks in numeric order.
For local database restore, see docs/local-data.md. To capture queries after
restoring a local snapshot:

```bash
uv run python analysis/01_descriptive_analytics/dump_queries.py --snapshot <snapshot-id>
```

Choose a unique snapshot ID for the restored dump. The cache key includes
profile, database, snapshot, query and parameters. Configuration is in
config.toml; credentials come from .env. The query export captures saved query
tables; preparing additional compact analytical tables is a separate step.
The prior compact CSV tables are converted during migration.

The existing GitHub and OpenAlex scripts retain their algorithms. New network
requests are subject to the research instructions. Do not query the running
PAUK service.
