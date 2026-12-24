import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, text

from common.database.dependencies import get_db_engine
from app.main import app
from services.inventory.services.warehouse_service import status
from scripts.seed_warehouses import distribute
from scripts.set_warehouse_key import save_key

URL = "/api/v1/admin/warehouses"
HEADERS = {"Authorization": "Bearer test-only"}


def test_save_key(tmp_path):
    env = tmp_path / ".env"
    env.write_text("DB_NAME=example\n", encoding="utf-8")
    save_key(env, "first")
    save_key(env, "second")
    for invalid in ("", "two words", "a\nDB_NAME=other"):
        with pytest.raises(ValueError):
            save_key(env, invalid)
    assert dotenv_values(env) == {"DB_NAME": "example", "WAREHOUSE_ADMIN_KEY": "second"}
    assert env.read_text().count("WAREHOUSE_ADMIN_KEY=") == 1


@pytest.fixture
def inventory(client, monkeypatch, tmp_path):
    monkeypatch.setenv("WAREHOUSE_ADMIN_KEY", "test-only")
    engine = create_engine(f"sqlite:///{tmp_path / 'stock.db'}")
    with engine.begin() as c:
        c.connection.driver_connection.create_function("LOCATE", 2, lambda a, b: b.find(a)+1)
        for sql in [
            "CREATE TABLE warehouse (warehouse_id,name,facility_type,region_id,address,longitude,latitude,source,capacity,delayed_count)",
            "INSERT INTO warehouse VALUES ('ST-1','매장','오프라인 매장',1,'서울',127,37,'SEMAS',10,0)",
            "CREATE TABLE products (product_id,product_name,brand_name)",
            "INSERT INTO products VALUES (1,'크림','브랜드'), (2,'세럼','브랜드')",
            "CREATE TABLE product_stock (product_id,quantity)",
            "INSERT INTO product_stock VALUES (1,50),(2,0)",
            "CREATE TABLE warehouse_stock (warehouse_id,product_id,quantity)",
            "INSERT INTO warehouse_stock VALUES ('ST-1',1,9)",
        ]:
            c.execute(text(sql))
    app.dependency_overrides[get_db_engine] = lambda: engine
    yield client
    engine.dispose()


def test_access(inventory, monkeypatch):
    public = inventory.get(URL + "/locations").json()["data"][0]
    assert public["status"] == "재고 과잉" and "stock" not in public
    for path in ["/inventory", "/products", "/products/1", "/ST-1/stock"]:
        assert inventory.get(URL + path).status_code == 401
    monkeypatch.delenv("WAREHOUSE_ADMIN_KEY")
    assert inventory.get(URL + "/inventory", headers=HEADERS).status_code == 401


def test_inventory(inventory):
    def read(path):
        return inventory.get(URL + path, headers=HEADERS)
    inventory_result = read("/inventory")
    assert inventory_result.headers["cache-control"] == "private, no-store"
    assert inventory_result.json()["data"][0]["stock"] == 9
    assert read("/products?q=크림").json()["data"][0]["id"] == 1
    item = read("/ST-1/stock").json()["data"][0]
    assert (item["quantity"], item["total"]) == (9, 50)
    assert read("/products/1").json()["data"]["allocations"] == [{"id": "ST-1", "quantity": 9}]
    assert read("/products/2").json()["data"]["allocations"] == []
    assert read("/products/3").status_code == read("/unknown/stock").status_code == 404
    assert read("/products/0").status_code == 422


def test_seed_and_thresholds():
    sites = [{"id": i} for i in range(68)]
    for qty in [0, 1, 63, 64, 10000]:
        rows = list(distribute([(1, qty)], sites))
        assert sum(r["qty"] for r in rows) == qty
        assert len(set(r["site"] for r in rows)) == len(rows)
    assert [status(dict(stock=n, capacity=100, delayed=d)) for n, d in
            [(19, 0), (20, 0), (89, 1), (90, 0)]] == ["재고 부족", "정상", "배송 지연", "재고 과잉"]
