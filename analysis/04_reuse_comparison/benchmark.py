"""Sample candidate pairs and evaluate search rules against independent labels."""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from reuse_matrix import compute  # noqa: E402

from config import TABLES, stage_data  # noqa: E402

OUT = stage_data("04_reuse_comparison")
STAGE03 = stage_data("03_reuse_methods")
RULES = {
    "repository": ("fork", "modified_fork", "derivative", "import_hit", "dependency_hit",
                   "active_or_code", "any_repository_signal"),
    "publication": ("mention", "citation", "mention_and_citation", "any_publication_signal"),
}


def candidates(result, downstream, ownership, upstreams):
    signals = defaultdict(set)
    names = {r["id"]: f"{r['owner']}/{r['name']}" for r in ownership}
    origins = {(rid, pub) for (rid, pub), flags in result["reuse_pairs"].items() if flags["implements"]}
    for (rid, pub), flags in result["reuse_pairs"].items():
        if (rid, pub) in origins:
            continue
        key = (rid, "publication", pub)
        if flags["mentions"]:
            signals[key].add("mention")
        if flags["cites"]:
            signals[key].add("citation")
    for row in upstreams:
        if row["repo_id"] in result["selection"]:
            for fork in row["forks"]:
                target = (fork.get("full_name") or "").casefold()
                if target:
                    signals[(row["repo_id"], "repository", target)].add("fork")
    for row in result["forks"]:
        if row["repo_id"] not in result["selection"]:
            continue
        target = row.get("fork_url", "").removeprefix("https://github.com/").lower()
        if not target or "/" not in target:
            continue
        key = (row["repo_id"], "repository", target)
        signals[key].add("fork")
        if row.get("is_modified"):
            signals[key].add("modified_fork")
        if row.get("is_derivative"):
            signals[key].add("derivative")
    for row in downstream:
        rid = row["repo_id"]
        if rid not in result["selection"]:
            continue
        for kind, group in row["queries"].items():
            signal = "import_hit" if kind in {"import", "from"} else "dependency_hit"
            for item in group["downstream"]:
                target = item["repo"].lower()
                if target != names[rid].lower():
                    signals[(rid, "repository", target)].add(signal)
    rows = []
    for (rid, kind, target), found in sorted(signals.items()):
        if kind == "repository" and found & {"modified_fork", "import_hit", "dependency_hit"}:
            found.add("active_or_code")
        if kind == "publication" and {"mention", "citation"} <= found:
            found.add("mention_and_citation")
        found.add(f"any_{kind}_signal")
        key = json.dumps([rid, kind, target], ensure_ascii=False)
        rows.append({
            "candidate_id": hashlib.sha256(key.encode()).hexdigest(),
            "repo_id": rid, "source_repo": names[rid], "target_type": kind,
            "target": target, "stratum": "|".join(sorted(found)),
            **{rule: int(rule in found) for rules in RULES.values() for rule in rules},
        })
    return pd.DataFrame(rows)


def sample(frame, size, seed):
    rng = random.Random(seed)
    parts = []
    for _, group in frame.groupby(["target_type", "stratum"], sort=True):
        n = min(size, len(group))
        rows = group.loc[rng.sample(sorted(group.index), n)].copy()
        rows["sample_weight"] = len(group) / n
        parts.append(rows)
    return pd.concat(parts, ignore_index=True) if parts else frame.assign(sample_weight=1.0)


def refresh_labels(selected, path):
    """Keep annotations for matching IDs and rebuild the template for the current sample."""
    columns = ["candidate_id", "source_repo", "source_url", "target_type", "target",
               "target_url", "label", "reference", "note"]
    labels = selected[["candidate_id", "source_repo", "target_type", "target"]].copy()
    labels["source_url"] = "https://github.com/" + labels["source_repo"]
    labels["target_url"] = [
        f"https://github.com/{target}" if kind == "repository" else f"https://openalex.org/{target}"
        for kind, target in zip(labels["target_type"], labels["target"], strict=True)
    ]
    if path.exists():
        old = pd.read_csv(path, dtype=str, keep_default_na=False)
        old = old.loc[old["candidate_id"].isin(set(labels["candidate_id"])),
                      ["candidate_id", "label", "reference", "note"]]
        old = old.drop_duplicates("candidate_id", keep="last")
        labels = labels.merge(old, on="candidate_id", how="left")
    for column in ("label", "reference", "note"):
        if column not in labels:
            labels[column] = ""
        labels[column] = labels[column].fillna("")
    labels = labels[columns]
    labels.to_csv(path, index=False)
    return labels


