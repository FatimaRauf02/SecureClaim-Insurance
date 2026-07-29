"""
MongoDB access layer.

Collections:
  claims            - one document per claim: current state snapshot
  documents         - one document per SourceDocument
  decision_trail    - append-only audit trail entries
  discrepancies     - discrepancy records found during verification

If Mongo is unreachable (no infra set up yet, e.g. running the demo
script locally) this module transparently falls back to an in-process
dict-backed store with the same interface, so the pipeline and demo
script always run end-to-end.
"""
from __future__ import annotations
import logging
from typing import Any, Optional
from app.config import MONGO_URI, MONGO_DB_NAME

logger = logging.getLogger("secureclaim.db")

_mongo_client = None
_db = None
_use_memory_fallback = False

# in-memory fallback store
_memory_store: dict[str, dict[str, dict]] = {
    "claims": {},
    "documents": {},
    "decision_trail": {},
    "discrepancies": {},
}


def _try_connect_mongo():
    global _mongo_client, _db, _use_memory_fallback
    try:
        from pymongo import MongoClient
        client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=1500)
        client.admin.command("ping")
        _mongo_client = client
        _db = client[MONGO_DB_NAME]
        _use_memory_fallback = False
        logger.info("Connected to MongoDB at %s", MONGO_URI)
    except Exception as e:  # noqa: BLE001 - deliberately broad: any infra
        logger.warning(
            "MongoDB unavailable (%s). Falling back to in-memory store. "
            "The pipeline will still run end-to-end; connect Mongo for "
            "persistence across restarts.", e,
        )
        _use_memory_fallback = True


_try_connect_mongo()


def _collection(name: str):
    return _db[name]


def upsert(collection: str, doc_id_field: str, doc: dict) -> None:
    if _use_memory_fallback:
        _memory_store[collection][doc[doc_id_field]] = doc
        return
    _collection(collection).update_one(
        {doc_id_field: doc[doc_id_field]}, {"$set": doc}, upsert=True
    )


def insert(collection: str, doc: dict) -> None:
    if _use_memory_fallback:
        key = doc.get("entry_id") or doc.get("discrepancy_id") or doc.get("doc_id")
        _memory_store[collection][key] = doc
        return
    _collection(collection).insert_one(doc)


def find_one(collection: str, query_field: str, value: Any) -> Optional[dict]:
    if _use_memory_fallback:
        return _memory_store[collection].get(value)
    return _collection(collection).find_one({query_field: value}, {"_id": 0})


def find_many(collection: str, query_field: str, value: Any) -> list[dict]:
    if _use_memory_fallback:
        return [
            d for d in _memory_store[collection].values()
            if d.get(query_field) == value
        ]
    return list(_collection(collection).find({query_field: value}, {"_id": 0}))


def find_all(collection: str) -> list[dict]:
    if _use_memory_fallback:
        return list(_memory_store[collection].values())
    return list(_collection(collection).find({}, {"_id": 0}))


def is_using_memory_fallback() -> bool:
    return _use_memory_fallback
