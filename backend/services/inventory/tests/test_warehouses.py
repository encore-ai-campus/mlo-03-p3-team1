import pytest
from dotenv import dotenv_values
from sqlalchemy import create_engine, event, text

from app.main import app
from common.database.dependencies import get_db_engine
from common.stock import shipment_lots
from scripts.seed_warehouses import distribute
from scripts.set_warehouse_key import save_key
from services.inventory.services.warehouse_service import WarehouseService, status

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
    for path in ["/inventory", "/products", "/products/1", "/products/totals?ids=1", "/ST-1/stock"]:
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
    assert read("/ST-1/stock").json()["data"] == [{"id": 1, "name": "크림", "brand": "브랜드", "quantity": 9}]
    assert read("/products/totals?ids=1,2,999,1").json()["data"] == {"1": 50, "2": 0}
    assert read("/products/1").json()["data"]["allocations"] == [{"id": "ST-1", "quantity": 9}]
    assert read("/products/2").json()["data"]["allocations"] == []
    assert read("/products/3").status_code == read("/unknown/stock").status_code == 404
    assert read("/products/0").status_code == 422


@pytest.mark.parametrize("ids", ["", "0", "a", "1,,2", ",".join(["1"] * 101), str(2**64), f"1,{2**64}"])
def test_totals_rejects_bad_ids(inventory, ids):
    assert inventory.get(URL + "/products/totals", params={"ids": ids}, headers=HEADERS).status_code == 422


def test_totals_accepts_the_same_ids_as_product_detail(inventory, monkeypatch):
    # 상품 키는 BIGINT UNSIGNED이다. 가장 긴 ID 100개도 한 번에 받는다.
    asked = []
    monkeypatch.setattr(WarehouseService, "product_totals", lambda self, ids: asked.extend(ids) or {})
    ids = [2**64 - 1 - i for i in range(100)]
    response = inventory.get(URL + "/products/totals", params={"ids": ",".join(map(str, ids))}, headers=HEADERS)
    assert response.status_code == 200 and asked == ids


@pytest.fixture
def lot_inventory(inventory, monkeypatch):
    """LOT 재고로 전환한 상태. 실행한 SQL을 함께 모은다."""
    monkeypatch.setattr(shipment_lots, "enabled", lambda *args, **kwargs: True)
    engine = app.dependency_overrides[get_db_engine]()
    with engine.begin() as c:
        c.execute(text("CREATE TABLE warehouse_lot_stock (warehouse_id,product_id,lot_id,quantity)"))
        c.execute(text("INSERT INTO warehouse_lot_stock VALUES ('ST-1',1,10,4),('ST-1',1,11,3),('ST-1',2,20,0),('DC-1',1,10,90)"))
    statements = []
    event.listen(engine, "before_cursor_execute", lambda conn, cursor, statement, *_: statements.append(" ".join(statement.split())))
    return inventory, statements


def test_site_stock_does_not_add_up_the_lots_of_other_sites(lot_inventory):
    client, statements = lot_inventory
    assert client.get(URL + "/ST-1/stock", headers=HEADERS).json()["data"] == [
        {"id": 1, "name": "크림", "brand": "브랜드", "quantity": 7}]
    # 전국 LOT(약 360만 행)를 상품별로 합산하면 수십 초가 걸린다. 이 거점의 합계 하나만 읽는다.
    sql = next(s for s in statements if "warehouse_lot_stock" in s)
    assert sql.count("warehouse_lot_stock") == 1 and "GROUP BY warehouse_id, product_id" in sql


def test_totals_add_up_only_the_requested_products(lot_inventory):
    client, statements = lot_inventory
    assert client.get(URL + "/products/totals?ids=1,2", headers=HEADERS).json()["data"] == {"1": 97, "2": 0}
    sql = next(s for s in statements if "warehouse_lot_stock" in s)
    assert "WHERE product_id IN (" in sql.split("GROUP BY")[0]


def test_seed_and_thresholds():
    sites = [{"id": i} for i in range(68)]
    for qty in [0, 1, 63, 64, 10000]:
        rows = list(distribute([(1, qty)], sites))
        assert sum(r["qty"] for r in rows) == qty
        assert len(set(r["site"] for r in rows)) == len(rows)
    assert [status(dict(stock=n, capacity=100, delayed=d)) for n, d in
            [(19, 0), (20, 0), (89, 1), (90, 0)]] == ["재고 부족", "정상", "배송 지연", "재고 과잉"]
