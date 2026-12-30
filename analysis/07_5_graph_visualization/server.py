"""Local read-only HTTP service for the stage 07.5 graph sandbox.

It answers JSON queries from the local dump and serves the Sigma.js page. It binds
to the loopback address only, reads nothing outside the repository and writes
nothing.

Run:
  uv run python analysis/07_5_graph_visualization/server.py [--port 8765]
"""
from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "common"))
sys.path.insert(0, str(HERE))
from graph_service import Graph  # noqa: E402

WEB = HERE / "web"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
}


def _int(query: dict, key: str, default: int) -> int:
    try:
        return int(query.get(key, [str(default)])[0])
    except ValueError:
        return default


class Handler(BaseHTTPRequestHandler):
    graph: Graph

    def do_GET(self) -> None:
        url = urlparse(self.path)
        query = parse_qs(url.query)
        try:
            if url.path.startswith("/api/"):
                self._json(self._api(url.path, query))
            else:
                self._static(url.path)
        except KeyError as exc:
            self._json({"error": f"unknown object: {exc}"}, status=404)
        except Exception as exc:  # noqa: BLE001 - report any failure to the page
            self._json({"error": str(exc)}, status=500)

    def _api(self, path: str, query: dict) -> dict:
        graph = self.graph
        if path == "/api/meta":
            return graph.meta()
        if path == "/api/search":
            return graph.search(query.get("q", [""])[0], _int(query, "limit", 30))
        if path == "/api/node":
            return graph.node_card(query["id"][0])
        if path == "/api/neighbors":
            return graph.neighbors(
                query["id"][0],
                direction=query.get("direction", ["both"])[0],
                rel_type=query.get("type", [""])[0],
                include_candidates=query.get("candidates", ["0"])[0] == "1",
                offset=_int(query, "offset", 0),
                limit=_int(query, "limit", 50),
            )
        if path == "/api/edges":
            return graph.edges_between([item for item in query.get("ids", [""])[0].split(",") if item])
        if path == "/api/paths":
            return graph.paths(
                query["from"][0],
                query["to"][0],
                max_len=_int(query, "max_len", 3),
                limit=_int(query, "limit", 10),
            )
        raise KeyError(path)

    def _static(self, path: str) -> None:
        relative = "index.html" if path in ("", "/") else path.lstrip("/")
        target = (WEB / relative).resolve()
        if not target.is_relative_to(WEB) or not target.is_file():
            self.send_error(404)
            return
        body = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", CONTENT_TYPES.get(target.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    Handler.graph = Graph()
    meta = Handler.graph.meta()
    print(f"Graph: {meta['nodes']} nodes, {meta['relationships']} relationships")
    print(f"Open http://{args.host}:{args.port}/ (Ctrl+C to stop)")
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
