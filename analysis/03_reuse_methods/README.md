# Reuse observations

Stage 03 classifies forks and records scientific links and code search candidates.
It also collects dated GitHub records for the full graph when the runner uses
`--collect`.

The collector writes per-repository JSONL files and a capture manifest under
`data/03_reuse_methods/repository_events/`. It covers forks, stars, default-branch
commits, pull requests, issues, releases and the recent activity feed. GitHub
does not expose a complete historical event log through these endpoints.
Deleted records, private activity and rewritten history can change the counts.

The stage writes `github_event_quality.csv` with pagination status, missing
dates and duplicate IDs. Fork comparisons use per-fork checkpoints. The
OpenAlex collector records completed source queries, including empty results,
in `citation_coverage.json`.

Run `uv run python analysis/run_stage.py 03 --collect --observed-through YYYY-MM-DD`
to collect records. The runner reuses completed captures. See
`docs/run-order.md` for refresh and offline execution.
