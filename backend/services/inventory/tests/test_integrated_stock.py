import pytest
from pymongo.errors import ServerSelectionTimeoutError
from sqlalchemy import create_engine, text

from common.core.exceptions import NotFoundException
from services.inventory.repositories import mongo_inventory_repository
from services.inventory.services.integrated_stock_service import product_stock, warehouse_stock


@pytest.fixture
def database():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        for statement in (
            "CREATE TABLE products (product_id INTEGER PRIMARY KEY, product_name TEXT, brand_name TEXT)",
            "INSERT INTO products VALUES (1,'상품','Brand'),(2,'할인 50%','Brand'),(3,'품절',NULL),(4,'미입고',NULL)",
            """CREATE TABLE warehouse (
                warehouse_id TEXT PRIMARY KEY, name TEXT, facility_type TEXT, latitude REAL, longitude REAL
            )""",
            """INSERT INTO warehouse VALUES ('ST-A','A','오프라인 매장',37.5,127),
                ('ST-B','B','오프라인 매장',37.5,128),('ST-C','C','오프라인 매장',37.5,127.01)""",
            """CREATE TABLE warehouse_lot_stock (
                warehouse_id TEXT, product_id INTEGER, lot_id INTEGER, quantity INTEGER
            )""",
            """INSERT INTO warehouse_lot_stock VALUES ('ST-A',1,1,0),('ST-B',1,1,11),('ST-C',1,1,5),
                ('ST-A',2,2,4),('ST-A',2,3,6),('ST-A',3,4,0)""",
        ):
            conn.execute(text(statement))
    yield engine
    engine.dispose()


def test_warehouse_filters_pagination_and_literal_search(database):
    page = warehouse_stock(database, "ST-A", "all", 10, "", 1, 1)
    assert page["total"] == 3
    assert [(item["product_id"], item["quantity"], item["status"]) for item in page["items"]] == [(2, 10, "low")]
    assert warehouse_stock(database, "ST-A", "out", 10, "", 20, 0)["total"] == 2
    assert warehouse_stock(database, "ST-A", "low", 10, "%", 20, 0)["total"] == 1
    assert warehouse_stock(database, "ST-A", "all", 10, "brand", 20, 0)["total"] == 2
    assert warehouse_stock(database, "ST-A", "all", 10, "2", 20, 3)["total"] == 1


def test_product_status_and_nearby_stock_after_transfer(database):
    result = product_stock(database, 1, "ST-A", 10)
    assert result["total_quantity"] == 16
    assert [location["status"] for location in result["locations"]] == ["out", "normal", "low"]
    assert [location["warehouse_id"] for location in result["nearby_stores"]] == ["ST-C", "ST-B"]

    with database.begin() as conn:
        conn.execute(text("UPDATE warehouse_lot_stock SET quantity = 11 WHERE warehouse_id = 'ST-A' AND product_id = 1"))
        conn.execute(text("UPDATE warehouse_lot_stock SET quantity = 0 WHERE warehouse_id = 'ST-B' AND product_id = 1"))

    transferred = product_stock(database, 1, "ST-A", 10)
    assert transferred["total_quantity"] == 16
    assert [location["status"] for location in transferred["locations"]] == ["normal", "out", "low"]
    assert [location["warehouse_id"] for location in transferred["nearby_stores"]] == ["ST-C"]


def test_product_without_stock_and_unknown_product(database):
    assert product_stock(database, 4, None, 10)["locations"] == []
    with pytest.raises(NotFoundException):
        product_stock(database, 5, None, 10)


def test_mongo_product_uses_the_same_response_without_reading_sql(database, monkeypatch):
    expected = product_stock(database, 1, "ST-A", 10)
    locations = [{key: value for key, value in item.items() if key != "status"} for item in expected["locations"]]
    document = {"product_name": expected["product_name"], "as_of": expected["as_of"],
                "locations": locations, "total_quantity": expected["total_quantity"]}
    monkeypatch.setenv("INVENTORY_READ_MODEL_ENABLED", "true")
    monkeypatch.setattr(mongo_inventory_repository, "_read_database", lambda: object())
    monkeypatch.setattr(mongo_inventory_repository, "read_product", lambda _, product_id: document)

    assert product_stock(None, 1, "ST-A", 10) == expected


def test_mongo_unavailable_or_missing_falls_back_to_mariadb(database, monkeypatch):
    monkeypatch.setenv("INVENTORY_READ_MODEL_ENABLED", "true")
    monkeypatch.setattr(mongo_inventory_repository, "_read_database", lambda: object())
    monkeypatch.setattr(mongo_inventory_repository, "read_product", lambda *_: None)
    assert product_stock(database, 1, None, 10)["total_quantity"] == 16

    def unavailable(*_):
        raise ServerSelectionTimeoutError()

    monkeypatch.setattr(mongo_inventory_repository, "read_product", unavailable)
    assert product_stock(database, 1, None, 10)["total_quantity"] == 16

def test_mongo_warehouse_preserves_page_response(database, monkeypatch):
    args = ("ST-A", "out", 10, "", 20, 0)
    expected = warehouse_stock(database, *args)
    rows = [{key: value for key, value in row.items() if key != "status"} for row in expected["items"]]
    monkeypatch.setenv("INVENTORY_READ_MODEL_ENABLED", "true")
    monkeypatch.setattr(mongo_inventory_repository, "_read_database", lambda: object())
    monkeypatch.setattr(mongo_inventory_repository, "read_warehouse", lambda *_: (expected["total"], rows))

    assert warehouse_stock(None, *args) == expected


def test_mongo_warehouse_falls_back_to_mariadb_when_unavailable(database, monkeypatch):
    args = ("ST-A", "out", 10, "", 20, 0)
    expected = warehouse_stock(database, *args)
    monkeypatch.setenv("INVENTORY_READ_MODEL_ENABLED", "true")
    monkeypatch.setattr(mongo_inventory_repository, "_read_database", lambda: object())

    def unavailable(*_):
        raise ServerSelectionTimeoutError()

    monkeypatch.setattr(mongo_inventory_repository, "read_warehouse", unavailable)
    result = warehouse_stock(database, *args)
    assert result["total"] == expected["total"]
    assert [row["product_id"] for row in result["items"]] == [row["product_id"] for row in expected["items"]]
