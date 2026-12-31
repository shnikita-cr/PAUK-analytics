"""Validate the stage 07.5 inputs and write a small manifest.

Run:
  uv run python analysis/07_5_graph_visualization/run.py
"""
from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE))
from graph_service import Graph  # noqa: E402

from config import stage_data  # noqa: E402


def main() -> None:
    graph = Graph()
    manifest = {**graph.meta(), "generated_at": datetime.now(UTC).isoformat(timespec="seconds")}
    out = stage_data("07_5_graph_visualization")
    out.mkdir(parents=True, exist_ok=True)
    target = out / "manifest.json"
    target.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"written: {target}")
    print("start the sandbox: uv run python analysis/07_5_graph_visualization/server.py")


if __name__ == "__main__":
    main()
