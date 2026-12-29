"""쇼핑몰 공개 상세 문서와 CDC로 복제한 상품·고시를 조회한다."""
import logging
import os
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

from bson.decimal128 import Decimal128
from pymongo import MongoClient
from pymongo.errors import PyMongoError

from common.core.exceptions import AppException

from .catalog_repository import DISCLOSURE_FIELDS

logger = logging.getLogger(__name__)
SNAPSHOT_KIND = "shop_product_snapshot_v1"
# Debezium Sink가 MariaDB products·product_disclosures를 상품 ID별 문서로 저장한다 (infra/kafka_connect).
PRODUCT_CDC_COLLECTION = "product_cdc"
DISCLOSURE_CDC_COLLECTION = "product_disclosure_cdc"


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


MONGO_CONNECTION_KEYS = ("MONGO_HOST", "MONGO_USER", "MONGO_PASSWORD", "MONGO_DB", "MONGO_COLLECTION")


def review_store_configured():
    return any(os.getenv(key) for key in (*MONGO_CONNECTION_KEYS, "MONGO_DETAIL_COLLECTION"))


@lru_cache
def product_collection():
    if not all(os.getenv(key) for key in MONGO_CONNECTION_KEYS):
        return None
    client = MongoClient(
        host=os.environ["MONGO_HOST"], port=int(os.getenv("MONGO_PORT") or 27017),
        username=os.environ["MONGO_USER"], password=os.environ["MONGO_PASSWORD"],
        authSource=os.getenv("MONGO_AUTH_SOURCE") or "admin", timeoutMS=2000,
    )
    return client[os.environ["MONGO_DB"]][os.environ["MONGO_COLLECTION"]]


def read_cdc_reviews(pid, limit, offset):
    try:
        events = product_collection()
        if events is None:
            raise SnapshotUnavailable("MongoDB 연결 설정을 확인해 주세요.")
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
    """CDC로 복제한 상품과 고시. 상품이 없거나 읽지 못하면 None, 고시만 없거나 읽지 못하면 disclosure가 None이다.
    가격은 넣지 않는다. 복제가 늦으면 결제 금액과 달라지므로 MariaDB 값을 쓴다."""
    if not 0 < pid < 2**63:
        return None
    try:
        collection = product_collection()
        if collection is None:
            return None
        row = collection.database[PRODUCT_CDC_COLLECTION].find_one({"_id": {"product_id": pid}})
    except (PyMongoError, ValueError):
        logger.warning("MongoDB 상품 조회 실패, 기존 조회 사용 product_id=%s", pid)
        return None

    if not row:
        return None
    if not all(isinstance(row.get(key), str) and row[key] for key in ("brand_name", "product_name")):
        return None
    # BIGINT는 int의 하위 클래스인 Int64로 저장된다.
    if not isinstance(row.get("category_id"), int):
        return None
    return {
        "product": {
            "id": pid, "category": int(row["category_id"]),
            "name": row["product_name"], "brand": row["brand_name"],
            "image": row.get("image_url"), "flags": row.get("flags"), "rating": _rating(row.get("rating_pct")),
        },
        "disclosure": _read_disclosure(collection.database, pid),
    }


def _read_disclosure(database, pid):
    """고시 내용과 원본의 버전(origin, 수정 시각). 고시를 읽지 못해도 상품 정보는 쓸 수 있도록 따로 처리한다."""
    try:
        row = database[DISCLOSURE_CDC_COLLECTION].find_one({"_id": {"product_id": pid}})
    except (PyMongoError, ValueError):
        logger.warning("MongoDB 고시 조회 실패, MariaDB 고시 사용 product_id=%s", pid)
        return None
    if not row or not all(isinstance(row.get(key), str) for key in (*DISCLOSURE_FIELDS, "origin", "updated_at")):
        return None
    try:
        # Debezium은 TIMESTAMP를 "2026-12-28T07:48:55Z" 같은 UTC 문자열로 저장한다.
        updated = int(datetime.fromisoformat(row["updated_at"]).timestamp())
    except ValueError:
        return None
    return {"fields": {key: row[key] for key in DISCLOSURE_FIELDS}, "origin": row["origin"], "updated": updated}


def _rating(value):
    # DECIMAL은 Decimal128로 저장된다. 목록 조회의 ROUND(rating_pct)와 같게 반올림한다.
    if not isinstance(value, Decimal128):
        return None
    return int(value.to_decimal().quantize(Decimal(1), ROUND_HALF_UP))
