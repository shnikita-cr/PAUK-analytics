# Prediction

Stage 07 builds the repository matrix and evaluates snapshot and annual targets.
The selection from stage 03 marks rows without filtering the training matrix.
The stage writes coverage, target associations, predictions and metrics.
The temporal experiment compares GH, G, S, A, T and TOPIC separately and in
combinations. GraphSAGE runs when the optional GPU extra is present.

Use `uv run --extra gnn python analysis/run_stage.py 07 --observed-through YYYY-MM-DD`
for the full experiment. See `docs/research/graph-experiments.md` for definitions,
time boundaries and compute requirements.
