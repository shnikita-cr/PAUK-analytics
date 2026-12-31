"""Collect dated GitHub records for every repository in the graph capture."""
import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from repository_rows import unique_repositories  # noqa: E402

import gh  # noqa: E402
from config import TABLES, stage_data  # noqa: E402

# GitHub restricts the stargazers listing to repository admins and
# collaborators since July 2026; dated star counts come from history.py instead.
ENDPOINTS = {
    "fork": ("forks", "application/vnd.github+json"),
    "commit": ("commits", "application/vnd.github+json"),
    "pull_request": ("pulls", "application/vnd.github+json"),
    "issue": ("issues", "application/vnd.github+json"),
    "release": ("releases", "application/vnd.github+json"),
    "activity": ("events", "application/vnd.github+json"),
}
OUT = stage_data("03_reuse_methods") / "repository_events"


def event_record(kind, item):
    """Keep only fields needed for dated analysis."""
    if kind == "fork":
        return {"id": item.get("id"), "created_at": item.get("created_at"), "full_name": item.get("full_name"),
                "default_branch": item.get("default_branch"), "owner": (item.get("owner") or {}).get("login")}
    if kind == "activity":
        return {"id": item.get("id"), "type": item.get("type"), "created_at": item.get("created_at")}
    if kind == "commit":
        commit = item.get("commit") or {}
        return {"id": item.get("sha"), "created_at": (commit.get("committer") or {}).get("date"),
                "author_at": (commit.get("author") or {}).get("date")}
    if kind == "issue" and "pull_request" in item:
        return None
    return {key: item.get(key) for key in ("id", "created_at", "updated_at", "closed_at", "merged_at", "published_at")
            if key in item}


def next_link(header):
    """Return the cursor URL of the next page from a GitHub Link header."""
    for part in (header or "").split(","):
        if 'rel="next"' in part:
            return part.split(">", 1)[0].strip().lstrip("<")
    return None


def collect_endpoint(repo, kind, endpoint, accept, path):
    """Write pages incrementally and record whether pagination reached the end."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    meta_path = path.with_suffix(".json")
    meta_path.unlink(missing_ok=True)
    count, page, status = 0, 0, None
    previous = gh.session.headers["Accept"]
    gh.session.headers["Accept"] = accept
    url = f"{gh.API}/repos/{repo}/{endpoint}"
    params = {"per_page": 100, "page": 1}
    if kind in {"pull_request", "issue"}:
        params["state"] = "all"
    try:
        with temp.open("w", encoding="utf-8") as stream:
            while True:
                page += 1
                if kind == "issue":
                    response = gh.request(url, params=params)
                    status = response.status_code
                    payload = response.json() if status == 200 else None
                    follow = next_link(response.headers.get("Link"))
                else:
                    status, payload = gh.get(url, params=params)
                    follow = None
                if status != 200 or not isinstance(payload, list):
                    break
                for item in payload:
                    record = event_record(kind, item)
                    if record is not None:
                        stream.write(json.dumps(record, ensure_ascii=False) + "\n")
                        count += 1
                if kind == "issue":
                    if not follow:
                        break
                    url, params = follow, None
                else:
                    if len(payload) < 100:
                        break
                    params["page"] += 1
    finally:
        gh.session.headers["Accept"] = previous
    temp.replace(path)
    meta = {"repository": repo, "kind": kind, "status": status, "complete": status == 200,
            "pages": page, "records": count, "captured_at": datetime.now(UTC).isoformat(),
            "scope": {"commit": "default_branch", "activity": "recent_feed"}.get(kind, "current_visible_records")}
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true", help="Collect a new capture for completed endpoints")
    args = parser.parse_args()
    with (TABLES / "graph_repositories.jsonl").open(encoding="utf-8") as stream:
        repos = unique_repositories(json.loads(line) for line in stream if line.strip())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "manifest.json").unlink(missing_ok=True)
    manifest = []
    for row in repos:
        url = urlparse(row.get("url") or "")
        parts = url.path.strip("/").split("/")
        if url.hostname != "github.com" or len(parts) != 2:
            manifest.append({"repo_id": row["id"], "status": "unsupported_url"})
            continue
        repo = "/".join(parts).removesuffix(".git")
        from cache import digest
        directory = OUT / digest(row["id"])
        directory.mkdir(parents=True, exist_ok=True)
        metadata_path = directory / "repository.json"
        metadata = json.loads(metadata_path.read_text(encoding="utf-8")) if metadata_path.exists() else {}
        if args.refresh or metadata.get("status") != 200 or metadata.get("repository") != repo:
            status, payload = gh.get(f"{gh.API}/repos/{repo}")
            fields = ("description", "language", "created_at", "pushed_at", "archived", "stargazers_count",
                      "forks_count", "default_branch", "topics", "full_name", "id")
            metadata = {"repository": repo, "status": status, "captured_at": datetime.now(UTC).isoformat(),
                        "fields": {k: payload.get(k) for k in fields} if isinstance(payload, dict) else {}}
            metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
        for kind, (endpoint, accept) in ENDPOINTS.items():
            # Hash IDs to avoid path traversal and Windows filename restrictions.
            path = directory / f"{kind}.jsonl"
            meta_path = path.with_suffix(".json")
            meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
            if args.refresh or not path.exists() or not meta.get("complete") or meta.get("repository") != repo:
                meta = collect_endpoint(repo, kind, endpoint, accept, path)
            manifest.append({"repo_id": row["id"], **meta})
        print(repo, flush=True)
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
