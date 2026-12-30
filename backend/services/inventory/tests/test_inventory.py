# 관리자 재고 입고·조정·이동과 재고 이동 이력 조회 API를 검증합니다.
# 실제 재고 변경 함수(change_stock)를 SQLite 원장에서 실행해 거점 재고·상품 총재고·이력이 함께 바뀌는지 본다.
import pytest
from sqlalchemy import create_engine, text

from app.main import app
from common.core.config import get_settings
from services.inventory.api.inventory import get_inventory_service
from services.inventory.services.inventory_service import AdminInventoryService

BASE = "/api/v1/admin/inventory"
TOKEN = "test-admin-token"
HEADERS = {"X-Admin-Token": TOKEN}


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'inventory.db'}")
    with engine.begin() as c:
        for sql in [
            "CREATE TABLE warehouse (warehouse_id PRIMARY KEY, name, facility_type)",
            """INSERT INTO warehouse VALUES ('DC-1','중앙센터','중앙 물류센터'),('RC-1','지역센터','지역 물류센터'),
                   ('ST-1','강남점','오프라인 매장'),('HB-1','허브','허브')""",
            "CREATE TABLE products (product_id PRIMARY KEY, product_name)",
            "INSERT INTO products VALUES (1,'토너'),(2,'크림')",
            "CREATE TABLE product_stock (product_id PRIMARY KEY, quantity)",
            "INSERT INTO product_stock VALUES (1,10),(2,5)",
            "CREATE TABLE warehouse_stock (warehouse_id, product_id, quantity, PRIMARY KEY (warehouse_id, product_id))",
            "INSERT INTO warehouse_stock VALUES ('DC-1',1,6),('ST-1',1,4),('DC-1',2,5)",
            """CREATE TABLE stock_movements (movement_id INTEGER PRIMARY KEY, created_at DEFAULT CURRENT_TIMESTAMP,
                   warehouse_id, product_id, quantity, reason, order_id, transfer_id TEXT)""",
        ]:
            c.execute(text(sql))
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    get_settings.cache_clear()
    app.dependency_overrides[get_inventory_service] = lambda: AdminInventoryService(engine)
    yield engine
    app.dependency_overrides.pop(get_inventory_service, None)
    get_settings.cache_clear()


def state(engine):
    with engine.connect() as c:
        totals = dict(c.execute(text("SELECT product_id, quantity FROM product_stock")).all())
        stock = {(w, p): q for w, p, q in c.execute(text("SELECT * FROM warehouse_stock"))}
        moves = c.execute(text("SELECT warehouse_id, product_id, quantity, reason FROM stock_movements"
                               " ORDER BY movement_id")).all()
    return totals, stock, [tuple(m) for m in moves]


def consistent(engine):
    totals, stock, _ = state(engine)
    for pid, total in totals.items():
        assert total == sum(q for (_, p), q in stock.items() if p == pid)


def test_requires_admin_token(client, ledger):
    assert client.get(f"{BASE}/movements").status_code == 401
    body = {"warehouse_id": "DC-1", "items": [{"product_id": 1, "quantity": 1}]}
    assert client.post(f"{BASE}/receipts", json=body, headers={"X-Admin-Token": "x"}).status_code == 401
    assert state(ledger)[2] == []


