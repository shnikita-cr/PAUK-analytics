# PAUK-analytics

Analytics and research on the PAUK project data: MongoDB and Neo4j dumps.

## Layout

- `analysis/pipeline/`: reproducible build of the dataset (extraction,
  classification, the fork panel and the dataset table).
- `analysis/adhoc/`: scripts written for one moment (report tables, appendices,
  issue drafts, commit-history and contact dumps, one-off checks). Scripts that
  share a goal sit in a numbered subfolder (`report/`, `fedot/`); the rest stay
  in `analysis/adhoc/` without a number.
- `analysis/notebooks/`: Jupyter notebooks for exploration and display.
- `analysis/itmo_github_orgs.json`: ITMO organizations needed by `03` and `08`.
- `data/`: intermediate data for the analysis (extracted `*.jsonl` plus `raw/`,
  `cache/` and `out/`). Stays out of git.
- `compose.yml`: local MongoDB and Neo4j for the analysis.

## Local data

Start the databases:

```bash
docker compose up -d
```

Restore a dump fetched from the server into them. The fetch and load steps are in
`docs/local-data.md`.

Create `.env` from the example and export it before running the scripts, so they
reach the local databases:

```bash
cp .env.example .env
set -a; . ./.env; set +a
uv run python analysis/pipeline/03_itmo_repos.py
```

Scripts using the GitHub API (`pipeline/04_forks.py`, `pipeline/05_compare.py`,
`pipeline/06_prs.py`, `pipeline/07_owners.py`, `pipeline/10_corpus.py`,
`adhoc/fedot/02_dependents.py`) need `GITHUB_TOKEN` and run through `uv run`.

## Checks

CI runs `uv run ruff check` and a syntax check on every push to `main` and every
pull request. For a local hook, run `uv run pre-commit install` once.
