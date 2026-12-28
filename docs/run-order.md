# Run order

Use the local database captures described in [local-data.md](local-data.md).
Export the common and stage tables before running the analysis:

```bash
uv run python export_data.py --source neo4j
uv run python export_data.py --source neo4j --stage 01_descriptive_analytics
uv run python export_data.py --source neo4j --stage 02_graph_analytics
uv run python export_data.py --source neo4j --stage 05_social_analytics
```

Run stages in order. Supply the last day jointly covered by the observations:

```bash
uv run python analysis/run_stage.py --observed-through YYYY-MM-DD
```

Stage 03 uses local records by default. To collect missing GitHub and OpenAlex
data, pass `--collect` to the runner. This can require many API requests,
especially comparisons for every fork. The collector reuses completed files.
For a new capture, run `repository_events.py --refresh` and then
`full_fork_signals.py --refresh` before stages 07 to 09. Keep captures and
analysis outputs together. Set `GITHUB_TOKEN` in the local environment file.

Stage 04 creates a stratified candidate sample and a label template. Fill the
label and reference columns in `data/04_reuse_comparison/benchmark_labels.csv`.
Run stage 04 with `--evaluate-labels` to calculate candidate metrics. Stage 08
also evaluates combined and single-signal rules when the annotation matches
the current sample. Incomplete annotation produces a status file.

```bash
uv run python analysis/run_stage.py 04 08 09 --evaluate-labels
```

The last command requires stage 07 outputs before stage 08. The runner executes
scripts before notebooks in each folder. Use `--scripts-only` or
`--notebooks-only` for a single mode. Stage 02 can reuse its graph cache.
The older notebooks and report scripts in `docs/research/previous` retain
historical results and do not participate in the current run.
