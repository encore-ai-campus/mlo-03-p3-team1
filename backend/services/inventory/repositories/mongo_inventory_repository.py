import os
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from pymongo import MongoClient
from pymongo.errors import PyMongoError

PRODUCT_COLLECTION = "inventory_product_read_model"
STATE_COLLECTION = "inventory_read_model_state"
STATE_ID = "product_stock"
MAX_HEARTBEAT_AGE = timedelta(seconds=15)


def connect_read_model(timeout_ms):
    uri = os.getenv("INVENTORY_READ_MODEL_MONGO_URI", "").strip()
    name = os.getenv("MONGO_DB", "").strip()
    if not uri or not name:
        raise ValueError("INVENTORY_READ_MODEL_MONGO_URI and MONGO_DB are required")
    client = MongoClient(uri, tz_aware=True, connectTimeoutMS=timeout_ms,
                         serverSelectionTimeoutMS=timeout_ms, timeoutMS=timeout_ms)
    return client[name]


@lru_cache
def _read_database():
    return connect_read_model(350)


def read_product(database, product_id):
    minimum = datetime.now(timezone.utc) - MAX_HEARTBEAT_AGE
    pipeline = [
        {"$match": {"_id": product_id, "deleted": {"$ne": True}}},
        {"$lookup": {"from": STATE_COLLECTION, "as": "state", "pipeline": [
            {"$match": {"_id": STATE_ID, "ready": True, "heartbeat_at": {"$gte": minimum}}},
            {"$project": {"_id": 0, "generation": 1}},
        ]}},
        {"$match": {"$expr": {"$in": ["$generation", "$state.generation"]}}},
        {"$project": {"_id": 0, "product_name": 1, "locations": 1, "total_quantity": 1, "as_of": 1}},
    ]
    with database[PRODUCT_COLLECTION].aggregate(pipeline) as results:
        return next(results, None)


def projected_product(product_id):
    enabled = os.getenv("INVENTORY_READ_MODEL_ENABLED", "").strip().lower() in {"true", "1"}
    if not enabled:
        return None
    try:
        return read_product(_read_database(), product_id)
    except (PyMongoError, ValueError):
        return None
