"""Report missing values and target coverage for the full matrix and the selected subset."""
import pandas as pd
from feature_matrix import GROUPS, OUT


def quality(frame):
    rows = []
    for group, fields in GROUPS.items():
        for field in fields:
            for subset, part in (("all", frame), ("selected", frame[frame.selected.eq(1)])):
                rows.append({"group": group, "feature": field, "subset": subset, "rows": len(part),
                             "known": int(part[field].notna().sum()), "distinct": int(part[field].nunique())})
    return pd.DataFrame(rows)


def main():
    frame = pd.read_csv(OUT / "feature_matrix.csv", dtype={"repo_id": str})
    if frame.repo_id.isna().any() or not frame.repo_id.is_unique:
        raise ValueError("Repository IDs must be present and unique")
    quality(frame).to_csv(OUT / "feature_coverage.csv", index=False)
    print(f"Repository IDs: {len(frame)} unique")


if __name__ == "__main__":
    main()
