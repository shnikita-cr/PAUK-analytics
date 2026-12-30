# Prediction

Stage 07 builds a row for each graph repository and marks the selection from
stage 03 without filtering the training matrix. It combines scientific,
GitHub, graph, people and text features. The stage writes coverage tables, the
pairwise association of the targets, snapshot cross-validation and
expanding-window results, predictions, and single-group and leave-one-group-out
comparisons.

Set the observation boundary with `--observed-through YYYY-MM-DD` on
`analysis/run_stage.py`. Temporal targets require dated records and adequate
coverage. Snapshot targets use current signals and cannot establish future
performance. See `docs/research/reuse-definition.md` for target definitions
and limitations.
