# 주문 이벤트(shop_outbox)의 본문과 주문 트랜잭션을 SQLite에서 실제 SQL로 검사합니다.
import json
from datetime import datetime
from uuid import UUID

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.exc import IntegrityError

from services.order.repositories import order_event_repository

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
