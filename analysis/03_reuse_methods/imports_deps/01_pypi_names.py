"""PyPI package names for the selection, the shared input of stages 3.2 and 3.3.

pypi.org resets TLS handshakes from this network, so the script reads the same
JSON through a working mirror and falls back to the origin. Candidate spellings
come from the repository name; the project URLs of a hit are checked to point
back at the same repository.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import json
import re

import requests

from config import TABLES, stage_data  # noqa: E402

OUT = stage_data("03_reuse_methods")
HEADERS = {"User-Agent": "pauk-analytics"}
HOSTS = ("https://pypi.tuna.tsinghua.edu.cn/pypi", "https://pypi.org/pypi")


def candidates(name: str) -> list[str]:
    base = name.lower()
    seen = []
    for v in (base, base.replace(".", "-"), base.replace("-", "."), re.sub(r"[.\-_]", "", base)):
        if v and v not in seen:
            seen.append(v)
    return seen


def repo_name(url: str) -> str | None:
    m = re.match(r"https://github\.com/([^/]+)/([^/#?]+)", url or "")
    return f"{m.group(1)}/{m.group(2).removesuffix('.git')}" if m else None


def pypi_json(pkg: str) -> dict | None:
    for host in HOSTS:
        try:
            r = requests.get(f"{host}/{pkg}/json", headers=HEADERS, timeout=30)
        except requests.ConnectionError:
            continue
        if r.status_code == 200:
            return r.json()
    return None


def main() -> None:
    sel = json.loads(((stage_data("01_descriptive_analytics") / "selection.json")).read_text(encoding="utf-8"))
    urls = {}
    for line in (TABLES / "graph_repositories.jsonl").open(encoding="utf-8"):
        row = json.loads(line)
        urls[row["id"]] = row.get("url")
    rows = []
    for i, repo_id in enumerate(sel["repo_ids"], 1):
        full = repo_name(urls.get(repo_id) or "")
        row = {"repo_id": repo_id, "full_name": full, "package": None, "linked": False,
               "releases": 0, "status": "not searched"}
        if full:
            for cand in candidates(full.split("/")[1]):
                data = pypi_json(cand)
                if not data:
                    continue
                info = data["info"]
                blobs = [info.get("home_page") or ""] + list((info.get("project_urls") or {}).values())
                owner_lc, name_lc = full.lower().split("/", 1)
                row["linked"] = any(
                    f"github.com/{owner_lc}/{name_lc}" in b.lower().removesuffix(".git")
                    for b in blobs
                )
                row.update({"package": cand, "status": 200,
                            "releases": len(data.get("releases") or {})})
                break
            else:
                row["status"] = "no package"
        rows.append(row)
        print(f"[{i}/{len(sel['repo_ids'])}] {full}: {row['package']} linked={row['linked']}", flush=True)

    found = [r for r in rows if r["package"]]
    (stage_data("03_reuse_methods") / "pypi_names.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\npypi пакетов найдено: {len(found)} из {len(rows)} | ссылка ведёт на тот же репозиторий: "
          f"{sum(1 for r in found if r['linked'])}")
    print(f"записано: {OUT / 'pypi_names.json'}")


if __name__ == "__main__":
    main()
