"""MongoDB document exports using Extended JSON."""
import json
from urllib.parse import urlsplit
from cache import cached, digest
from config import MONGO
from settings import required


def documents(collection: str, *, projection: dict | None = None, filter_: dict | None = None,
              refresh: bool = False, offline: bool = True) -> list[dict]:
    uri, database = required('MONGO_URI'), required('MONGO_DB')
    target = MONGO / digest([uri, database, required('MONGO_SNAPSHOT')]) / (digest([collection, projection, filter_]) + '.json')
    def fetch() -> list[dict]:
        if urlsplit(uri).hostname not in {"localhost", "127.0.0.1", "::1", "mongo"}:
            raise ValueError("Only local MongoDB is permitted")
        from pymongo import MongoClient
        from bson import json_util
        with MongoClient(uri, serverSelectionTimeoutMS=15000) as client:
            return [json.loads(json_util.dumps(row)) for row in client[database][collection].find(filter_ or {}, projection)]
    return cached(target, fetch, refresh=refresh, offline=offline)
