# Candidate comparison

Builds a stratified sample of source and downstream pairs. The label file accepts yes, no and uncertain with a reference for definite labels. The current labels are machine-assisted (`model_assisted`), not an independent manual annotation; a second independent pass over a subset and an agreement figure (Cohen's kappa) are still required.

Stage 03 signals. Use --evaluate-labels for annotated metrics.

Run `uv run python analysis/run_stage.py 04` with the required inputs.
