# 출고 작업의 생성, 상태 변경, 취소와 이벤트 저장을 SQLite에서 실제 SQL로 검사합니다.
# 잠금과 동시 요청은 SQLite로 검사할 수 없어 MariaDB에서 따로 확인합니다.
import json
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from common.core.exceptions import ConflictException, NotFoundException
from common.shipment import settings, workflow

# Python 3.12부터 SQLite의 기본 시각 변환이 지원 중단 예정이다. MariaDB에서는 쓰지 않는다.
pytestmark = pytest.mark.filterwarnings("ignore:The default datetime adapter")

STEPS = ["PICKING_STARTED", "PICKING_COMPLETED", "PACKING_STARTED", "PACKING_COMPLETED",
         "SHIPPING_COMPLETED", "DELIVERY_COMPLETED"]


@pytest.fixture
def db(shipment_db):
    return shipment_db


def rows(engine, sql):
    with engine.connect() as c:
        return [tuple(row) for row in c.execute(text(sql))]


def events(engine):
    return [json.loads(payload) for (payload,) in rows(engine, "SELECT payload FROM logistics_outbox ORDER BY rowid")]


def create(engine, order_id=7, need=None):
    with engine.begin() as c:
        return workflow.create(c, order_id, "DC-1", need or {906: 5, 12: 1})


def advance(engine, shipment_id, event_type, **values):
    with engine.begin() as c:
        return workflow.advance(c, shipment_id, event_type, worker_id="AUTO-DC-1-01", **values)


def run_until(engine, shipment_id, last):
    for step in STEPS[:STEPS.index(last) + 1]:
        advance(engine, shipment_id, step)


def test_create_saves_shipment_items_and_first_event(db):
    shipment_id = create(db)
    assert rows(db, "SELECT order_id, warehouse_id, status, item_count, total_quantity FROM shipments") == [
        (7, "DC-1", "REQUESTED", 2, 6)]
    assert rows(db, "SELECT product_id, lot_id, quantity FROM shipment_items ORDER BY line_no") == [
        (12, None, 1), (906, None, 5)]
    [first] = events(db)
    assert first["event_type"] == "ORDER_CREATED"
    assert (first["order_id"], first["shipment_id"], first["warehouse_id"]) == (7, shipment_id, "DC-1")
    assert (first["schema_version"], first["item_count"], first["total_quantity"]) == (1, 2, 6)
    assert first["lots"] == []


def allocate(engine, *lots, order_id=7):
    """재고 코드가 남기는 주문 출고 이력과 LOT 배정을 넣는다. lots는 (상품, LOT, 수량)이다."""
    with engine.begin() as c:
        for product_id, lot_id, quantity in lots:
            movement_id = c.execute(text("""INSERT INTO stock_movements(warehouse_id, product_id, quantity, reason, order_id)
                VALUES ('DC-1', :pid, :qty, '주문 출고', :oid)"""),
                {"pid": product_id, "qty": -quantity, "oid": order_id}).lastrowid
            c.execute(text("INSERT INTO stock_lot_movements VALUES (:mid, :pid, :lot, :qty)"),
                      {"mid": movement_id, "pid": product_id, "lot": lot_id, "qty": -quantity})


def test_create_splits_lines_by_lot_that_stock_code_allocated(db):
    allocate(db, (906, 4377, 2), (906, 4012, 3), (12, 31, 1))
    allocate(db, (906, 4012, 9), order_id=8)
    create(db)
    assert rows(db, "SELECT product_id, lot_id, quantity FROM shipment_items ORDER BY line_no") == [
        (12, 31, 1), (906, 4012, 3), (906, 4377, 2)]
    assert events(db)[0]["lots"] == [{"product_id": 12, "lot_id": 31, "quantity": 1},
                                     {"product_id": 906, "lot_id": 4012, "quantity": 3},
                                     {"product_id": 906, "lot_id": 4377, "quantity": 2}]


