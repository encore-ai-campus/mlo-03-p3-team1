import math
from datetime import datetime, timezone

from common.core.exceptions import NotFoundException

from ..repositories import integrated_stock_repository as repository
from ..repositories.mongo_inventory_repository import projected_product, projected_warehouse


def status_of(quantity, threshold):
    if quantity == 0:
        return "out"
    return "low" if quantity <= threshold else "normal"


def warehouse_stock(database, warehouse_id, status, threshold, query, limit, offset):
    projected = projected_warehouse(warehouse_id, status, threshold, query, limit, offset)
    if projected is None:
        with database.begin() as conn:
            as_of = datetime.now(timezone.utc)
            total, rows = repository.warehouse_stock(conn, warehouse_id, status, threshold, query, limit, offset)
        rows = [{**row, "as_of": as_of} for row in rows]
    else:
        total, rows = projected
    items = [{**row, "quantity": int(row["quantity"]),
              "status": status_of(int(row["quantity"]), threshold)} for row in rows]
    return {"items": items, "total": total, "limit": limit, "offset": offset}


def _distance(first, second):
    if any(location.get(coordinate) is None for location in (first, second) for coordinate in ("lat", "lon")):
        return None
    lat1, lat2 = map(math.radians, (first["lat"], second["lat"]))
    lon_delta = math.radians(second["lon"] - first["lon"])
    value = math.sin((lat2 - lat1) / 2)**2 + math.cos(lat1) * math.cos(lat2) * math.sin(lon_delta / 2)**2
    return round(12742 * math.asin(math.sqrt(min(1, value))), 2)


def stock_document(rows, as_of):
    locations = []
    for row in rows:
        if row["warehouse_id"] is None:
            continue
        quantity = int(row["quantity"])
        locations.append({"warehouse_id": row["warehouse_id"], "name": row["name"], "type": row["type"],
                          "lat": float(row["lat"]) if row["lat"] is not None else None,
                          "lon": float(row["lon"]) if row["lon"] is not None else None,
                          "quantity": quantity})
    return {"product_name": rows[0]["product_name"], "as_of": as_of, "locations": locations,
            "total_quantity": sum(item["quantity"] for item in locations)}


def product_stock(database, product_id, warehouse_id, threshold):
    document = projected_product(product_id)
    if document is None:
        with database.begin() as conn:
            as_of = datetime.now(timezone.utc)
            rows = repository.product_stock(conn, product_id)
        if not rows:
            raise NotFoundException("통합 재고에 해당 상품이 없습니다.")
        document = stock_document(rows, as_of)
    locations = [{**item, "status": status_of(item["quantity"], threshold)} for item in document["locations"]]
    origin = next((item for item in locations if item["warehouse_id"] == warehouse_id), None)
    nearby = []
    if origin:
        nearby = [{**item, "distance_km": _distance(origin, item)} for item in locations
                  if item["warehouse_id"] != warehouse_id and item["type"] == "오프라인 매장"
                  and item["quantity"] > 0]
        nearby = sorted(nearby, key=lambda item: (item["distance_km"] is None,
                                                  item["distance_km"] or 0, item["warehouse_id"]))[:10]
    return {**document, "product_id": product_id, "locations": locations, "nearby_stores": nearby}
