"""Collect dated GitHub records for every repository in the graph capture."""
import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
import gh  # noqa: E402
from config import TABLES, stage_data  # noqa: E402

ENDPOINTS = {
    "fork": ("forks", "application/vnd.github+json"),
    "star": ("stargazers", "application/vnd.github.star+json"),
    "commit": ("commits", "application/vnd.github+json"),
    "pull_request": ("pulls", "application/vnd.github+json"),
    "issue": ("issues", "application/vnd.github+json"),
    "release": ("releases", "application/vnd.github+json"),
}
OUT = stage_data("03_reuse_methods") / "repository_events"


def event_record(kind, item):
    """Keep only fields needed for dated analysis."""
    if kind == "star":
        return {"id": (item.get("user") or {}).get("id"), "created_at": item.get("starred_at")}
    if kind == "commit":
        commit = item.get("commit") or {}
        return {"id": item.get("sha"), "created_at": (commit.get("committer") or {}).get("date"),
                "author_at": (commit.get("author") or {}).get("date")}
    if kind == "issue" and "pull_request" in item:
        return None
    return {key: item.get(key) for key in ("id", "created_at", "updated_at", "closed_at", "merged_at", "published_at")
            if key in item}


def collect_endpoint(repo, kind, endpoint, accept, path):
    """Write pages incrementally and record whether pagination reached the end."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    meta_path = path.with_suffix(".json")
    meta_path.unlink(missing_ok=True)
    count, page, status = 0, 1, None
    previous = gh.session.headers["Accept"]
    gh.session.headers["Accept"] = accept
    try:
        with temp.open("w", encoding="utf-8") as stream:
            while True:
                params = {"per_page": 100, "page": page}
                if kind in {"pull_request", "issue"}:
                    params["state"] = "all"
                status, payload = gh.get(f"{gh.API}/repos/{repo}/{endpoint}", params=params)
                if status != 200 or not isinstance(payload, list):
                    break
                for item in payload:
                    record = event_record(kind, item)
                    if record is not None:
                        stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                        count += 1
                if len(payload) < 100:
                    break
                page += 1
    finally:
        gh.session.headers["Accept"] = previous
    temp.replace(path)
    meta = {"repository": repo, "kind": kind, "status": status, "complete": status == 200,
            "pages": page, "records": count, "captured_at": datetime.now(UTC).isoformat()}
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Collect a new capture for completed endpoints")
    args = parser.parse_args()
    with (TABLES / "graph_repositories.jsonl").open(encoding="utf-8") as stream:
        repos = [json.loads(line) for line in stream if line.strip()]
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = []
    for row in repos:
        url = urlparse(row.get("url") or "")
        parts = url.path.strip("/").split("/")
        if url.hostname != "github.com" or len(parts) != 2:
            manifest.append({"repo_id": row["id"], "status": "unsupported_url"})
            continue
        repo = "/".join(parts).removesuffix(".git")
        for kind, (endpoint, accept) in ENDPOINTS.items():
            # Hash IDs to avoid path traversal and Windows filename restrictions.
            from cache import digest
            path = OUT / digest(row["id"]) / f"{kind}.jsonl"
            meta_path = path.with_suffix(".json")
            meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
            if args.refresh or not path.exists() or not meta.get("complete") or meta.get("repository") != repo:
                meta = collect_endpoint(repo, kind, endpoint, accept, path)
            manifest.append({"repo_id": row["id"], **meta})
        print(repo, flush=True)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
