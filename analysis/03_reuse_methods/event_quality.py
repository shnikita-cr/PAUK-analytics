"""Audit dated GitHub captures without replacing missing values with zeros."""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from cache import digest  # noqa: E402
from config import stage_data  # noqa: E402

ROOT = stage_data("03_reuse_methods")
CAPTURES = ROOT / "repository_events"


def audit(manifest, directory):
    rows = []
    for entry in manifest:
        kind = entry.get("kind")
        rid = entry["repo_id"]
        path = directory / digest(rid) / f"{kind}.jsonl"
        ids, total, missing_dates, duplicate_ids = set(), 0, 0, 0
        if kind and path.exists():
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    if not line.strip():
                        continue
                    record = json.loads(line)
                    total += 1
                    key = record.get("id")
                    missing_dates += int(not record.get("created_at"))
                    if key is not None:
                        duplicate_ids += int(key in ids)
                        ids.add(key)
        rows.append({"repo_id": rid, "kind": kind, "status": entry.get("status"),
                     "complete": entry.get("complete", False), "records": total,
                     "missing_dates": missing_dates, "duplicate_ids": duplicate_ids,
                     "captured_at": entry.get("captured_at"), "scope": entry.get("scope")})
    return rows


def main():
    manifest = CAPTURES / "manifest.json"
    if not manifest.exists():
        raise FileNotFoundError(manifest)
    rows = audit(json.loads(manifest.read_text(encoding="utf-8")), CAPTURES)
    fields = ["repo_id", "kind", "status", "complete", "records", "missing_dates", "duplicate_ids",
              "captured_at", "scope"]
    with (ROOT / "github_event_quality.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print(f"GitHub capture audits: {len(rows)}")


if __name__ == "__main__":
    main()
