"""Kafka 컨슈머가 저장한 상품 등록 이벤트에서 공개 상세 정보만 읽는다."""
import logging
import os
from functools import lru_cache

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from .catalog_repository import DISCLOSURE_FIELDS

logger = logging.getLogger(__name__)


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
