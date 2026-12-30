# 자동 작업자의 시간·인원 규칙을 SQLite에서 시각을 바꿔 가며 검사합니다. 잠금과 두 프로세스 실행은 MariaDB에서 확인합니다.
import json
from collections import Counter
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from common.shipment import settings, workflow
from services.inventory import shipment_worker

pytestmark = pytest.mark.filterwarnings("ignore:The default datetime adapter")
START = datetime(2026, 12, 30, 3, 0, 0, 1)


@pytest.fixture
def clock(monkeypatch):
    now = {"value": START}
    monkeypatch.setattr(workflow, "utc_now", lambda: now["value"])

    def move(minutes):
        now["value"] = START + timedelta(minutes=minutes)
    return move


def orders(engine, count, warehouse_id="DC-1", first=100, need=None):
    with engine.begin() as c:
        for order_id in range(first, first + count):
            c.execute(text("INSERT INTO orders VALUES (:oid,0)"), {"oid": order_id})
            workflow.create(c, order_id, warehouse_id, need or {906: 1})


def rows(engine, sql):
    with engine.connect() as c:
        return [tuple(row) for row in c.execute(text(sql))]


def statuses(engine):
    return Counter(status for (status,) in rows(engine, "SELECT status FROM shipments"))


def run(engine, clock, until, start=0, step=0.25):
    """start분부터 until분까지 step분마다 한 번씩 실행한다."""
    minute = start
    while minute <= until:
        clock(minute)
        shipment_worker.tick(engine)
        minute += step


def test_one_order_follows_default_times_to_delivery(shipment_db, clock):
    orders(shipment_db, 1)
    run(shipment_db, clock, 85)
    history = rows(shipment_db, "SELECT type, payload FROM logistics_outbox ORDER BY created_at, rowid")
    minutes = {kind: (datetime.fromisoformat(json.loads(body)["event_time"]).replace(tzinfo=None) - START).total_seconds() / 60
               for kind, body in history}
    assert minutes == {"ORDER_CREATED": 0, "PICKING_STARTED": 10, "PICKING_COMPLETED": 14, "PACKING_STARTED": 14,
                       "PACKING_COMPLETED": 17, "SHIPPING_COMPLETED": 19, "DELIVERY_COMPLETED": 79}
    assert [kind for kind, _ in history] == list(minutes)
    assert rows(shipment_db, "SELECT stage FROM orders WHERE order_id=100") == [(3,)]


def test_picking_time_grows_with_kinds_of_products(shipment_db, clock):
    orders(shipment_db, 1, need={906: 5, 12: 1})
    run(shipment_db, clock, 14.75)
    assert statuses(shipment_db) == {"PICKING": 1}
    run(shipment_db, clock, 15, start=15)
    assert statuses(shipment_db) == {"PACKING": 1}


@pytest.mark.parametrize("center, picking, packing, shipped_per_hour", [("DC-1", 4, 3, 60), ("MFC-1", 2, 2, 30)])
def test_crew_size_limits_work_in_progress(shipment_db, clock, center, picking, packing, shipped_per_hour):
    orders(shipment_db, 120, center)
    most = Counter()
    for half in range(20, 200):   # 10분부터 100분 전까지
        clock(half / 2)
        shipment_worker.tick(shipment_db)
        for status, count in statuses(shipment_db).items():
            most[status] = max(most[status], count)
    assert (most["PICKING"], most["PACKING"]) == (picking, packing)
    since = START + timedelta(minutes=40)   # 준비가 끝난 뒤 한 시간
    shipped = sum(datetime.fromisoformat(at) >= since for (at,) in rows(
        shipment_db, "SELECT created_at FROM logistics_outbox WHERE type='SHIPPING_COMPLETED'"))
    assert shipped_per_hour * 0.95 <= shipped <= shipped_per_hour * 1.05


def test_centers_do_not_share_workers_and_oldest_goes_first(shipment_db, clock):
    orders(shipment_db, 3, "MFC-1", first=100)
    orders(shipment_db, 1, "DC-1", first=200)
    clock(10)
    shipment_worker.tick(shipment_db)
    assert rows(shipment_db, "SELECT order_id FROM shipments WHERE status='PICKING' ORDER BY 1") == [(100,), (101,), (200,)]


def test_zero_workers_stop_only_that_task(shipment_db, clock):
    with shipment_db.begin() as c:
        c.execute(text("INSERT INTO warehouse_workforce VALUES ('DC-1','PACKING',0)"))
    orders(shipment_db, 1)
    run(shipment_db, clock, 60)
    assert statuses(shipment_db) == {"PICKED": 1}