@pytest.mark.parametrize("tracking, lots, code", [
    ("true", [], "SHIPMENT_LOT_MISSING"),                                         # 추적 중인데 배정이 하나도 없음
    ("false", [(906, 4012, 5)], "SHIPMENT_LOT_MISSING"),                          # 한 상품만 배정이 빠짐
    ("true", [(906, 4012, 3), (12, 31, 1)], "SHIPMENT_LOT_MISMATCH"),             # 일부 수량만 배정
    ("true", [(906, 4012, 6), (12, 31, 1)], "SHIPMENT_LOT_MISMATCH"),             # 주문보다 많이 배정
    ("true", [(906, 4012, 5), (12, 31, 1), (77, 9, 1)], "SHIPMENT_LOT_MISMATCH"), # 주문에 없는 상품
])
def test_create_stops_when_lot_allocation_differs_from_order(db, monkeypatch, tracking, lots, code):
    monkeypatch.setenv("ORDER_LOT_TRACKING_ENABLED", tracking)
    allocate(db, *lots)
    with pytest.raises(ConflictException) as error:
        create(db)
    assert error.value.code == code
    assert rows(db, "SELECT COUNT(*) FROM shipments") == [(0,)] and events(db) == []


def test_create_without_lot_history_is_allowed_only_when_tracking_is_off(db, monkeypatch):
    monkeypatch.setenv("ORDER_LOT_TRACKING_ENABLED", "false")
    create(db)
    assert rows(db, "SELECT SUM(quantity), COUNT(lot_id) FROM shipment_items") == [(6, 0)]


def test_create_rolls_back_when_saved_items_differ_from_total(db):
    with db.begin() as c:
        c.execute(text("""CREATE TRIGGER lose_item AFTER INSERT ON shipment_items WHEN NEW.product_id=12
                          BEGIN DELETE FROM shipment_items WHERE product_id=12; END"""))
    with pytest.raises(ConflictException) as error:
        create(db)
    assert error.value.code == "SHIPMENT_QUANTITY_MISMATCH"
    assert rows(db, "SELECT COUNT(*) FROM shipments") == [(0,)] and events(db) == []


@pytest.mark.parametrize("saved, hours", [(None, 24), ("6", 6), ("잘못된 값", 24), ("0", 24)])
def test_promised_time_uses_setting_or_default(db, saved, hours):
    if saved is not None:
        with db.begin() as c:
            settings.save(c, settings.PROMISED_HOURS, saved, admin_id=1)
    create(db)
    [event_body] = events(db)
    gap = datetime.fromisoformat(event_body["promised_ship_at"]) - datetime.fromisoformat(event_body["event_time"])
    assert gap == timedelta(hours=hours)
    assert datetime.fromisoformat(event_body["event_time"]).utcoffset() == timedelta(0)


def test_full_flow_moves_customer_stage_and_records_seven_events(db):
    shipment_id = create(db)
    seen = []
    for step in STEPS:
        assert advance(db, shipment_id, step) is True
        seen.append((rows(db, "SELECT status FROM shipments")[0][0],
                     rows(db, "SELECT stage FROM orders WHERE order_id=7")[0][0]))
    assert seen == [("PICKING", 1), ("PICKED", 1), ("PACKING", 1), ("PACKED", 1), ("SHIPPED", 2), ("DELIVERED", 3)]
    recorded = events(db)
    assert [e["event_type"] for e in recorded] == ["ORDER_CREATED", *STEPS]
    assert len({e["event_id"] for e in recorded}) == 7
    assert recorded[1]["worker_id"] == "AUTO-DC-1-01"
    assert rows(db, "SELECT DISTINCT aggregatetype, aggregateid FROM logistics_outbox") == [
        ("shipment", str(shipment_id))]


def test_only_created_and_picking_completed_events_carry_lots(db):
    shipment_id = create(db)
    run_until(db, shipment_id, "DELIVERY_COMPLETED")
    assert {e["event_type"] for e in events(db) if "lots" in e} == {"ORDER_CREATED", "PICKING_COMPLETED"}


