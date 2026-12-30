"""Read public shop product details, reviews, and questions from MongoDB CDC."""
import os
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

from bson.decimal128 import Decimal128
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from common.core.exceptions import AppException

from .catalog_repository import DISCLOSURE_FIELDS
from .detail_image_urls import detail_image_urls

SNAPSHOT_KIND = "shop_product_snapshot_v1"
PRODUCT_CDC_COLLECTION = "cdc_shop_product"
DISCLOSURE_CDC_COLLECTION = "cdc_shop_product_disclosure"
REVIEW_CDC_COLLECTION = "cdc_shop_review"
QUESTION_CDC_COLLECTION = "cdc_shop_product_question"
MONGO_CONNECTION_KEYS = ("MONGO_HOST", "MONGO_USER", "MONGO_PASSWORD", "MONGO_DB")


class SnapshotUnavailable(AppException):
    status_code = 503
    code = "PRODUCT_SNAPSHOT_UNAVAILABLE"


def cdc_configured():
    return any(os.getenv(key) for key in MONGO_CONNECTION_KEYS)


@lru_cache
def cdc_database():
    if not all(os.getenv(key) for key in MONGO_CONNECTION_KEYS):
        raise SnapshotUnavailable("MongoDB connection settings are incomplete.")
    client = MongoClient(
        host=os.environ["MONGO_HOST"], port=int(os.getenv("MONGO_PORT") or 27017),
        username=os.environ["MONGO_USER"], password=os.environ["MONGO_PASSWORD"],
        authSource=os.getenv("MONGO_AUTH_SOURCE") or "admin", timeoutMS=5000,
    )
    return client[os.environ["MONGO_DB"]]


def snapshot_collection():
    """Collection used by the standalone legacy snapshot export script."""
    return cdc_database()[os.environ["MONGO_DETAIL_COLLECTION"]]


def read_cdc_product(pid):
    try:
        db = cdc_database()
        row = db[PRODUCT_CDC_COLLECTION].find_one({"_id": {"product_id": pid}})
        if row is None:
            return None
        reviews = db[REVIEW_CDC_COLLECTION].count_documents({"_id.product_id": pid})
        rating = row.get("rating_pct")
        return {
            "product": {
                "id": pid, "category": row["category_id"], "name": row["product_name"],
                "brand": row["brand_name"], "list": row["list_price"], "price": row["sale_price"],
                "image": row.get("image_url"), "flags": row.get("flags"),
                "rating": int(rating.to_decimal().quantize(Decimal(1), ROUND_HALF_UP))
                if isinstance(rating, Decimal128) else None,
            },
            "reviews": (row.get("review_count") or 0) + reviews,
            "reviews_capped": bool(row.get("review_count_capped")),
            # MariaDB에 없는 값이라 CDC 재적재나 신규 등록 직후에는 비어 있다.
            "detail_image_urls": row.get("detail_image_urls") or detail_image_urls(pid),
            "disclosure": read_cdc_disclosure(db, pid),
        }
    except (PyMongoError, ValueError, KeyError) as exc:
        raise SnapshotUnavailable("Unable to read product details from MongoDB.") from exc


def read_cdc_disclosure(db, pid):
    projection = {key: 1 for key in (*DISCLOSURE_FIELDS, "origin")}
    projection["_id"] = 0
    row = db[DISCLOSURE_CDC_COLLECTION].find_one({"_id": {"product_id": pid}}, projection)
    if row is None:
        return None
    return {**{key: row.get(key) for key in DISCLOSURE_FIELDS}, "is_example": row.get("origin") != "ADMIN"}


def read_cdc_reviews(pid, limit, offset):
    try:
        reviews = cdc_database()[REVIEW_CDC_COLLECTION]
        query = {"_id.product_id": pid}
        summary = next(reviews.aggregate([
            {"$match": query},
            {"$group": {"_id": None, "total": {"$sum": 1}, "average": {"$avg": "$stars"}}},
        ]), None)
        rows = reviews.find(query, {"_id": 0, "review_id": 1, "created_at": 1, "body": 1, "stars": 1})
        page = rows.sort([("created_at", -1), ("review_id", -1)]).skip(offset).limit(limit)
        return {
            "total": summary["total"] if summary else 0,
            "average": round(summary["average"], 1) if summary else None,
            "items": [{"id": row["review_id"], "date": row["created_at"], "stars": row["stars"],
                       "body": row["body"], "author": "회원***"} for row in page],
        }
    except (PyMongoError, ValueError) as exc:
        raise SnapshotUnavailable("Unable to read product reviews from MongoDB.") from exc


def read_cdc_questions(pid, limit, offset):
    try:
        questions = cdc_database()[QUESTION_CDC_COLLECTION]
        page = next(questions.aggregate([
            {"$match": {"product_id": pid, "_id.is_example": {"$in": [False, True]}}},
            {"$facet": {
                "count": [{"$count": "total"}],
                "items": [
                    {"$sort": {"_id.is_example": 1, "_id.question_id": -1}},
                    {"$skip": offset}, {"$limit": limit},
                    {"$project": {"created_at": 1, "category": 1, "title": 1, "body": 1,
                                  "answer": 1, "answered_at": 1}},
                ],
            }},
        ]), {"count": [], "items": []})
        return {
            "total": page["count"][0]["total"] if page["count"] else 0,
            "items": [{
                "id": -row["_id"]["question_id"] if row["_id"]["is_example"] else row["_id"]["question_id"],
                "author": "예시" if row["_id"]["is_example"] else "회원***",
                "date": row["created_at"], "answered": row.get("answered_at"),
                **{key: row.get(key) for key in ("category", "title", "body", "answer")},
            } for row in page["items"]],
        }
    except (PyMongoError, ValueError) as exc:
        raise SnapshotUnavailable("Unable to read product questions from MongoDB.") from exc