def test_worker_numbers_are_unique_and_kept_until_task_ends(shipment_db, clock):
    orders(shipment_db, 6)
    run(shipment_db, clock, 40)
    log = [json.loads(body) for (body,) in rows(shipment_db, "SELECT payload FROM logistics_outbox ORDER BY rowid")]
    by_kind = {}
    for row in log:
        by_kind.setdefault(row["event_type"], {})[row["shipment_id"]] = row
    started, done = by_kind["PICKING_STARTED"], by_kind["PICKING_COMPLETED"]
    assert {started[i]["worker_id"] for i in (1, 2, 3, 4)} == {f"AUTO-DC-1-0{n}" for n in (1, 2, 3, 4)}
    assert all(started[i]["worker_id"] == done[i]["worker_id"] for i in started)
    assert {row["worker_id"] for row in by_kind["PACKING_STARTED"].values()} <= {f"AUTO-DC-1-0{n}" for n in (5, 6, 7)}
    assert {row["worker_id"] for row in by_kind["SHIPPING_COMPLETED"].values()} <= {"AUTO-DC-1-08", "AUTO-DC-1-09"}
    assert (started[1]["available_workers"], by_kind["PACKING_STARTED"][1]["available_workers"]) == (4, 3)


def test_claimed_shipment_is_left_to_admin_without_using_auto_workers(shipment_db, clock):
    orders(shipment_db, 6)
    clock(10)
    with shipment_db.begin() as c:
        claimed = workflow.claim(c, "DC-1", 3)
        workflow.advance(c, claimed, "PICKING_STARTED", "ADMIN-3", admin_id=3)
    shipment_worker.tick(shipment_db)
    assert statuses(shipment_db) == {"PICKING": 5, "REQUESTED": 1}
    run(shipment_db, clock, 16, start=12.25)   # 화면을 닫아 2분이 지나면 자동 작업자가 끝낸다
    assert rows(shipment_db, f"SELECT status FROM shipments WHERE shipment_id={claimed}") != [("PICKING",)]


def test_work_continues_after_long_stop(shipment_db, clock):
    orders(shipment_db, 2)
    run(shipment_db, clock, 11)
    run(shipment_db, clock, 700, start=600, step=1)   # 약 10시간 멈췄다가 다시 시작
    assert statuses(shipment_db) == {"DELIVERED": 2}
    assert rows(shipment_db, "SELECT COUNT(*) FROM logistics_outbox") == [(14,)]


def test_one_failing_shipment_does_not_block_others(shipment_db, clock, monkeypatch):
    with shipment_db.begin() as c:
        c.execute(text("INSERT INTO warehouse_workforce VALUES ('DC-1','PICKING',1)"))
    orders(shipment_db, 2)
    real = workflow.advance

    def fail_first(connection, shipment_id, *args, **values):
        if shipment_id == 1:
            raise RuntimeError("깨진 작업")
        return real(connection, shipment_id, *args, **values)
    monkeypatch.setattr(workflow, "advance", fail_first)
    clock(10)
    shipment_worker.tick(shipment_db)
    assert rows(shipment_db, "SELECT shipment_id FROM shipments WHERE status='PICKING'") == [(2,)]


@pytest.mark.parametrize("code, stops", [(1213, False), (1205, False), (2013, True), (2003, True)])
def test_lock_errors_are_retried_later_but_lost_database_stops_tick(shipment_db, clock, monkeypatch, code, stops):
    orders(shipment_db, 1)
    clock(10)

    def fail(*args, **values):
        raise OperationalError("UPDATE", {}, Exception(code, "x"))
    monkeypatch.setattr(workflow, "advance", fail)
    if stops:
        with pytest.raises(OperationalError):
            shipment_worker.tick(shipment_db)
    else:
        shipment_worker.tick(shipment_db)


def test_worker_state_is_recorded_and_expires(shipment_db, clock):
    with shipment_db.begin() as c:
        assert settings.worker_alive(c, workflow.utc_now()) is False
        settings.mark_worker(c, workflow.utc_now())
        assert settings.worker_alive(c, workflow.utc_now()) is True
        assert settings.worker_alive(c, workflow.utc_now() + timedelta(seconds=61)) is False


def test_wrong_time_settings_fall_back_to_defaults(shipment_db):
    with shipment_db.begin() as c:
        settings.save(c, "shipment_pick_wait_minutes", "abc", 3)
        settings.save(c, "shipment_pack_minutes", "-1", 3)
        settings.save(c, "shipment_delivery_minutes", "5", 3)
        assert settings.minutes(c) == {"wait": 10, "pick": 3, "pick_item": 1, "pack": 3, "ship": 2, "delivery": 5}
