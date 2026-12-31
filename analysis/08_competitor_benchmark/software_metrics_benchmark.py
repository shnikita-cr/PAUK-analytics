"""Compare code-metric baselines when local code measurements exist."""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "07_prediction"))
from research_experiments import evaluate_experiments  # noqa: E402

sys.path.insert(0, str(ROOT / "common"))
from config import DATA, stage_data  # noqa: E402

INPUT = DATA / "source" / "code_metrics" / "repository_year.csv"
OUT = stage_data("08_competitor_benchmark")
CODE = ["loc", "files", "classes", "methods", "complexity"]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    result = OUT / "software_metrics_benchmark.csv"
    result.unlink(missing_ok=True)
    if not INPUT.exists():
        status = {"status": "missing_local_code_metrics", "input": str(INPUT.relative_to(DATA.parent))}
    else:
        from research_experiments import GROUPS

        code = pd.read_csv(INPUT, dtype={"repo_id": str})
        required = {"repo_id", "year", *CODE, "clone_projects", "clone_corpus_size"}
        if not required <= set(code) or code.duplicated(["repo_id", "year"]).any():
            raise ValueError("Invalid code metrics schema or duplicate repository years")
        temporal = pd.read_csv(stage_data("07_prediction") / "temporal_dataset.csv", dtype={"repo_id": str})
        outcomes = code[["repo_id", "year", "clone_projects", "clone_corpus_size"]].copy()
        outcomes["year"] -= 1
        features = code[["repo_id", "year", *CODE]]
        frame = temporal.merge(features, on=["repo_id", "year"], validate="one_to_one")
        frame = frame.merge(outcomes, on=["repo_id", "year"], how="left", validate="one_to_one")
        frame["target_high_clone_reuse"] = (frame.clone_projects >= 21).astype(float).where(
            frame.clone_projects.notna() & frame.clone_corpus_size.eq(5000))
        GROUPS["CODE"] = CODE
        try:
            # Compare every configuration on the same code-covered rows.
            frame = frame.dropna(subset=CODE)
            targets = [c for c in frame if c.startswith("target_") and c != "target_high_clone_reuse"]
            frame = frame.drop(columns=targets)
            clone, _, _ = evaluate_experiments(frame, sets=("CODE", "GH", "G", "CODE+GH", "CODE+GH+G"))
            fork = temporal.merge(code, on=["repo_id", "year"], validate="one_to_one").dropna(subset=CODE)
            fork = fork.drop(columns=[c for c in fork if c.startswith("target_") and c != "target_fork"])
            fork_scores, _, _ = evaluate_experiments(fork, sets=("CODE", "GH", "G", "CODE+GH", "CODE+GH+G"))
            pd.concat([clone, fork_scores], ignore_index=True).to_csv(result, index=False)
        finally:
            del GROUPS["CODE"]
        status = {"status": "complete", "matched_rows": len(frame),
                  "note": "Clone threshold follows Yeow 2025; code measurements must use the same corpus."}
    (OUT / "software_metrics_status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
