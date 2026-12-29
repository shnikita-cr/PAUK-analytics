"""Minimal GitHub API helper with a disk cache and rate-limit waits.

Shared by the scripts that query the API, so the token, the cache and the
handling of rate limits live in one place.
"""

from __future__ import annotations

import time

import requests

from cache import cached as disk_cached
from config import GITHUB  # noqa: E402
from settings import optional

API = "https://api.github.com"
CACHE = GITHUB / "cache"
CACHE.mkdir(parents=True, exist_ok=True)

TOKEN = optional("GITHUB_TOKEN")

session = requests.Session()
session.headers.update({
    "Accept": "application/vnd.github+json",
    "User-Agent": "pauk-fork-analysis",
    "X-GitHub-Api-Version": "2026-03-10",
})
if TOKEN:
    session.headers["Authorization"] = f"Bearer {TOKEN}"


class ApiError(RuntimeError):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"HTTP {status}: {message}")
        self.status = status
        self.message = message


def _wait_for_quota(response: requests.Response) -> None:
    if response.headers.get("X-RateLimit-Remaining") == "0":
        reset = float(response.headers.get("X-RateLimit-Reset", "0"))
        delay = max(reset - time.time(), 0) + 5
        print(f"rate limit exhausted, sleeping {delay:.0f}s", flush=True)
        time.sleep(delay)


def request(url: str, params: dict | None = None, attempts: int = 4) -> requests.Response:
    """GET with retries and keep response headers for Link pagination."""
    last: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            response = session.get(url, params=params, timeout=40)
        except requests.RequestException as exc:
            last = exc
            time.sleep(min(5 * attempt, 30))
            continue
        if response.status_code in (403, 429):
            _wait_for_quota(response)
            retry_after = response.headers.get("Retry-After")
            time.sleep(float(retry_after) if retry_after else min(10 * attempt, 60))
            last = ApiError(response.status_code, response.text[:200])
            continue
        if response.status_code >= 500:
            time.sleep(min(10 * attempt, 60))
            last = ApiError(response.status_code, response.text[:200])
            continue
        return response
    if isinstance(last, ApiError):
        raise last
    if last is not None:
        raise ApiError(0, str(last))
    raise ApiError(0, "request failed")


def get(url: str, params: dict | None = None, attempts: int = 4) -> tuple[int, object]:
    """GET with retries; returns (status, payload) and never raises on 404/403."""
    response = request(url, params, attempts)
    if response.status_code in (200, 201):
        return response.status_code, response.json()
    return response.status_code, None


def cached(key: str, fetch):
    """Fetch once, keep the payload on disk, and reuse it on later runs."""
    path = CACHE / f"{key}.json"
    return disk_cached(path, fetch)


def paged(
    url: str, params: dict | None = None, limit: int = 10, per_page: int = 100
) -> tuple[list[dict], int]:
    """All pages of a list endpoint; returns (items, pages_read)."""
    items: list[dict] = []
    pages = 0
    page = 1
    while page <= limit:
        status, payload = get(url, params={"per_page": per_page, "page": page, **(params or {})})
        pages += 1
        if status != 200 or not isinstance(payload, list):
            break
        items.extend(payload)
        if len(payload) < per_page:
            break
        page += 1
    return items, pages
