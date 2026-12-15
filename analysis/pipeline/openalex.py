"""Minimal OpenAlex API helper with a disk cache, shared by the pipeline.

Keeps the key, the mailto and the raw-page cache in one place, the same way
`gh.py` does for GitHub. Callers must build `params` byte-identically to keep
previously cached pages valid: `filter`, `per-page`, `cursor`, `select`, then
`mailto` and `api_key` only when set.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from pathlib import Path

import requests
from dotenv import load_dotenv

API = "https://api.openalex.org"
ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")
MAILTO = os.environ.get("OPENALEX_MAILTO", "")
# Without a key every request draws from a $0.10 budget shared by the whole
# network IP, which the ~1000 pages of this crawl exhaust within minutes.
API_KEY = os.environ.get("OPENALEX_API_KEY", "")
RAW = ROOT / "data" / "raw" / "openalex"
RAW.mkdir(parents=True, exist_ok=True)


def cached_get(url: str, params: dict) -> dict:
    """Fetch a page, storing the raw response next to the query that produced it."""
    key = hashlib.sha1(json.dumps([url, params], sort_keys=True).encode()).hexdigest()
    path = RAW / f"{key}.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    response = requests.get(url, params=params, timeout=60)
    if response.status_code == 429:
        time.sleep(5)
        response = requests.get(url, params=params, timeout=60)
    response.raise_for_status()
    payload = response.json()
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    time.sleep(0.2)
    return payload
