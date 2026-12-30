from uuid import uuid4

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError

from app.main import app
from common.core.config import get_settings
from common.core.exceptions import ConflictException
from common.database.dependencies import get_db_engine
from common.stock.ledger import restore_order, ship_order

URL = "/api/v1/admin/inventory/lot-operations"
HEADERS = {"X-Admin-Token": "lot-test-token"}


@pytest.fixture
def lot_db(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'lot.db'}")

    @event.listens_for(engine, "begin")
    def explicit_transaction(conn):
        conn.exec_driver_sql("BEGIN")

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def adapt_lock_syntax(conn, cursor, statement, parameters, context, executemany):
        return statement.replace(" FOR UPDATE", ""), parameters

    with engine.begin() as conn:
        for sql in (
            "CREATE TABLE warehouse (warehouse_id PRIMARY KEY, facility_type, region_id, latitude, longitude)",
            """INSERT INTO warehouse VALUES ('DC-1','중앙 물류센터',1,37.5662,126.9777),
               ('RC-1','지역 물류센터',1,37.7149,126.6886),('ST-1','오프라인 매장',1,37.5000,127.0000)""",
            "CREATE TABLE product_stock (product_id PRIMARY KEY, quantity)",
            "INSERT INTO product_stock VALUES (1,12)",
            "CREATE TABLE warehouse_stock (warehouse_id, product_id, quantity, PRIMARY KEY (warehouse_id,product_id))",
            "INSERT INTO warehouse_stock VALUES ('DC-1',1,10),('ST-1',1,2)",
            """CREATE TABLE stock_movements (movement_id INTEGER PRIMARY KEY, warehouse_id, product_id, quantity,
               reason, order_id, transfer_id)""",
            """CREATE TABLE inventory_lots (lot_id INTEGER PRIMARY KEY, product_id, lot_code, received_on,
               expires_on, date_status)""",
            """INSERT INTO inventory_lots VALUES
               (10,1,'OLD','2026-01-01','2099-01-01','GENERATED'),
               (20,1,'NEW','2026-02-01','2098-01-01','GENERATED')""",
            """CREATE TABLE warehouse_lot_stock (warehouse_id, product_id, lot_id, quantity,
               PRIMARY KEY (warehouse_id,product_id,lot_id))""",
            "INSERT INTO warehouse_lot_stock VALUES ('DC-1',1,20,7),('DC-1',1,10,3),('ST-1',1,20,2)",
            "CREATE TABLE stock_lot_movements (movement_id,product_id,lot_id,quantity,PRIMARY KEY(movement_id,lot_id))",
            """CREATE TABLE inventory_admin_operations (request_id PRIMARY KEY, request_json NOT NULL,
               result_json)""",
        ):
            conn.execute(text(sql))
    monkeypatch.setenv("ADMIN_API_TOKEN", HEADERS["X-Admin-Token"])
    get_settings.cache_clear()
    app.dependency_overrides[get_db_engine] = lambda: engine
    yield engine
    app.dependency_overrides.pop(get_db_engine, None)
    get_settings.cache_clear()
    engine.dispose()


def payload(action, **changes):
    return {"request_id": str(uuid4()), "action": action, "warehouse_id": "DC-1",
            "product_id": 1, "quantity": 4, **changes}


def get_rows(engine, sql):
    with engine.connect() as conn:
        return [tuple(row) for row in conn.execute(text(sql))]


def test_transfer_preserves_lots_and_retries_once(client, lot_db):
    body = payload("transfer", to_warehouse_id="ST-1")
    response = client.post(URL, json=body, headers=HEADERS)
    assert response.status_code == 200
    changes = response.json()["data"]["changes"]
    assert [(c["stock"], c["lots"]) for c in changes] == [(6, {"10": -3, "20": -1}), (6, {"10": 3, "20": 1})]
    assert client.post(URL, json=body, headers=HEADERS).json() == response.json()
    assert client.post(URL, json={**body, "quantity": 2}, headers=HEADERS).status_code == 409
    assert get_rows(lot_db, "SELECT quantity FROM product_stock") == [(12,)]
    assert get_rows(lot_db, "SELECT DISTINCT transfer_id FROM stock_movements") == [(body["request_id"].replace("-", ""),)]
    assert get_rows(lot_db, "SELECT COUNT(*) FROM stock_lot_movements") == [(4,)]


