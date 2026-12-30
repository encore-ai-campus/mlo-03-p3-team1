import math
import re

from pymongo.errors import PyMongoError

from common.core.exceptions import NotFoundException

from ..repositories.integrated_stock_repository import InventoryProjectionUnavailable, ready_collection


def status_of(quantity, threshold):
    if quantity == 0:
        return "out"
    return "low" if quantity <= threshold else "normal"


def warehouse_stock(database, warehouse_id, status, threshold, query, limit, offset):
    location_filter = {"warehouse_id": warehouse_id}
    if status == "out":
        location_filter["quantity"] = 0
    elif status == "low":
        location_filter["quantity"] = {"$gt": 0, "$lte": threshold}
    filters = {"locations": {"$elemMatch": location_filter}}
    if query:
        escaped = re.escape(query)
        filters["$or"] = [{"product_name": {"$regex": escaped, "$options": "i"}},
                          {"brand_name": {"$regex": escaped, "$options": "i"}}]
        if query.isascii() and query.isdecimal() and int(query) < 2**63:
            filters["$or"].append({"_id": int(query)})
    try:
        collection = ready_collection(database)
        total = collection.count_documents(filters)
        projection = {"product_name": 1, "brand_name": 1, "as_of": 1,
                      "locations": {"$elemMatch": {"warehouse_id": warehouse_id}}}
        rows = list(collection.find(filters, projection).sort("_id").skip(offset).limit(limit))
    except PyMongoError as exc:
        raise InventoryProjectionUnavailable("통합 재고를 조회하지 못했습니다.") from exc
    items = []
    for row in rows:
        quantity = row["locations"][0]["quantity"]
        items.append({"product_id": row["_id"], "product_name": row["product_name"],
                      "brand_name": row.get("brand_name"), "quantity": quantity,
                      "status": status_of(quantity, threshold), "as_of": row["as_of"]})
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def _distance(first, second):
    if any(location.get(coordinate) is None for location in (first, second) for coordinate in ("lat", "lon")):
        return None
    lat1, lat2 = map(math.radians, (first["lat"], second["lat"]))
    lon_delta = math.radians(second["lon"] - first["lon"])
    value = math.sin((lat2 - lat1) / 2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(lon_delta / 2)**2
    return round(12742 * math.asin(math.sqrt(min(1, value))), 2)


def product_stock(database, product_id, warehouse_id, threshold):
    try:
        row = ready_collection(database).find_one({"_id": product_id})
    except PyMongoError as exc:
        raise InventoryProjectionUnavailable("통합 재고를 조회하지 못했습니다.") from exc
    if row is None:
        raise NotFoundException("통합 재고에 해당 상품이 없습니다.")
    locations = [{**item, "status": status_of(item["quantity"], threshold)} for item in row["locations"]]
    origin = next((item for item in locations if item["warehouse_id"] == warehouse_id), None)
    nearby = []
    if origin:
        nearby = [{**item, "distance_km": _distance(origin, item)} for item in locations
                  if item["warehouse_id"] != warehouse_id and item["type"] == "오프라인 매장"
                  and item["quantity"] > 0]
        nearby = sorted(nearby, key=lambda item: (item["distance_km"] is None,
                                                  item["distance_km"] or 0, item["warehouse_id"]))[:10]
    return {"product_id": product_id, "product_name": row["product_name"], "as_of": row["as_of"],
            "total_quantity": row["total_quantity"], "locations": locations, "nearby_stores": nearby}
