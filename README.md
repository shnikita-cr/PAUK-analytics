# PAUK-analytics

Analytics and research on reuse of ITMO open-source code. Runs on the PAUK project
data: MongoDB and Neo4j dumps.

## Layout

- `analysis/`: scripts `01`..`21` on forks and derivative repositories of ITMO,
  from classification to the dataset table. Intermediate data (`data/`, `raw/`,
  `cache/`, `out/`) sits next to them and stays out of git.
- `analysis/itmo_github_orgs.json`: ITMO GitHub organizations, needed by scripts
  `02` and `07`.
- `scripts/git_activity_to_csv.py`: commit history to CSV by branches.
- `scripts/contact_analysis.py`: contacts against publication counts, reads Neo4j.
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
uv run python analysis/02_itmo_repos.py
```

Scripts using the GitHub API (`03_forks.py`, `05_compare.py`, `06_prs.py`,
`09_owners.py`, `16_fedot_dependents.py`) need `GITHUB_TOKEN` and run through
`uv run`.

## Checks

CI runs `uv run ruff check` and a syntax check on every push to `main` and every
pull request. For a local hook, run `uv run pre-commit install` once.
