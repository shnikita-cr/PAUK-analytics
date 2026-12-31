"""Measure how vocabulary size and regularization affect the text contribution."""
import pandas as pd
from feature_matrix import OUT
from research_experiments import evaluate_experiments


def main():
    frame = pd.read_csv(OUT / "temporal_dataset.csv", dtype={"repo_id": str})
    results = []
    configs = [(size, c, 1) for size in (50, 200, 500) for c in (.1, 1, 10)]
    configs += [(200, 1, weight) for weight in (.5, 2)]
    for size, c, weight in configs:
        metrics, _, _ = evaluate_experiments(
            frame, models=("logistic",),
            sets=("GH+S+TOPIC", "GH+S+TOPIC+TNUM", "GH+S+TOPIC+TFIDF", "GH+S+TOPIC+T"),
            text_size=size, logistic_c=c, text_weight=weight)
        metrics["max_features"] = size
        metrics["C"] = c
        metrics["text_weight"] = weight
        results.append(metrics)
    pd.concat(results, ignore_index=True).to_csv(OUT / "text_sensitivity.csv", index=False)


if __name__ == "__main__":
    main()
