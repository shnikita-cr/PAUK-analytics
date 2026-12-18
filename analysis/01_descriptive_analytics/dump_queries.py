"""Capture the configured local graph; the snapshot ID must identify the restored dump."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from config import CONFIG, NEO4J  # noqa: E402
from neo4j_client import query  # noqa: E402

from graph_queries import QUERIES


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--profile", default="pauk")
    parser.add_argument("--database")
    args = parser.parse_args()
    target = NEO4J / args.profile
    if (target / "manifest.json").exists():
        existing = json.loads((target / "manifest.json").read_text(encoding="utf-8"))
        if existing["captured_at"] != args.snapshot:
            raise FileExistsError(f"Move the existing snapshot before exporting a different one: {target}")
    settings = CONFIG["neo4j"][args.profile]
    manifest = {"profile": args.profile, "uri": settings["uri"],
                "database": args.database or settings["database"],
                "captured_at": args.snapshot, "queries": {}}
    for name, statements in QUERIES.items():
        entries = []
        for index, statement in enumerate(statements):
            result = query(statement, snapshot=args.snapshot, profile=args.profile, database=args.database)
            relative = Path(name).with_suffix("")
            filename = relative.parent / f"{relative.name}__{index}.jsonl"
            output = target / filename
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("w", encoding="utf-8") as stream:
                for row in result["rows"]:
                    stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            missing = sorted({match for notice in result["notices"] if notice
                              for match in re.findall(r"property `([^`]+)` does not exist", notice)})
            entries.append({"index": index, "file": filename.as_posix(), "rows": len(result["rows"]),
                            "missing": missing, "query": statement})
        manifest["queries"][name] = entries
    (target / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
