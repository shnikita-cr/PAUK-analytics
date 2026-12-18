"""Minimal OpenAlex API helper with a disk cache, shared by the pipeline.

Keeps the key, the mailto and the raw-page cache in one place, the same way
`gh.py` does for GitHub. Callers must build `params` byte-identically to keep
previously cached pages valid: `filter`, `per-page`, `cursor`, `select`, then
`mailto` and `api_key` only when set.
"""

from __future__ import annotations

import hashlib
import json
import time

import requests

from cache import cached
from config import OPENALEX  # noqa: E402
from settings import optional

API = "https://api.openalex.org"
MAILTO = optional("OPENALEX_MAILTO")
# Without a key every request draws from a $0.10 budget shared by the whole
# network IP, which the ~1000 pages of this crawl exhaust within minutes.
API_KEY = optional("OPENALEX_API_KEY")
RAW = OPENALEX / "raw"
RAW.mkdir(parents=True, exist_ok=True)


def cached_get(url: str, params: dict) -> dict:
    """Fetch a page, storing the raw response next to the query that produced it."""
    key = hashlib.sha1(json.dumps([url, params], sort_keys=True).encode()).hexdigest()
    path = RAW / f"{key}.json"
    def fetch():
        response = requests.get(url, params=params, timeout=60)
        if response.status_code == 429:
            time.sleep(5)
            response = requests.get(url, params=params, timeout=60)
        response.raise_for_status()
        payload = response.json()
        time.sleep(0.2)
        return payload
    return cached(path, fetch)