def test_repeated_step_changes_nothing(db):
    shipment_id = create(db)
    run_until(db, shipment_id, "PICKING_COMPLETED")
    assert advance(db, shipment_id, "PICKING_STARTED") is False
    assert advance(db, shipment_id, "PICKING_COMPLETED") is False
    assert rows(db, "SELECT status FROM shipments") == [("PICKED",)]
    assert len(events(db)) == 3


def test_step_cannot_be_skipped(db):
    shipment_id = create(db)
    with pytest.raises(ConflictException) as error:
        advance(db, shipment_id, "PACKING_STARTED")
    assert error.value.code == "SHIPMENT_STEP_INVALID"
    assert rows(db, "SELECT status FROM shipments") == [("REQUESTED",)] and len(events(db)) == 1


def test_unknown_shipment_and_unknown_step_are_rejected(db):
    with pytest.raises(NotFoundException):
        advance(db, 999, "PICKING_STARTED")
    shipment_id = create(db)
    for name in ("ORDER_CANCELED", "ORDER_CREATED", "없는 작업"):
        with pytest.raises(ConflictException):
            advance(db, shipment_id, name)


def test_cancel_stops_later_steps_and_is_recorded_once(db):
    shipment_id = create(db)
    with db.begin() as c:
        assert workflow.cancel(c, 7) is True
        assert workflow.cancel(c, 7) is False
    assert rows(db, "SELECT status FROM shipments") == [("CANCELED",)]
    with pytest.raises(ConflictException) as error:
        advance(db, shipment_id, "PICKING_STARTED")
    assert error.value.code == "SHIPMENT_CANCELED"
    assert [e["event_type"] for e in events(db)].count("ORDER_CANCELED") == 1


def test_cancel_ignores_orders_without_shipment(db):
    with db.begin() as c:
        assert workflow.cancel(c, 8) is False
    assert events(db) == []


@pytest.mark.parametrize("last", STEPS)
def test_cancel_is_rejected_once_picking_started(db, last):
    shipment_id = create(db)
    run_until(db, shipment_id, last)
    before = rows(db, "SELECT status FROM shipments")
    with db.begin() as c, pytest.raises(ConflictException) as error:
        workflow.cancel(c, 7)
    assert error.value.code == "SHIPMENT_STARTED" and "1:1 문의" in error.value.message
    assert rows(db, "SELECT status FROM shipments") == before


def test_work_continues_after_order_was_deleted_by_withdrawal(db):
    shipment_id = create(db)
    with db.begin() as c:
        c.execute(text("DELETE FROM orders WHERE order_id=7"))
    run_until(db, shipment_id, "DELIVERY_COMPLETED")
    assert rows(db, "SELECT status FROM shipments") == [("DELIVERED",)]


def test_failed_event_rolls_back_status_and_stage(db):
    shipment_id = create(db)
    with db.begin() as c:
        c.execute(text("""CREATE TRIGGER fail_event BEFORE INSERT ON logistics_outbox
                          BEGIN SELECT RAISE(ABORT, 'test failure'); END"""))
    with pytest.raises(Exception, match="test failure"):
        advance(db, shipment_id, "PICKING_STARTED")
    assert rows(db, "SELECT status FROM shipments") == [("REQUESTED",)]
    assert rows(db, "SELECT stage FROM orders WHERE order_id=7") == [(0,)]


def test_events_have_no_personal_data(db):
    create(db)
    assert set(events(db)[0]) == {
        "schema_version", "event_id", "event_type", "event_time", "order_id", "shipment_id", "warehouse_id",
        "worker_id", "item_count", "total_quantity", "available_workers", "promised_ship_at", "lots"}


@pytest.mark.parametrize("saved, enabled", [(None, False), ("true", True), ("false", False), ("켜짐", False)])
def test_flow_switch_is_off_unless_saved_as_true(db, saved, enabled):
    with db.begin() as c:
        if saved is not None:
            settings.save(c, settings.FLOW_ENABLED, saved, admin_id=3)
        assert settings.flow_enabled(c) is enabled