def test_central_receipt_and_issue(client, lot_db):
    body = payload("receipt", quantity=2)
    assert client.post(URL, json=body).status_code == 401
    assert client.post(URL, json={**body, "warehouse_id": "RC-1"}, headers=HEADERS).status_code == 400
    receipt = client.post(URL, json=body, headers=HEADERS)
    assert receipt.status_code == 200
    assert receipt.json()["data"]["changes"][0]["lots"] == {"21": 2}
    issue = client.post(URL, json=payload("issue", quantity=3), headers=HEADERS)
    assert issue.status_code == 200
    assert issue.json()["data"]["changes"][0]["lots"] == {"10": -3}
    assert get_rows(lot_db, "SELECT quantity FROM product_stock") == [(11,)]


def test_insufficient_stock_and_ledger_drift_roll_back(client, lot_db):
    assert client.post(URL, json=payload("issue", quantity=11), headers=HEADERS).status_code == 409
    with lot_db.begin() as conn:
        conn.execute(text("UPDATE warehouse_stock SET quantity=11 WHERE warehouse_id='DC-1'"))
    assert client.post(URL, json=payload("receipt"), headers=HEADERS).status_code == 409
    assert get_rows(lot_db, "SELECT COUNT(*) FROM stock_movements") == [(0,)]
    assert get_rows(lot_db, "SELECT COUNT(*) FROM inventory_admin_operations") == [(0,)]


def test_lot_history_failure_rolls_back_aggregate_and_quantity(client, lot_db):
    with lot_db.begin() as conn:
        conn.execute(text("""CREATE TRIGGER fail_lot_history BEFORE INSERT ON stock_lot_movements
                          BEGIN SELECT RAISE(ABORT, 'test failure'); END"""))
    with pytest.raises(IntegrityError, match="test failure"):
        client.post(URL, json=payload("receipt", quantity=2), headers=HEADERS)
    assert get_rows(lot_db, "SELECT quantity FROM product_stock") == [(12,)]
    assert get_rows(lot_db, "SELECT quantity FROM warehouse_stock WHERE warehouse_id='DC-1'") == [(10,)]
    assert get_rows(lot_db, "SELECT COUNT(*) FROM inventory_lots") == [(2,)]
    assert get_rows(lot_db, "SELECT COUNT(*) FROM stock_movements") == [(0,)]
    assert get_rows(lot_db, "SELECT COUNT(*) FROM inventory_admin_operations") == [(0,)]


def test_order_lot_checkout_and_restore_use_same_allocations(lot_db, monkeypatch):
    monkeypatch.setenv("ORDER_LOT_TRACKING_ENABLED", "true")
    with lot_db.begin() as conn:
        assert ship_order(conn, 48, {1: 4}, "06000") == "DC-1"
    assert get_rows(lot_db, "SELECT lot_id, quantity FROM stock_lot_movements ORDER BY lot_id") == [
        (20, -4)]
    with lot_db.begin() as conn:
        restore_order(conn, 48, "취소 복구")
        restore_order(conn, 48, "취소 복구")
    assert get_rows(lot_db, "SELECT quantity FROM product_stock") == [(12,)]
    assert get_rows(lot_db, """
        SELECT lot_id, quantity FROM warehouse_lot_stock WHERE warehouse_id='DC-1' ORDER BY lot_id
    """) == [(10, 3), (20, 7)]
    assert get_rows(lot_db, "SELECT COUNT(*) FROM stock_lot_movements") == [(2,)]


def test_order_legacy_return_preserves_unknown_lot(lot_db, monkeypatch):
    monkeypatch.setenv("ORDER_LOT_TRACKING_ENABLED", "true")
    with lot_db.begin() as conn:
        conn.execute(text("""
            INSERT INTO stock_movements (warehouse_id, product_id, quantity, reason, order_id)
            VALUES ('DC-1', 1, -2, '주문 출고', 90)
        """))
        restore_order(conn, 90, "반품 복구")
    assert get_rows(lot_db, """
        SELECT l.lot_code, l.date_status, m.quantity FROM stock_lot_movements m
        JOIN inventory_lots l ON l.lot_id=m.lot_id
    """) == [("RETURN-90-DC-1", "UNKNOWN", 2)]


def test_order_lot_mismatch_leaves_stock_and_history_unchanged(lot_db, monkeypatch):
    monkeypatch.setenv("ORDER_LOT_TRACKING_ENABLED", "true")
    with lot_db.begin() as conn:
        conn.execute(text("UPDATE warehouse_stock SET quantity=11 WHERE warehouse_id='DC-1'"))
    with pytest.raises(ConflictException):
        with lot_db.begin() as conn:
            ship_order(conn, 49, {1: 4}, "06000")
    assert get_rows(lot_db, "SELECT quantity FROM product_stock") == [(12,)]
    assert get_rows(lot_db, "SELECT COUNT(*) FROM stock_movements") == [(0,)]
    assert get_rows(lot_db, "SELECT COUNT(*) FROM stock_lot_movements") == [(0,)]