def evaluate(selected, labels):
    joined = selected.merge(labels, on="candidate_id", validate="one_to_one")
    if len(joined) != len(selected) or set(labels["candidate_id"]) != set(selected["candidate_id"]):
        raise ValueError("Annotation IDs must match the current sample")
    if not joined["label"].isin(["yes", "no", "uncertain"]).all():
        raise ValueError("Every candidate requires yes, no or uncertain")
    rows = []
    for kind, rules in RULES.items():
        group = joined[joined.target_type == kind]
        if group.empty:
            continue
        definite = group[group.label != "uncertain"]
        for rule in rules:
            pred = definite[rule].eq(1)
            actual = definite.label.eq("yes")
            weights = definite.sample_weight
            tp = weights[pred & actual].sum()
            fp = weights[pred & ~actual].sum()
            fn = weights[~pred & actual].sum()
            rows.append({
                "target_type": kind, "rule": rule, "sample_size": len(group),
                "definite": len(definite), "uncertain": len(group) - len(definite),
                "estimated_tp": tp, "estimated_fp": fp, "estimated_fn": fn,
                "precision": tp / (tp + fp) if tp + fp else None,
                "conditional_recall": tp / (tp + fn) if tp + fn else None,
                "conditional_f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
            })
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--per-stratum", type=int, default=30)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--evaluate", action="store_true")
    args = parser.parse_args()
    if args.per_stratum < 1:
        parser.error("--per-stratum must be positive")
    with (STAGE03 / "code_downstream.jsonl").open(encoding="utf-8") as f:
        downstream = [json.loads(line) for line in f if line.strip()]
    ownership = json.loads((TABLES / "repo_ownership.json").read_text(encoding="utf-8"))
    if not (TABLES / "openalex_cited_by.jsonl").is_file():
        raise FileNotFoundError(TABLES / "openalex_cited_by.jsonl")
    upstreams = json.loads((TABLES / "forks_by_repo.json").read_text(encoding="utf-8"))
    frame = candidates(compute(), downstream, ownership, upstreams)
    if frame.empty:
        raise ValueError("No reuse candidates")
    selected = sample(frame, args.per_stratum, args.seed)
    labels_path = OUT / "benchmark_labels.csv"
    frame.to_csv(OUT / "benchmark_candidates.csv", index=False)
    selected.to_csv(OUT / "benchmark_sample.csv", index=False)
    labels = refresh_labels(selected, labels_path)
    metrics_path = OUT / "benchmark_metrics.csv"
    manifest_path = OUT / "benchmark_manifest.json"
    digest = hashlib.sha256(selected.to_csv(index=False).encode() + labels_path.read_bytes()).hexdigest()
    previous = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.exists() else {}
    if previous.get("input_hash") != digest:
        metrics_path.unlink(missing_ok=True)
        manifest_path.unlink(missing_ok=True)
    valid = labels.label.isin(["yes", "no", "uncertain"])
    ids_match = labels.candidate_id.is_unique and set(labels.candidate_id) == set(selected.candidate_id)
    references = labels.loc[labels.label.isin(["yes", "no"]), "reference"].str.strip().ne("").all()
    complete = bool(valid.all() and ids_match and references and len(labels))
    (OUT / "benchmark_status.json").write_text(json.dumps({
        "status": "complete" if complete else "incomplete_or_stale",
        "annotated": int(valid.sum()), "sample_size": len(selected), "ids_match": bool(ids_match),
        "references_present": bool(references),
    }, indent=2), encoding="utf-8")
    if args.evaluate and complete:
        evaluate(selected, labels[["candidate_id", "label"]]).to_csv(
            metrics_path, index=False)
        manifest_path.write_text(json.dumps({"input_hash": digest, "seed": args.seed,
                                             "per_stratum": args.per_stratum}, indent=2), encoding="utf-8")
    print(f"Candidates: {len(frame)}; annotation sample: {len(selected)}")


if __name__ == "__main__":
    main()
