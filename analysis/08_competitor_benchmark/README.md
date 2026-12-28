# Comparison with related methods

Stage 08 compares baseline ranks and models on common targets and folds.
It reports paired average precision differences and feature ablations.
A separate candidate comparison uses independent stage 04 labels and holds
out source repositories. It reports incomplete annotation status when labels
or references are missing.

Stage 07 metrics and stage 04 annotations provide the inputs. See
`docs/research/related-work.md` for the connection to published methods.
Run `uv run python analysis/run_stage.py 08`.
