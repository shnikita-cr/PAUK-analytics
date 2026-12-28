# Run order

How to reproduce the analysis from the local database dumps. One command runs a
stage folder:

```bash
uv run python analysis/run_stage.py 03
uv run python analysis/run_stage.py 03 04 05 06 07 08 --observed-through YYYY-MM-DD
uv run python analysis/run_stage.py
```

`analysis/run_stage.py` accepts stage numbers or folder paths; with no arguments it
runs all stages in numeric order. For every folder it first executes `run.py`, then
the notebooks in file name order with `jupyter execute --inplace`, so saved tables
and figures are already present when the notebooks run. It loads `.env` into the
child processes and forwards `--observed-through`, `--collect` and
`--evaluate-labels` to the stage scripts that read them.

| Flag | Effect |
|---|---|
| `--scripts-only` | Run `run.py` in each selected folder, skip notebooks |
| `--notebooks-only` | Run notebooks in each selected folder, skip `run.py` |
| both flags together | Run scripts and notebooks, same as no flags |
| `--observed-through YYYY-MM-DD` | Observation cutoff for stages 03 and 07 |
| `--collect` | Allow GitHub and OpenAlex acquisition in stage 03; default is offline |
| `--evaluate-labels` | Include benchmark metrics in stage 04 |

Notebook files are UTF-8. On Windows with a non-UTF-8 default code page, `jupyter
execute` reads them in the system code page and fails on Cyrillic text, so `.env`
sets `PYTHONUTF8=1`. `analysis/run_stage.py` passes it through; for a direct
`jupyter execute` call, export the file first with `set -a; . ./.env; set +a`.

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
uv run python export_data.py --source neo4j --stage 02_graph_analytics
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

Run the folders in numeric order with `analysis/run_stage.py`. Inside a folder,
`run.py` runs the scripts first (they fill `data/tables/` and `data/<stage>/`),
then the runner executes the notebooks in name order.

### 01_descriptive_analytics

Run `analysis/01_descriptive_analytics/run.py` before the notebooks. It runs
`extract.py`, `extract_people.py`, `itmo_repos.py`, `openalex_people.py` and
writes scientific tables and department topics under
`data/01_descriptive_analytics/<connection hash>/<database>/<snapshot>/`.
The extract scripts retain shared source tables in `data/tables/`.

Notebooks in name order: `00_overview`, `01_counts`, `01_publication`,
`02_person`, `03_repository`, `04_github_profile`, `05_department`,
`06_organization`, `07_link_candidate`, `08_correlations`, `09_concentration`,
`10_temporal_analysis`, `11_scientific_activity`, `12_relationships`,
`13_department_topics`.

Additional console checks: `validate_implements.py`, `inventory.py` (needs
`data/tables/forks_by_repo.json` from stage 03) and `pipeline_audit.py`. The
audit runs after stages 03 and 07: it reads `data/03_reuse_methods/forks_classified.json`,
`panel.json` and `data/07_prediction/analytics_dataset.csv`, and writes
`data/01_descriptive_analytics/pipeline-audit.json` for the older stage 08 report
generators.

### 02_graph_analytics

Run the calculation on the exported capture before the numbered notebooks:

