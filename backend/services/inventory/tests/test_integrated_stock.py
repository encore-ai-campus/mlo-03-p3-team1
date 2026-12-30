from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from services.inventory.repositories.integrated_stock_repository import InventoryProjectionUnavailable
from services.inventory.services.integrated_stock_service import product_stock, status_of


def test_product_status_and_nearby_stock():
    def store(code, quantity, lon):
        return {"warehouse_id": code, "name": code, "type": "오프라인 매장", "quantity": quantity,
                "lat": 37.5, "lon": lon}

    row = {"product_name": "세럼", "as_of": datetime.now(timezone.utc), "total_quantity": 16,
           "locations": [store("ST-A", 0, 127.0), store("ST-B", 11, 128.0), store("ST-C", 5, 127.01)]}
    database = SimpleNamespace(inventory_projection=SimpleNamespace(find_one=lambda *_: {"_id": "lot"}),
                               inventory_by_product=SimpleNamespace(find_one=lambda _: row))
    result = product_stock(database, 1, "ST-A", 10)
    assert result["total_quantity"] == 16
    assert [location["status"] for location in result["locations"]] == ["out", "normal", "low"]
    assert [location["warehouse_id"] for location in result["nearby_stores"]] == ["ST-C", "ST-B"]
    assert status_of(10, 10) == "low"


def test_status_is_unavailable_before_baseline():
    database = SimpleNamespace(inventory_projection=SimpleNamespace(find_one=lambda *_: None))
    with pytest.raises(InventoryProjectionUnavailable):
        product_stock(database, 1, None, 10)
