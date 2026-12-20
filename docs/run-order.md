# Run order

How to reproduce the analysis from the local database dumps. The first cell of every
notebook carries its own command: `uv run jupyter execute <path> --inplace`.

Notebook files are UTF-8. On Windows with a non-UTF-8 default code page, `jupyter
execute` reads them in the system code page and fails on Cyrillic text, so `.env`
sets `PYTHONUTF8=1`. Export the file before any command with
`set -a; . ./.env; set +a`; on a UTF-8 system the setting changes nothing.

## 1. Prepare the local databases

Copy `.env.example` to `.env` and set `NEO4J_SNAPSHOT` and `MONGO_SNAPSHOT` to
the restored dump identifiers (see `README.md`). Export the file into the shell
with `set -a; . ./.env; set +a`. Start the containers with `docker compose up -d`,
then restore the dumps as `docs/local-data.md` describes.

## 2. Export from the databases

Run both exports before the notebooks. `export_data.py` runs the Cypher files
under `queries/` and saves every result under the active snapshot, so the
notebooks read the newest capture and need no live connection.

```bash
uv run python export_data.py --source neo4j
uv run python export_data.py --source neo4j --stage 01_descriptive_analytics
```

- `--source neo4j` runs `queries/common/**` and writes `snapshot/exports/common/**`
  and the full `data/tables/<hash>/<database>/<snapshot>/full/` tables.
- `--stage 01_descriptive_analytics` runs `queries/01_descriptive_analytics/**`
  and writes `snapshot/exports/01_descriptive_analytics/**`, `snapshot/manifest.json`
  and the analytical tables `data/tables/node_*.parquet` and
  `data/tables/*.parquet` that `export_data.py::TABLE_QUERIES` names.

The MongoDB side needs no separate export here: `extract.py` in the next section
caches the collections and the fields it reads. `export_data.py --source mongo`
copies every collection of `MONGO_DB` whole; keep it for the case when a later
step needs a collection in full.

Here `snapshot` stands for
`data/source/neo4j/<sha256(NEO4J_URI)>/<NEO4J_DATABASE>/<NEO4J_SNAPSHOT>/`.

## 3. Stages

Run the folders in numeric order. Inside a folder, run the scripts first (they
fill `data/tables/` and `data/<stage>/`), then the notebooks in name order.

### 01_descriptive_analytics

1. `analysis/01_descriptive_analytics/extract.py` reads both databases and writes
   `repositories.jsonl`, `persons.jsonl`, `publications.jsonl`, `repo_links.jsonl`,
   `github_profiles.jsonl`, `graph_repositories.jsonl`,
   `graph_persons_github.jsonl`, `graph_profiles.jsonl`, `implements.jsonl` and
   `mentions.jsonl` into `data/tables/`.
2. `extract_people.py` writes `authored.jsonl`, `person_departments.jsonl` and
   `departments.jsonl`.
3. `itmo_repos.py` writes `data/tables/repo_ownership.json`.
4. `analysis/01_descriptive_analytics/openalex_people.py` writes
   `data/tables/openalex_people.jsonl`.
5. Notebooks in name order: `00_overview`, `01_counts`, `01_publication`,
   `02_person`, `03_repository`, `04_github_profile`, `05_department`,
   `06_organization`, `07_link_candidate`, `08_correlations`, `09_concentration`,
   `10_temporal_analysis`, `11_scientific_activity`, `12_relationships`,
   `13_department_topics`.

Diagnostics: `validate_implements.py` (console only), `inventory.py` (needs
`data/tables/forks_by_repo.json` from stage 03). `01_audit.py` runs after stages
03 and 07: it reads `data/03_reuse_methods/forks_classified.json`, `panel.json`
and `data/07_prediction/analytics_dataset.csv`, and writes
`data/01_descriptive_analytics/pipeline-audit.json`, which the stage 08 report
scripts and the final notebook read.

### 02_graph_analytics

Run the graph export and calculation before the numbered notebooks:

```bash
uv run python export_data.py --source neo4j --stage 02_graph_analytics
uv run python analysis/02_graph_analytics/run.py
```

