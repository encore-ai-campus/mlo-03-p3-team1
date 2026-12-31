import os
import re
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from pymongo import MongoClient
from pymongo.errors import PyMongoError

PRODUCT_COLLECTION = "inventory_product_read_model"
WAREHOUSE_DATABASE = "umnidb"
WAREHOUSE_COLLECTION = "inventory_warehouse_read_model"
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

def read_warehouse(database, warehouse_id, status, threshold, query, limit, offset):
    minimum = datetime.now(timezone.utc) - MAX_HEARTBEAT_AGE
    state = database[STATE_COLLECTION].find_one({
        "_id": STATE_ID, "ready": True, "warehouse_projection": True,
        "heartbeat_at": {"$gte": minimum},
    })
    if state is None:
        return None
    matches = {"locations.warehouse_id": warehouse_id, "generation": state["generation"],
               "deleted": {"$ne": True}}
    if query:
        literal = {"$regex": re.escape(query), "$options": "i"}
        matches["$or"] = [{"product_name": literal}, {"brand_name": literal}]
        if query.isascii() and query.isdecimal() and int(query) < 2**63:
            matches["$or"].append({"_id": int(query)})
    location = {"locations.warehouse_id": warehouse_id}
    if status == "out":
        location["locations.quantity"] = 0
    elif status == "low":
        location["locations.quantity"] = {"$gte": 1, "$lte": threshold}
    pipeline = [
        {"$match": matches},
        {"$unwind": "$locations"},
        {"$match": location},
        {"$facet": {
            "count": [{"$count": "total"}],
            "items": [{"$sort": {"_id": 1}}, {"$skip": offset}, {"$limit": limit},
                      {"$project": {"_id": 0, "product_id": "$_id", "product_name": 1,
                                    "brand_name": 1, "quantity": "$locations.quantity", "as_of": 1}}],
        }},
    ]
    with database.client[WAREHOUSE_DATABASE][WAREHOUSE_COLLECTION].aggregate(pipeline) as results:
        page = next(results)
    return (page["count"][0]["total"] if page["count"] else 0), page["items"]


def projected_warehouse(warehouse_id, status, threshold, query, limit, offset):
    enabled = os.getenv("INVENTORY_READ_MODEL_ENABLED", "").strip().lower() in {"true", "1"}
    if not enabled:
        return None
    try:
        return read_warehouse(_read_database(), warehouse_id, status, threshold, query, limit, offset)
    except (PyMongoError, ValueError):
        return None


def projected_warehouse_totals():
    if os.getenv("INVENTORY_READ_MODEL_ENABLED", "").strip().lower() not in {"true", "1"}:
        return None
    try:
        database = _read_database()
        minimum = datetime.now(timezone.utc) - MAX_HEARTBEAT_AGE
        state = database[STATE_COLLECTION].find_one({
            "_id": STATE_ID, "ready": True, "warehouse_projection": True,
            "heartbeat_at": {"$gte": minimum},
        })
        if state is None:
            return None
        with database.client[WAREHOUSE_DATABASE][WAREHOUSE_COLLECTION].aggregate([
            {"$match": {"generation": state["generation"], "deleted": {"$ne": True}}},
            {"$unwind": "$locations"},
            {"$group": {"_id": "$locations.warehouse_id", "stock": {"$sum": "$locations.quantity"}}},
        ]) as totals:
            return {row["_id"]: int(row["stock"]) for row in totals}
    except (PyMongoError, ValueError):
        return None
