"""Measure sensitivity to the functional-change threshold and unknown affiliation."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
from scipy.stats import binomtest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import stage_data  # noqa: E402

STAGE03 = stage_data("03_reuse_methods")
OUT = stage_data("06_statistical_validation")


def calculate(selection, forks):
    rows = []
    strict = {rid for rid in selection["repo_ids"]
              if selection["owner_basis"].get(rid) in {"org_catalog", "paper_author"}}
    for sample, ids in (("broad", set(selection["repo_ids"])), ("strict", strict)):
        scoped = [row for row in forks if row["repo_id"] in ids and row["status"] == 200
                  and row["has_own_commits"] and row["ahead_by"] > 0]
        for threshold in (1, 10, 20, 50, 100):
            for policy, groups in (
                ("known_independent", {"external", "itmo_other_team"}),
                ("including_unknown", {"external", "itmo_other_team", "unknown"}),
            ):
                matches = [r for r in scoped if r["functional_files"]
                           and r["functional_additions"] >= threshold and r["independence"] in groups]
                n = len({r["repo_id"] for r in matches})
                interval = binomtest(n, len(ids)).proportion_ci(method="wilson") if ids else None
                rows.append({"selection": sample, "threshold": threshold, "independence_policy": policy,
                             "repositories": len(ids), "repositories_with_candidate": n,
                             "forks": len(matches), "share_pct": 100 * n / len(ids) if ids else None,
                             "wilson_low_pct": 100 * interval.low if interval else None,
                             "wilson_high_pct": 100 * interval.high if interval else None})
    return pd.DataFrame(rows)


def main():
    selection = json.loads((STAGE03 / "selection.json").read_text(encoding="utf-8"))
    forks = json.loads((STAGE03 / "forks_classified.json").read_text(encoding="utf-8"))
    OUT.mkdir(parents=True, exist_ok=True)
    calculate(selection, forks).to_csv(OUT / "reuse_threshold_sensitivity.csv", index=False)


if __name__ == "__main__":
    main()
