# Competitor benchmark

Stage 08 compares matched temporal predictions, reports repository bootstrap
intervals, and summarizes results by scientific field. It also evaluates candidate
rules, a calendar-year citation task, and local software metric inputs when
available. Status files distinguish missing inputs from completed comparisons.

See `docs/research/graph-experiments.md` for comparison boundaries and the local
code metric schema. Run after stage 07.

`literature_comparison.py` compares literature-inspired feature baselines
with graph extensions on matched repository-year predictions. It writes
`literature_graph_comparison.csv` and `literature_graph_by_year.csv`.
These comparisons adapt feature families to PAUK targets. See
`docs/research/related-work.md` for the limits of each comparison.

## External experiments

Run `gitscholar_external.py --download --observed-through YYYY-MM-DD` and
`bhattarai_external.py --download` separately. They use pinned external
datasets and write their own metrics and manifests under stage 08.
The date is the assumed end of citation coverage. See
`docs/research/related-work.md` for selection and timing limits.