```bash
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
5. `classify.py --observed-through YYYY-MM-DD` writes `data/03_reuse_methods/forks_classified.json`,
   `data/03_reuse_methods/panel.json`, `data/03_reuse_methods/selection.json`
   and `data/03_reuse_methods/selection-funnel.json`.
6. `openalex_citations.py` (OpenAlex) writes `data/tables/openalex_cited_by.jsonl`.
7. `corpus.py` (GitHub) writes `data/tables/corpus.jsonl`.
8. `history.py` (GitHub) writes `data/03_reuse_methods/star_history.json` and
   `data/03_reuse_methods/star_history_daily.csv`. The fork source retains each
   fork ID and creation date in `data/tables/forks_by_repo.json`.
9. `imports_deps/pypi_names.py` (PyPI) writes `data/03_reuse_methods/pypi_names.json`.
10. `imports_deps/downstream.py` (GitHub) writes
    `data/03_reuse_methods/code_downstream.jsonl`.
11. `fedot/family.py` and `fedot/dependents.py` write the
    `data/03_reuse_methods/fedot_*.json` files.
12. `eda_reuse.ipynb` runs last.

Diagnostics: `inspect_forks.py`, `derivatives.py` (both read
`data/03_reuse_methods/forks_classified.json`), `git_activity_to_csv.py` (local
git history into `data/source/github/cache/git_activity/`).

### 04_reuse_comparison

No notebooks. `split.py` writes `repository_split.csv`; `reuse_matrix.py` writes
`reuse_matrix.csv`, `repository_reuse_counts.csv` and `reuse_overlap.csv` under
`data/04_reuse_comparison/`. `reuse_matrix.compute` is imported by
the stage 08 report scripts and the final notebook.

### 05_social_analytics

No notebooks. Export `05_social_analytics` through `export_data.py`, then run
`contact_analysis.py`. It reads the local query cache and writes
`contacts_dataset.csv`, `correlations.csv` and figures under
`data/05_social_analytics/<connection hash>/<database>/<snapshot>/`.

### 06_statistical_validation

No notebooks. `sensitivity.py` writes `sensitivity.csv`,
`repository_signals.csv` and `sensitivity.md` under
`data/06_statistical_validation/` after stage 03.

### 07_prediction

1. `dataset.py` reads the stage 03 panel and the `data/tables/` files and writes
   `data/07_prediction/analytics_dataset.csv`, `analytics_dataset_predictive.csv`
   and `analytics_dataset.md`.
2. `temporal.py --observed-through YYYY-MM-DD` builds and evaluates dated-event features.
3. `temporal_validation.ipynb` presents temporal metrics. The other notebooks describe snapshot and retrospective associations; do not use their grouped random-fold scores as future-year forecasting results.

### 08_research_paper

`run.py` runs `research_tables.py` and the runner then executes `current_results.ipynb`
and `pauk_scientific_answers.ipynb` in name order.

The older report generators run on demand in this order:

1. `issue.py` writes `data/08_research_paper/issue_pauk.md`.
2. `report/tables.py` writes `summary.json`, `forks.csv`, `report_tables.md`.
3. `report/checks.py`, `report/variants.py`, `report/final.py`,
   `report/examples.py` (console only), `report/appendix.py` writes `appendix.md`.
4. `report/interim.py` writes `report_interim.md` and figures.
5. `report/structured.py` imports `reuse_matrix.compute` and writes
   `report_interim.md` (overwrites `interim.py`) and `report_questions.md`.
6. `report/notebook.py` builds and executes
   `analysis/08_research_paper/pauk_scientific_answers.ipynb`. There is no `09`.

## Cross-stage artifacts

Stage 03 owns the repository selection and its funnel (`selection.json` and
`selection-funnel.json`). Re-run the local classification to create these
files before stages 04, 06 and 08. Shared source data remain under
`data/tables/`; each analysis writes its own result tables under its stage directory.

Stage 07 assembles the prediction dataset from source and analytical tables.
It determines the cutoff dates, selects features and handles missing values.
Current graph statistics alone cannot establish a person's or repository's
historical graph state.

`analysis/07_5_graph_visualization/` is empty.


## Current post-graph research experiment

After the updated stages 01 and 02 and the local stage 03 acquisition, use:

```bash
uv run python analysis/run_stage.py 03 04 05 06 07 08 --observed-through YYYY-MM-DD
```

Replace the date with the latest day jointly covered by the local GitHub lists
and comparisons, based on acquisition records. Stage 05 runs the
`05_social_analytics` query export before `contact_analysis.py`. The command
issues no GitHub/OpenAlex requests. It recalculates stages 03, 04, 05, 06, 07
and 08, including their notebooks.

The run builds a reproducible benchmark annotation sample. Complete
`data/04_reuse_comparison/benchmark_labels.csv` according to
`docs/research/experiment.md`. Then add `--evaluate-labels` to include benchmark
metrics. The script retains the annotation file on repeated runs.

Use the tables and figures from `analysis/07_prediction/temporal_validation.ipynb`
and `analysis/08_research_paper/current_results.ipynb` for the research
presentation, rather than earlier stored results. See
`docs/research/related-work.md` and `docs/research/presentation-outline.md`.