def test_switch_can_be_changed_again_and_keeps_who_changed_it(db):
    with db.begin() as c:
        settings.save(c, settings.FLOW_ENABLED, "true", admin_id=3)
        settings.save(c, settings.FLOW_ENABLED, "false", admin_id=4)
        assert settings.flow_enabled(c) is False
    assert rows(db, "SELECT setting_value, updated_by FROM logistics_settings") == [("false", 4)]


def claim(engine, admin_id=3, warehouse_id="DC-1"):
    with engine.begin() as c:
        return workflow.claim(c, warehouse_id, admin_id)


def at(monkeypatch, minutes):
    """만든 시각부터 minutes분이 지난 것으로 본다."""
    monkeypatch.setattr(workflow, "utc_now", lambda: START + timedelta(minutes=minutes))


START = datetime(2026, 12, 30, 3, 0, 0, 1)


def test_claim_waits_until_customer_cancel_time_is_over(db, monkeypatch):
    at(monkeypatch, 0)
    shipment_id = create(db)
    at(monkeypatch, 9)
    assert claim(db) is None
    at(monkeypatch, 10)
    assert claim(db) == shipment_id


def test_claimed_shipment_is_handled_only_by_that_admin(db, monkeypatch):
    at(monkeypatch, 0)
    shipment_id = create(db)
    at(monkeypatch, 10)
    assert claim(db, admin_id=3) == shipment_id
    assert claim(db, admin_id=4) is None
    for values in ({}, {"admin_id": 4}):
        with pytest.raises(ConflictException) as error:
            advance(db, shipment_id, "PICKING_STARTED", **values)
        assert error.value.code == ("SHIPMENT_NOT_CLAIMED" if values else "SHIPMENT_CLAIMED")
    assert advance(db, shipment_id, "PICKING_STARTED", admin_id=3) is True


def test_claim_is_extended_by_work_and_by_claiming_again(db, monkeypatch):
    at(monkeypatch, 0)
    shipment_id = create(db)
    at(monkeypatch, 10)
    claim(db)
    at(monkeypatch, 11)
    advance(db, shipment_id, "PICKING_STARTED", admin_id=3)      # 13분까지
    at(monkeypatch, 12.5)
    assert claim(db) == shipment_id                              # 14.5분까지
    at(monkeypatch, 14)
    assert advance(db, shipment_id, "PICKING_COMPLETED", admin_id=3) is True


def test_expired_claim_goes_back_to_auto_worker(db, monkeypatch):
    at(monkeypatch, 0)
    shipment_id = create(db)
    at(monkeypatch, 10)
    claim(db)
    advance(db, shipment_id, "PICKING_STARTED", admin_id=3)
    at(monkeypatch, 12.1)
    with pytest.raises(ConflictException) as error:
        advance(db, shipment_id, "PICKING_COMPLETED", admin_id=3)
    assert error.value.code == "SHIPMENT_NOT_CLAIMED"
    assert advance(db, shipment_id, "PICKING_COMPLETED") is True


def test_repeated_admin_request_succeeds_even_after_claim_ended(db, monkeypatch):
    at(monkeypatch, 0)
    shipment_id = create(db)
    at(monkeypatch, 10)
    claim(db)
    for step in STEPS[:5]:
        assert advance(db, shipment_id, step, admin_id=3) is True
    assert rows(db, "SELECT status, claimed_by, claimed_until FROM shipments") == [("SHIPPED", None, None)]
    assert advance(db, shipment_id, "SHIPPING_COMPLETED", admin_id=3) is False


def test_customer_can_cancel_claimed_shipment_before_picking(db, monkeypatch):
    at(monkeypatch, 0)
    shipment_id = create(db)
    at(monkeypatch, 10)
    claim(db)
    with db.begin() as c:
        assert workflow.cancel(c, 7) is True
    with pytest.raises(ConflictException) as error:
        advance(db, shipment_id, "PICKING_STARTED", admin_id=3)
    assert error.value.code == "SHIPMENT_CANCELED"
    assert claim(db) is None