The script can also use an existing pair of common All exports from the active capture.
Run `00_overview` through `06_snapshots` in numeric order. See
`analysis/02_graph_analytics/README.md` for graph definitions and result tables.
`eda_graph.ipynb` and `eda_joins.ipynb` use the stage 01 query results.

### 03_reuse_methods

1. `forks.py` (GitHub) writes `data/tables/forks_by_repo.json`.
2. `owners.py` (GitHub) writes `data/tables/fork_owners.json`.
3. `compare.py` (GitHub) writes `data/tables/fork_compare.json`.
4. `prs.py` (GitHub) writes `data/tables/fork_pulls.json`.
5. `classify.py` writes `data/03_reuse_methods/forks_classified.json`,
   `data/03_reuse_methods/panel.json`, `data/01_descriptive_analytics/selection.json`
   and `data/01_descriptive_analytics/selection-funnel.json`.
6. `openalex_citations.py` (OpenAlex) writes `data/tables/openalex_cited_by.jsonl`.
7. `corpus.py` (GitHub) writes `data/tables/corpus.jsonl`.
8. `history.py` (GitHub) writes `data/tables/star_history.json`.
9. `imports_deps/01_pypi_names.py` (PyPI) writes `data/03_reuse_methods/pypi_names.json`.
10. `imports_deps/02_downstream.py` (GitHub) writes
    `data/03_reuse_methods/code_downstream.jsonl`.
11. `fedot/01_family.py` and `fedot/02_dependents.py` write the
    `data/03_reuse_methods/fedot_*.json` files.
12. `eda_reuse.ipynb` runs last.

Diagnostics: `inspect_forks.py`, `derivatives.py` (both read
`data/03_reuse_methods/forks_classified.json`), `git_activity_to_csv.py` (local
git history into `data/source/github/cache/git_activity/`).

### 04_reuse_comparison

No notebooks. `split.py` (console only), then `reuse_matrix.py` writes
`data/04_reuse_comparison/reuse_matrix.csv`. `reuse_matrix.compute` is imported by
the stage 08 report scripts and the final notebook.

### 05_social_analytics

No notebooks. `contact_analysis.py` reads Neo4j through `neo4j_client.query`, so
the stage 01 export must have run, and writes
`data/source/github/cache/charts/`.

### 06_statistical_validation

No notebooks. `sensitivity.py` writes
`data/06_statistical_validation/sensitivity.md` after stage 03.

### 07_prediction

1. `dataset.py` reads the stage 03 panel and the `data/tables/` files and writes
   `data/07_prediction/analytics_dataset.csv`, `analytics_dataset_predictive.csv`
   and `analytics_dataset.md`.
2. Notebooks: `features_analysis.ipynb`, `pauk_eda_analysis.ipynb`,
   `pauk_full_analysis_v2.ipynb`.

### 08_research_paper

1. `issue.py` writes `data/08_research_paper/issue_pauk.md`.
2. `report/01_tables.py` writes `summary.json`, `forks.csv`, `report_tables.md`.
3. `report/02_checks.py`, `report/03_variants.py`, `report/04_final.py`,
   `report/05_examples.py` (console only), `report/06_appendix.py` writes
   `appendix.md`.
4. `report/07_interim.py` writes `report_interim.md` and figures.
5. `report/08_structured.py` imports `reuse_matrix.compute` and writes
   `report_interim.md` (overwrites `07`) and `report_questions.md`.
6. `report/10_notebook.py` builds and executes
   `analysis/08_research_paper/pauk_scientific_answers.ipynb`. There is no `09`.
7. `pauk_scientific_answers.ipynb` runs last.

## Cross-folder artifacts

`analysis/03_reuse_methods/classify.py` is the only script that writes into another
stage folder. It writes `data/01_descriptive_analytics/selection.json`, and
`04_reuse_comparison/split.py`, `04_reuse_comparison/reuse_matrix.py`,
`06_statistical_validation/sensitivity.py`, `03_reuse_methods/imports_deps/01_pypi_names.py`,
`03_reuse_methods/imports_deps/02_downstream.py`, `08_research_paper/issue.py`, the
stage 08 report scripts `01`, `02`, `04`, `05`, `06`, `08` and
`pauk_scientific_answers.ipynb` read it. `report/07_interim.py` reads
`selection-funnel.json`.

`analysis/07_5_graph_visualization/` is empty.
