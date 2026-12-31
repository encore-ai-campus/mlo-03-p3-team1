# 주문 이벤트(shop_outbox)의 본문과 주문 트랜잭션을 SQLite에서 실제 SQL로 검사합니다.
import json
from datetime import datetime
from uuid import UUID

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError, OperationalError

from common.core.exceptions import ConflictException
from common.member.repository import Members
from common.member.schemas import Address
from common.shipment import settings
from common.stock import ledger
from services.order.repositories import checkout_repository, order_event_repository
from services.order.schemas.user import Checkout

# Python 3.12부터 SQLite의 기본 시각 변환이 지원 중단 예정이다. MariaDB에서는 쓰지 않는다.
pytestmark = pytest.mark.filterwarnings("ignore:The default datetime adapter")


@pytest.fixture
def order_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'order.db'}")

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def adapt_lock_syntax(conn, cursor, statement, parameters, context, executemany):
        return statement.replace(" FOR UPDATE", ""), parameters

    with engine.begin() as c:
        for sql in (
            "CREATE TABLE products (product_id INTEGER PRIMARY KEY, sale_price)",
            "INSERT INTO products VALUES (97,15000),(98,5000)",
            "CREATE TABLE cart_items (user_id, product_id, quantity)",
            """CREATE TABLE orders (order_id INTEGER PRIMARY KEY, user_id, amount, recipient, postcode, street, detail,
                   stage DEFAULT 0)""",
            "CREATE TABLE order_items (user_id, order_id, product_id, quantity, unit_price)",
            "CREATE TABLE order_payments (user_id, order_id, method, approval_no, amount)",
            "CREATE TABLE user_privacy_events (event_id INTEGER PRIMARY KEY, user_id, event_name)",
            """CREATE TABLE shop_outbox (id PRIMARY KEY, aggregatetype, aggregateid, type, payload, created_at,
                   UNIQUE (aggregatetype, aggregateid, type))""",
        ):
            c.execute(text(sql))
    yield engine
    engine.dispose()


def outbox(engine):
    with engine.connect() as c:
        return [dict(row) for row in c.execute(text("SELECT * FROM shop_outbox ORDER BY rowid")).mappings()]


def test_event_has_agreed_fields_and_no_personal_data(order_db, monkeypatch):
    monkeypatch.setattr(order_event_repository, "utc_now", lambda: datetime(2026, 12, 31, 5, 30))
    with order_db.begin() as c:
        order_event_repository.record_placed(c, 55, 1, "DC-01", 30000, "카드", [(97, 2, 15000)])
    [row] = outbox(order_db)
    body = json.loads(row["payload"])
    assert (row["aggregatetype"], row["aggregateid"], row["type"]) == ("order", "55", "ORDER_PLACED")
    assert row["id"] == body["event_id"] and str(UUID(row["id"])) == row["id"]
    del body["event_id"]
    assert body == {
        "schema_version": 1, "event_type": "ORDER_PLACED", "event_time": "2026-12-31T05:30:00.000000+00:00",
        "order_id": 55, "user_id": 1, "warehouse_id": "DC-01", "amount": 30000, "payment_method": "카드",
        "items": [{"product_id": 97, "quantity": 2, "unit_price": 15000}],
    }
    assert "카드" in row["payload"]  # \uXXXX로 바뀌지 않는다


def test_same_order_cannot_be_recorded_twice(order_db):
    args = (55, 1, "DC-01", 30000, "카드", [(97, 2, 15000)])
    with order_db.begin() as c:
        order_event_repository.record_placed(c, *args)
    with pytest.raises(IntegrityError), order_db.begin() as c:
        order_event_repository.record_placed(c, *args)
    assert len(outbox(order_db)) == 1


@pytest.fixture
def place(order_db, monkeypatch):
    """실제 주문 SQL을 한 트랜잭션에서 실행한다. 재고 배정은 재고 원장 테스트에서 검사하므로 센터만 돌려준다.
    출고 작업 스위치가 꺼져 있어도 이벤트는 저장되어야 하므로 모든 주문을 꺼진 상태로 시험한다."""
    monkeypatch.setattr(ledger, "ship_order", lambda *args: "DC-01")
    monkeypatch.setattr(settings, "flow_enabled", lambda connection: False)

    def run(**values):
        address = Address(recipient="홍길동", zip="12345", street="서울", detail="")
        with order_db.begin() as c:
            member = Members(c)
            member.uid = 1
            checkout_repository.checkout(member, Checkout(user_id=1, revision=0, address=address, **values))
    return run


def count(engine, table):
    with engine.connect() as c:
        return c.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar()


DIRECT = {"amount": 30000, "direct": {"id": 97, "quantity": 2}}


def test_direct_order_records_one_event(order_db, place):
    place(**DIRECT, method="간편결제")
    [row] = outbox(order_db)
    body = json.loads(row["payload"])
    with order_db.connect() as c:
        order_id = c.execute(text("SELECT order_id FROM orders")).scalar()
    assert (body["order_id"], row["aggregateid"]) == (order_id, str(order_id))
    assert (body["user_id"], body["warehouse_id"], body["amount"], body["payment_method"]) == (1, "DC-01", 30000, "간편결제")


