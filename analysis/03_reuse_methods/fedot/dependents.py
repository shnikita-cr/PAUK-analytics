"""Where the named FEDOT-derived repositories sit on GitHub, and who depends on FEDOT.

The REST endpoint `/dependency-graph/dependents` answers 404, for `requests/requests`
as well, so GitHub serves the list of dependents only as the HTML page
`https://github.com/<owner>/<repo>/network/dependents`. This script reads that page,
follows its Next link to the end and writes the repositories it names into
`fedot_dependents.json`. Imports of FEDOT across the whole selection stay covered by
`analysis/03_reuse_methods/imports_deps/downstream.py`.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "common"))
import base64
import json
import time

import requests
from bs4 import BeautifulSoup

import gh  # noqa: E402
from config import stage_data  # noqa: E402

OUT = stage_data("03_reuse_methods")

TARGETS = [
    "aimclub/FEDOT",
    "aimclub/FEDOT.LLM",
    "aimclub/Fedot.Industrial",
    "ITMO-NSS-team/FEDOT.MAS-Demo",
    "ITMO-NSS-team/FEDOT.Alts",
    "ITMO-NSS-team/FEDOT.Algs",
    "ITMO-NSS-team/FEDOT-benchmarks",
    "ITMO-NSS-team/Fedot-TS-Benchmark",
]
FILES = ("requirements.txt", "pyproject.toml", "setup.py", "setup.cfg", "environment.yml")

WEB = "https://github.com"
ROW = 'div[data-test-id="dg-repo-pkg-dependent"]'
PAGINATION = 'div[data-test-selector="pagination"]'
HEADERS = {"User-Agent": "pauk-analytics dependents reader"}
PAUSE = 1.5


def fetch(url: str) -> str:
    """Read one page, waiting out a busy answer."""
    for attempt in range(4):
        answer = requests.get(url, headers=HEADERS, timeout=60)
        if answer.status_code == 200:
            return answer.text
        if answer.status_code < 500 and answer.status_code != 429:
            raise RuntimeError(f"{url} answered HTTP {answer.status_code}")
        time.sleep(PAUSE * (attempt + 1))
    raise RuntimeError(f"{url} answered HTTP {answer.status_code}")


def _page_rows(html: str) -> tuple[BeautifulSoup, list]:
    """The parsed page and its dependent rows, from the markup or the embedded payload."""
    soup = BeautifulSoup(html, "html.parser")
    rows = soup.select(ROW)
    if not rows:
        tag = soup.find("script", attrs={"data-target": "react-app.embeddedData"})
        if tag:
            payload = json.loads(tag.get_text()).get("payload", {})
            value = payload.get("dependencyGraphDependentsRoute", {}).get("value", "")
            if value:
                soup = BeautifulSoup(value, "html.parser")
                rows = soup.select(ROW)
    return soup, rows


def page_dependents(url: str) -> list[str]:
    """Repositories one dependents page names, following its Next link to the end."""
    names: list[str] = []
    while url:
        soup, rows = _page_rows(fetch(url))
        names += [a["href"].strip("/") for row in rows for a in row.select("a.text-bold")]
        nxt = next((a for a in soup.select(f"{PAGINATION} a") if a.get_text(strip=True) == "Next"), None)
        url = urljoin(WEB, nxt["href"]) if nxt else None
        if url:
            time.sleep(PAUSE)
    return names


def dependents(full_name: str) -> list[str]:
    """Every repository that depends on a repository, over its packages too."""
    base = f"{WEB}/{full_name}/network/dependents"
    html = fetch(base)
    if "Network Dependents" not in html:
        raise RuntimeError(f"{full_name}: not the dependents page, access or markup changed")
    soup, _ = _page_rows(html)
    found = set(page_dependents(base))
    for link in sorted({urljoin(WEB, a["href"]) for a in soup.select('a[href*="package_id="]')}):
        found |= set(page_dependents(link))
    return sorted(found)


def main() -> None:
    report = []
    for full_name in TARGETS:
        owner, name = full_name.split("/", 1)
        status, meta = gh.get(f"{gh.API}/repos/{owner}/{name}")
        row = {
            "repo": full_name,
            "status": status,
            "exists": status == 200,
            "fork": None,
            "parent": None,
            "stars": None,
            "pushed_at": None,
            "default_branch": None,
            "deps": {},
        }
        if status == 200 and isinstance(meta, dict):
            row.update({
                "fork": meta.get("fork"),
                "parent": (meta.get("parent") or {}).get("full_name"),
                "stars": meta.get("stargazers_count"),
                "pushed_at": meta.get("pushed_at"),
                "default_branch": meta.get("default_branch"),
            })
            for filename in FILES:
                code, payload = gh.get(f"{gh.API}/repos/{owner}/{name}/contents/{filename}")
                if code != 200 or not isinstance(payload, dict):
                    continue
                content = base64.b64decode(payload.get("content") or "").decode("utf-8", "replace")
                hits = [line.strip() for line in content.splitlines() if "fedot" in line.casefold()]
                row["deps"][filename] = hits[:3]
        report.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)

    listed = {row["repo"]: dependents(row["repo"]) for row in report if row["exists"]}
    for full_name, names in listed.items():
        print(f"{full_name}: {len(names)} dependents", flush=True)
    (OUT / "fedot_dependents.json").write_text(
        json.dumps({
            "fetched_on": date.today().isoformat(),
            "route": f"{WEB}/<owner>/<repo>/network/dependents",
            "total": {k: len(v) for k, v in listed.items()},
            "dependents": listed,
        }, ensure_ascii=False, indent=1),
        encoding="utf-8",
    )
    (OUT / "fedot_family_github.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
