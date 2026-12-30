"""Write presentation tables in percent and percentage points alongside raw metrics."""
import re
from pathlib import Path

import pandas as pd

RATES = {"average_precision", "roc_auc", "f1", "prevalence", "precision", "recall",
         "mean_ap_delta", "ap_delta", "ci_low", "ci_high"}


def percentage_table(frame):
    result = frame.copy()
    for column in frame:
        if column not in RATES and not re.fullmatch(r"(precision|recall)_at_\d+", column):
            continue
        delta = column in {"mean_ap_delta", "ap_delta", "ci_low", "ci_high"}
        result[column + ("_pp" if delta else "_pct")] = result.pop(column) * 100
    return result


def write_percentages(directory, names):
    directory = Path(directory)
    for name in names:
        source = directory / f"{name}.csv"
        if source.exists():
            frame = pd.read_csv(source, dtype={"repo_id": str})
            percentage_table(frame).to_csv(directory / f"{name}_percent.csv", index=False)
