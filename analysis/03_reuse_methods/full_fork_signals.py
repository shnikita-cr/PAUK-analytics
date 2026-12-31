"""Compare forks across the full graph using the dated fork capture."""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "common"))
from classify import is_functional_file  # noqa: E402

import gh  # noqa: E402
from cache import digest, write_json  # noqa: E402
from config import stage_data  # noqa: E402

ROOT = stage_data("03_reuse_methods") / "repository_events"
CHECKPOINT_VERSION = 2


def classify_comparison(fork, pages):
    if not pages or pages[-1][0] != 200:
        return {"complete": False}
    first = pages[0][1]
    commits = [c for _, page in pages for c in page.get("commits", [])]
    files = first.get("files") or []
    owner = (fork.get("owner") or "").casefold()
    dates = [((c.get("commit") or {}).get("author") or {}).get("date") for c in commits
             if owner and ((c.get("author") or {}).get("login") or "").casefold() == owner]
    own = sorted(d for d in dates if d and (d[:10] >= (fork.get("created_at") or "")[:10]))
    additions = sum(int(f.get("additions") or 0) for f in files
                    if f.get("status") in {"added", "modified"} and is_functional_file(f.get("filename") or ""))
    complete = len(commits) == first.get("total_commits") and len(files) < 300 and all(dates)
    modified = bool(first.get("ahead_by") and own)
    return {"complete": complete, "modified": modified, "derivative": modified and additions >= 20,
            "first_own_commit": own[0] if own else None, "functional_additions": additions}


def fetch_comparison(repo, fork, branch):
    owner = fork.get("owner")
    head = fork.get("default_branch")
    if not owner or not head:
        return {"complete": False}
    ref = quote(f"{branch}...{owner}:{head}", safe=".:")
    pages = []
    page = 1
    while True:
        status, payload = gh.get(f"{gh.API}/repos/{repo}/compare/{ref}", params={"per_page": 100, "page": page})
        if status != 200 or not isinstance(payload, dict):
            return {"complete": False, "status": status}
        pages.append((status, payload))
        if len(payload.get("commits") or []) < 100:
            break
        page += 1
    return classify_comparison(fork, pages) | {"status": 200}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    (ROOT / "fork_signals_manifest.json").unlink(missing_ok=True)
    manifest = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))
    entries = [r for r in manifest if r.get("kind") == "fork" and r.get("complete")]
    output = []
    for entry in entries:
        rid, repo = entry["repo_id"], entry["repository"]
        directory = ROOT / digest(rid)
        metadata = json.loads((directory / "repository.json").read_text(encoding="utf-8"))
        branch = metadata["fields"].get("default_branch")
        path = directory / "fork_signals.json"
        previous = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        if not args.refresh and previous.get("complete") and previous.get("capture") == entry["captured_at"]:
            result = previous
        else:
            with (directory / "fork.jsonl").open(encoding="utf-8") as stream:
                forks = [json.loads(line) for line in stream if line.strip()]
            rows = []
            for fork in forks:
                checkpoint = directory / "fork_comparisons" / f"{digest(str(fork['id']))}.json"
                saved = json.loads(checkpoint.read_text(encoding="utf-8")) if checkpoint.exists() else {}
                result = saved.get("result", {})
                reusable = (saved.get("capture") == entry["captured_at"] and
                            (saved.get("version") == CHECKPOINT_VERSION
                             or result.get("complete") or result.get("status") in (404, 422)))
                if not args.refresh and reusable:
                    comparison = result
                else:
                    comparison = fetch_comparison(repo, fork, branch) if branch else {"complete": False}
                    checkpoint.parent.mkdir(parents=True, exist_ok=True)
                    write_json(checkpoint, {"capture": entry["captured_at"],
                                            "version": CHECKPOINT_VERSION, "result": comparison})
                rows.append({"fork_id": fork["id"], **comparison})
            result = {"repo_id": rid, "capture": entry["captured_at"], "forks": rows,
                      "complete": all(r["complete"] for r in rows)}
            write_json(path, result)
        output.append({k: result[k] for k in ("repo_id", "capture", "complete")})
        print(repo, len(result["forks"]), result["complete"], flush=True)
    write_json(ROOT / "fork_signals_manifest.json", output)


if __name__ == "__main__":
    main()
