"""Pairwise association of the target labels on the rows where both are known."""
from itertools import combinations

import pandas as pd
from feature_matrix import OUT


def correlate(frame, basis):
    """Co-occurrence, Jaccard and phi for every target pair on their shared known rows."""
    rows = []
    for first, second in combinations([c for c in frame if c.startswith("target_")], 2):
        pair = frame[[first, second]].dropna()
        if pair.empty:
            continue
        a, b = pair[first].astype(int), pair[second].astype(int)
        both = int((a.eq(1) & b.eq(1)).sum())
        union = int((a.eq(1) | b.eq(1)).sum())
        # Pearson on two binary columns is the phi coefficient.
        rows.append({"basis": basis, "first": first, "second": second, "known": len(pair),
                     "both_positive": both, "jaccard": both / union if union else None,
                     "phi": float(a.corr(b)) if a.nunique() > 1 and b.nunique() > 1 else None})
    return pd.DataFrame(rows)


def main():
    frame = pd.concat([correlate(pd.read_csv(OUT / name, dtype={"repo_id": str}), basis)
                       for name, basis in (("feature_matrix.csv", "snapshot"),
                                           ("temporal_dataset.csv", "temporal"))], ignore_index=True)
    frame.to_csv(OUT / "target_correlation.csv", index=False)
    print(f"Target pairs: {len(frame)}")


if __name__ == "__main__":
    main()
