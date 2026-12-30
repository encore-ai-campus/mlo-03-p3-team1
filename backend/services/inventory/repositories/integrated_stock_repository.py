import os
from functools import lru_cache

from pymongo import MongoClient

from common.core.exceptions import AppException


class InventoryProjectionUnavailable(AppException):
    status_code = 503
    code = "INVENTORY_PROJECTION_UNAVAILABLE"


@lru_cache
def inventory_database():
    keys = ("MONGO_HOST", "MONGO_DB", "MONGO_USER", "MONGO_PASSWORD")
    if not all(os.getenv(key) for key in keys):
        raise InventoryProjectionUnavailable("통합 재고 조회 설정을 불러오지 못했습니다.")
    client = MongoClient(host=os.environ["MONGO_HOST"], port=int(os.getenv("MONGO_PORT") or 27017),
                         username=os.environ["MONGO_USER"], password=os.environ["MONGO_PASSWORD"],
                         authSource=os.getenv("MONGO_AUTH_SOURCE") or "admin", timeoutMS=4000,
                         tz_aware=True)
    return client[os.environ["MONGO_DB"]]


def ready_collection(database):
    if not database.inventory_projection.find_one({"_id": "lot", "ready": True}, {"_id": 1}):
        raise InventoryProjectionUnavailable("LOT 재고의 초기 데이터를 준비하고 있습니다.")
    return database.inventory_by_product
