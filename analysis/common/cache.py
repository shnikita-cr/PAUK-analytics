"""Atomic JSON cache shared by source clients."""
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            json.dump(value, stream, ensure_ascii=False, allow_nan=False)
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def cached(path: Path, fetch: Callable[[], T], *, refresh: bool = False, offline: bool = False) -> T:
    if path.is_file() and not refresh:
        return json.loads(path.read_text(encoding="utf-8"))
    if offline:
        raise FileNotFoundError(path)
    value = fetch()
    write_json(path, value)
    return value
