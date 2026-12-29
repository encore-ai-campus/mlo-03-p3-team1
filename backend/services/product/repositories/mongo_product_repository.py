"""쇼핑몰 공개 상세 문서와 기존 Kafka 상품 등록 이벤트를 조회한다."""
import logging
import os
from functools import lru_cache

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from common.core.exceptions import AppException

from .catalog_repository import DISCLOSURE_FIELDS

logger = logging.getLogger(__name__)
SNAPSHOT_KIND = "shop_product_snapshot_v1"


class SnapshotUnavailable(AppException):
    status_code = 503
    code = "PRODUCT_SNAPSHOT_UNAVAILABLE"


def snapshot_enabled():
    return bool(os.getenv("MONGO_DETAIL_COLLECTION", "").strip())


def snapshot_collection():
    events = product_collection()
    if events is None:
        raise SnapshotUnavailable("MongoDB 연결 설정을 확인해 주세요.")
    return events.database[os.environ["MONGO_DETAIL_COLLECTION"]]


def read_snapshot(key):
    try:
        row = snapshot_collection().find_one({"_id": key, "kind": SNAPSHOT_KIND}, {"_id": 0, "snapshot": 1})
    except (PyMongoError, ValueError) as exc:
        raise SnapshotUnavailable("상품 상세 저장소에 연결할 수 없습니다.") from exc
    if row is None and isinstance(key, int):
        return None
    data = row.get("snapshot") if row else None
    if not isinstance(data, dict):
        raise SnapshotUnavailable("상품 상세 데이터가 준비되지 않았습니다.")
    if isinstance(key, int):
        product = data.get("product", {})
        if not isinstance(product, dict) or product.get("id") != key or not all(k in data for k in (
            "store_stock", "question_board", "disclosure", "category"
        )) or not all(k in product for k in ("reviews", "reviews_capped", "likes", "stock")):
            raise SnapshotUnavailable("상품 상세 데이터가 불완전합니다.")
        for field in ("reviews", "reviews_capped", "likes", "stock"):
            data[field] = product[field]
    return data


@lru_cache
def product_collection():
    if not all(os.getenv(key) for key in (
        "MONGO_HOST", "MONGO_USER", "MONGO_PASSWORD", "MONGO_DB", "MONGO_COLLECTION",
    )):
        return None
    client = MongoClient(
        host=os.environ["MONGO_HOST"], port=int(os.getenv("MONGO_PORT") or 27017),
        username=os.environ["MONGO_USER"], password=os.environ["MONGO_PASSWORD"],
        authSource=os.getenv("MONGO_AUTH_SOURCE") or "admin", timeoutMS=2000,
    )
    return client[os.environ["MONGO_DB"]][os.environ["MONGO_COLLECTION"]]


def read_cdc_reviews(pid, limit, offset):
    """Return a page of public reviews, or None in a SQL-only installation."""
    try:
        events = product_collection()
        if events is None:
            if snapshot_enabled() or any(os.getenv(k) for k in ("MONGO_HOST", "MONGO_DB", "MONGO_USER", "MONGO_PASSWORD", "MONGO_COLLECTION")):
                raise SnapshotUnavailable("MongoDB 연결 설정을 확인해 주세요.")
            return None
        reviews = events.database["reviews_cdc"]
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
            "items": [{"id": row["review_id"], "date": row["created_at"], "body": row["body"],
                       "stars": row["stars"], "author": "회원***"} for row in page],
        }
    except (PyMongoError, ValueError) as exc:
        raise SnapshotUnavailable("리뷰 저장소에 연결할 수 없습니다.") from exc


def read_product_detail(pid):
    if not 0 < pid < 2**63:
        return None
    try:
        collection = product_collection()
        if collection is None:
            return None
        event = collection.find_one(
            {"topic": "add_product", "value.product_id": pid},
            {"value": 1, "_id": 0},
            sort=[("consumed_at", -1), ("offset", -1)],
        )
    except (PyMongoError, ValueError):
        logger.warning("MongoDB 상품 조회 실패, 기존 조회 사용 product_id=%s", pid)
        return None

    value = event.get("value") if event else None
    if not isinstance(value, dict) or value.get("product_id") != pid:
        return None
    disclosure = value.get("disclosure")
    if not isinstance(disclosure, dict) or not all(
        key in disclosure and isinstance(disclosure[key], (str, type(None))) for key in DISCLOSURE_FIELDS
    ):
        return None
    if not all(isinstance(value.get(key), str) and value[key] for key in ("brand_name", "product_name")):
        return None
    if not all(type(value.get(key)) is int and value[key] >= 0 for key in ("list_price", "sale_price")):
        return None
    return {
        "product": {
            "id": pid, "name": value["product_name"], "brand": value["brand_name"],
            "list": value["list_price"], "price": value["sale_price"],
            "image": value.get("image_url") if isinstance(value.get("image_url"), str) else None,
        },
        "disclosure": {key: disclosure[key] for key in DISCLOSURE_FIELDS},
    }