def test_receipt_adds_to_center_total_and_history(client, ledger):
    body = {"warehouse_id": "RC-1", "items": [{"product_id": 1, "quantity": 3}, {"product_id": 2, "quantity": 2}]}
    response = client.post(f"{BASE}/receipts", json=body, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["data"] == {"reason": "입고", "changes": [
        {"warehouse_id": "RC-1", "product_id": 1, "quantity": 3, "stock": 3},
        {"warehouse_id": "RC-1", "product_id": 2, "quantity": 2, "stock": 2}]}
    totals, stock, moves = state(ledger)
    assert totals == {1: 13, 2: 7} and stock[("RC-1", 1)] == 3
    assert moves == [("RC-1", 1, 3, "입고"), ("RC-1", 2, 2, "입고")]
    consistent(ledger)


@pytest.mark.parametrize("warehouse, status", [("ST-1", 400), ("HB-1", 400), ("XX-9", 404)])
def test_receipt_only_to_existing_center(client, ledger, warehouse, status):
    body = {"warehouse_id": warehouse, "items": [{"product_id": 1, "quantity": 1}]}
    assert client.post(f"{BASE}/receipts", json=body, headers=HEADERS).status_code == status
    assert state(ledger)[2] == []


def test_adjustment_any_warehouse_up_and_down(client, ledger):
    body = {"warehouse_id": "ST-1", "items": [{"product_id": 1, "quantity": -3}, {"product_id": 2, "quantity": 4}]}
    response = client.post(f"{BASE}/adjustments", json=body, headers=HEADERS)
    assert response.status_code == 200
    totals, stock, moves = state(ledger)
    assert totals == {1: 7, 2: 9} and stock[("ST-1", 1)] == 1 and stock[("ST-1", 2)] == 4
    assert {m[3] for m in moves} == {"조정"}
    consistent(ledger)


def test_adjustment_below_zero_rolls_back_everything(client, ledger):
    before = state(ledger)
    body = {"warehouse_id": "ST-1", "items": [{"product_id": 2, "quantity": 1}, {"product_id": 1, "quantity": -5}]}
    response = client.post(f"{BASE}/adjustments", json=body, headers=HEADERS)
    assert response.status_code == 409
    assert state(ledger) == before


def test_transfer_center_to_store_keeps_total(client, ledger):
    body = {"from_warehouse_id": "DC-1", "to_warehouse_id": "ST-1", "items": [{"product_id": 2, "quantity": 2}]}
    response = client.post(f"{BASE}/transfers", json=body, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["data"]["changes"] == [
        {"warehouse_id": "DC-1", "product_id": 2, "quantity": -2, "stock": 3},
        {"warehouse_id": "ST-1", "product_id": 2, "quantity": 2, "stock": 2}]
    totals, stock, moves = state(ledger)
    assert totals == {1: 10, 2: 5}
    assert moves == [("DC-1", 2, -2, "이동"), ("ST-1", 2, 2, "이동")]
    history = client.get(f"{BASE}/movements", headers=HEADERS).json()["data"]
    by_warehouse = {row["warehouse_id"]: row for row in history}
    transfer_id = by_warehouse["DC-1"]["transfer_id"]
    assert len(transfer_id) == 32
    assert by_warehouse["ST-1"]["transfer_id"] == transfer_id
    consistent(ledger)


@pytest.mark.parametrize("body, status", [
    ({"from_warehouse_id": "ST-1", "to_warehouse_id": "DC-1"}, 400),   # 매장에서 보내기
    ({"from_warehouse_id": "DC-1", "to_warehouse_id": "DC-1"}, 422),   # 같은 거점
    ({"from_warehouse_id": "DC-1", "to_warehouse_id": "XX-9"}, 404),   # 없는 거점
])
def test_transfer_rules(client, ledger, body, status):
    body = {**body, "items": [{"product_id": 1, "quantity": 1}]}
    assert client.post(f"{BASE}/transfers", json=body, headers=HEADERS).status_code == status
    assert state(ledger)[2] == []


def test_transfer_more_than_center_holds_is_conflict(client, ledger):
    before = state(ledger)
    body = {"from_warehouse_id": "DC-1", "to_warehouse_id": "ST-1", "items": [{"product_id": 1, "quantity": 7}]}
    assert client.post(f"{BASE}/transfers", json=body, headers=HEADERS).status_code == 409
    assert state(ledger) == before


@pytest.mark.parametrize("path, body", [
    ("receipts", {"warehouse_id": "DC-1", "items": []}),
    ("receipts", {"warehouse_id": "DC-1", "items": [{"product_id": 1, "quantity": 0}]}),
    ("receipts", {"warehouse_id": "DC-1", "items": [{"product_id": 1, "quantity": 1_000_001}]}),
    ("adjustments", {"warehouse_id": "DC-1", "items": [{"product_id": 1, "quantity": 0}]}),
    ("adjustments", {"warehouse_id": "DC 1;", "items": [{"product_id": 1, "quantity": 1}]}),
])
def test_rejects_invalid_body(client, ledger, path, body):
    assert client.post(f"{BASE}/{path}", json=body, headers=HEADERS).status_code == 422


def test_unknown_product_receipt_is_rejected(client, ledger):
    body = {"warehouse_id": "DC-1", "items": [{"product_id": 9, "quantity": 1}]}
    assert client.post(f"{BASE}/receipts", json=body, headers=HEADERS).status_code == 400
    assert state(ledger)[2] == []


def test_movements_newest_first_with_filters(client, ledger):
    client.post(f"{BASE}/receipts", headers=HEADERS,
                json={"warehouse_id": "DC-1", "items": [{"product_id": 1, "quantity": 2}]})
    client.post(f"{BASE}/transfers", headers=HEADERS,
                json={"from_warehouse_id": "DC-1", "to_warehouse_id": "ST-1",
                      "items": [{"product_id": 1, "quantity": 1}]})
    rows = client.get(f"{BASE}/movements", headers=HEADERS).json()["data"]
    assert [(r["warehouse_id"], r["quantity"], r["reason"]) for r in rows] == [
        ("ST-1", 1, "이동"), ("DC-1", -1, "이동"), ("DC-1", 2, "입고")]
    assert rows[0]["warehouse_name"] == "강남점" and rows[0]["product_name"] == "토너"
    filtered = client.get(f"{BASE}/movements", headers=HEADERS,
                          params={"warehouse_id": "DC-1", "reason": "입고"}).json()["data"]
    assert [r["quantity"] for r in filtered] == [2]
    assert client.get(f"{BASE}/movements", headers=HEADERS, params={"limit": 1, "offset": 1}).json()["data"][0][
        "quantity"] == -1
    assert client.get(f"{BASE}/movements", headers=HEADERS, params={"reason": "삭제"}).status_code == 422