def test_cart_order_records_all_items_and_fee(order_db, place):
    with order_db.begin() as c:
        c.execute(text("INSERT INTO cart_items VALUES (1,97,1),(1,98,1)"))
    place(amount=23000)
    [row] = outbox(order_db)
    body = json.loads(row["payload"])
    assert body["amount"] == 23000  # 상품 20,000원 + 배송비 3,000원
    assert body["items"] == [{"product_id": 97, "quantity": 1, "unit_price": 15000},
                             {"product_id": 98, "quantity": 1, "unit_price": 5000}]


def test_rejected_order_records_nothing(order_db, place, monkeypatch):
    with pytest.raises(ConflictException):
        place(amount=1, direct={"id": 97, "quantity": 2})

    def no_stock(*args):
        raise ConflictException("재고가 부족해요")
    monkeypatch.setattr(ledger, "ship_order", no_stock)
    with pytest.raises(ConflictException):
        place(**DIRECT)
    assert count(order_db, "orders") == count(order_db, "shop_outbox") == 0


def test_event_failure_cancels_order(order_db, place):
    with order_db.begin() as c:
        c.execute(text("DROP TABLE shop_outbox"))
    with pytest.raises(OperationalError):
        place(**DIRECT)
    assert count(order_db, "orders") == count(order_db, "order_payments") == 0


def test_later_failure_removes_event(order_db, place, monkeypatch):
    def fail(self, name):
        assert self.run("SELECT COUNT(*) FROM shop_outbox").scalar() == 1  # 이벤트를 저장한 뒤에 실패한다
        raise RuntimeError
    monkeypatch.setattr(Members, "event", fail)
    with pytest.raises(RuntimeError):
        place(**DIRECT)
    assert count(order_db, "orders") == count(order_db, "shop_outbox") == 0


def test_event_has_no_address(order_db, place):
    place(**DIRECT)
    [row] = outbox(order_db)
    assert not any(value in row["payload"] for value in ("홍길동", "12345", "서울"))


@pytest.fixture
def shipment_on(order_db, place, monkeypatch):
    """운영처럼 출고 작업 스위치를 켠 상태. 출고 작업은 실제 코드로 만든다."""
    with order_db.begin() as c:
        for sql in (
            """CREATE TABLE shipments (shipment_id INTEGER PRIMARY KEY, order_id UNIQUE, warehouse_id, status,
                   status_changed_at, item_count, total_quantity, promised_ship_at, claimed_by, claimed_until, created_at)""",
            "CREATE TABLE shipment_items (shipment_id, line_no, product_id, lot_id, quantity)",
            """CREATE TABLE logistics_outbox (id PRIMARY KEY, aggregatetype, aggregateid, type, payload, created_at,
                   UNIQUE (aggregateid, type))""",
            "CREATE TABLE logistics_settings (setting_key PRIMARY KEY, setting_value, updated_at, updated_by)",
            "CREATE TABLE stock_movements (movement_id INTEGER PRIMARY KEY, warehouse_id, product_id, quantity, reason, order_id)",
            "CREATE TABLE stock_lot_movements (movement_id, product_id, lot_id, quantity)",
        ):
            c.execute(text(sql))
    monkeypatch.setattr(settings, "flow_enabled", lambda connection: True)
    monkeypatch.delenv("ORDER_LOT_TRACKING_ENABLED", raising=False)


SAVED = ("orders", "order_items", "order_payments", "shipments", "shipment_items", "logistics_outbox", "shop_outbox")


def test_order_with_shipment_records_one_event_in_each_outbox(order_db, place, shipment_on):
    place(**DIRECT)
    assert {table: count(order_db, table) for table in SAVED} == dict.fromkeys(SAVED, 1)
    with order_db.connect() as c:
        created = json.loads(c.execute(text("SELECT payload FROM logistics_outbox")).scalar())
    placed = json.loads(outbox(order_db)[0]["payload"])
    assert (created["event_type"], placed["event_type"]) == ("ORDER_CREATED", "ORDER_PLACED")
    assert (created["order_id"], created["warehouse_id"]) == (placed["order_id"], placed["warehouse_id"])


@pytest.mark.parametrize("broken", ["shop_outbox", "logistics_outbox"])
def test_either_outbox_failure_cancels_order_and_shipment(order_db, place, shipment_on, broken):
    with order_db.begin() as c:
        c.execute(text(f"DROP TABLE {broken}"))
    with pytest.raises(OperationalError):
        place(**DIRECT)
    assert all(count(order_db, table) == 0 for table in SAVED if table != broken)


def test_lot_mismatch_cancels_order_and_both_events(order_db, place, shipment_on, monkeypatch):
    monkeypatch.setenv("ORDER_LOT_TRACKING_ENABLED", "true")  # LOT 추적을 켰는데 배정 이력이 없는 주문
    with pytest.raises(ConflictException):
        place(**DIRECT)
    assert all(count(order_db, table) == 0 for table in SAVED)
