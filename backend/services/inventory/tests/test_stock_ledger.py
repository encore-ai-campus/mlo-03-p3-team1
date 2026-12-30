# 재고 원장(거점 재고)과 상품 총재고, 이동 이력을 함께 바꾸는 공통 함수와 재배분 계획을 검사합니다.
import math
import re
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, text

from common.core.exceptions import ConflictException, InvalidRequestException
from common.stock.ledger import (
    REASONS, _change_order_stock, change_stock, pick_center, region_of, restore_order, ship_order,
)
from scripts.rebalance_stock import CENTERS, MISMATCH, capacity, plan

SQL = Path(__file__).resolve().parents[3] / "sql/modules/stock_movement.sql"


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'ledger.db'}")
    with engine.begin() as c:
        for sql in [
            "CREATE TABLE warehouse (warehouse_id PRIMARY KEY)",
            "INSERT INTO warehouse VALUES ('DC-1'),('ST-1'),('ST-2')",
            "CREATE TABLE product_stock (product_id PRIMARY KEY, quantity)",
            "INSERT INTO product_stock VALUES (1, 10), (2, 5)",
            "CREATE TABLE warehouse_stock (warehouse_id, product_id, quantity, PRIMARY KEY (warehouse_id, product_id))",
            "INSERT INTO warehouse_stock VALUES ('DC-1',1,6),('ST-1',1,4),('DC-1',2,5)",
            """CREATE TABLE stock_movements (movement_id INTEGER PRIMARY KEY, warehouse_id, product_id, quantity,
                   reason, order_id)""",
        ]:
            c.execute(text(sql))
    return engine


def state(engine):
    with engine.connect() as c:
        return (dict(c.execute(text("SELECT product_id, quantity FROM product_stock")).all()),
                {(w, p): q for w, p, q in c.execute(text("SELECT * FROM warehouse_stock"))},
                c.execute(text("SELECT warehouse_id, product_id, quantity, reason, order_id FROM stock_movements"
                               " ORDER BY movement_id")).all())


def test_change_stock_updates_ledger_total_and_history_together(db):
    with db.begin() as c:
        change_stock(c, [("DC-1", 1, -2), ("DC-1", 2, -1), ("DC-1", 1, -1)], "주문 출고", order_id=7)
    totals, stock, history = state(db)
    assert totals == {1: 7, 2: 4}
    assert stock[("DC-1", 1)] == 3 and stock[("DC-1", 2)] == 4
    # 같은 거점·상품은 하나로 합쳐 상품·거점 순서로 남긴다.
    assert history == [("DC-1", 1, -3, "주문 출고", 7), ("DC-1", 2, -1, "주문 출고", 7)]


def test_transfer_keeps_product_total_and_creates_missing_row(db):
    with db.begin() as c:
        change_stock(c, [("DC-1", 1, -5), ("ST-2", 1, 5)], "이동")
    totals, stock, history = state(db)
    assert totals[1] == 10 and stock[("DC-1", 1)] == 1 and stock[("ST-2", 1)] == 5
    assert [h[2] for h in history] == [-5, 5]


@pytest.mark.parametrize("changes, error", [
    ([("DC-1", 1, -7)], ConflictException),        # 거점 재고 부족
    ([("ST-2", 1, -1)], ConflictException),        # 거점에 행이 없음
    ([("DC-1", 1, -1), ("ST-1", 1, -5)], ConflictException),  # 하나만 모자라도 전체 취소
    ([("XX-9", 1, 1)], InvalidRequestException),   # 없는 거점
    ([("DC-1", 9, 1)], InvalidRequestException),   # 없는 상품
])
def test_change_stock_rolls_back_everything_when_any_change_fails(db, changes, error):
    before = state(db)
    with pytest.raises(error):
        with db.begin() as c:
            change_stock(c, changes, "조정")
    assert state(db) == before


def test_change_stock_rejects_unknown_reason_and_ignores_zero(db):
    before = state(db)
    with pytest.raises(InvalidRequestException):
        with db.begin() as c:
            change_stock(c, [("DC-1", 1, 1)], "선물")
    with db.begin() as c:
        change_stock(c, [("DC-1", 1, 2), ("DC-1", 1, -2)], "조정")
    assert state(db) == before


def test_sql_reasons_match_code():
    sql = SQL.read_text(encoding="utf8")
    assert tuple(re.search(r"reason IN \(([^)]*)\)", sql).group(1).replace("'", "").split(", ")) == REASONS


@pytest.fixture
def lot_ledger_db(db):
    @event.listens_for(db, "before_cursor_execute", retval=True)
    def sqlite_locks(_conn, _cursor, statement, parameters, _context, _many):
        return statement.replace(" FOR UPDATE", ""), parameters

    with db.begin() as conn:
        for sql in (
            "ALTER TABLE stock_movements ADD COLUMN transfer_id TEXT",
            """CREATE TABLE inventory_lots (lot_id INTEGER PRIMARY KEY, product_id,
               lot_code, received_on, expires_on, date_status)""",
            """INSERT INTO inventory_lots VALUES
                (10,1,'LOT-10','2026-01-01',NULL,'VERIFIED'), (11,1,'LOT-11','2026-01-02',NULL,'VERIFIED')""",
            """CREATE TABLE warehouse_lot_stock (warehouse_id, product_id, lot_id, quantity,
               PRIMARY KEY(warehouse_id, product_id, lot_id))""",
            """CREATE TABLE stock_lot_movements (movement_id, product_id, lot_id, quantity,
               PRIMARY KEY(movement_id, lot_id))""",
            "INSERT INTO warehouse_lot_stock VALUES ('DC-1',1,10,3),('DC-1',1,11,3),('ST-1',1,11,4)",
        ):
            conn.execute(text(sql))
    return db


def test_order_and_return_keep_the_original_lot_and_retry_safely(lot_ledger_db, monkeypatch):
    monkeypatch.setenv("ORDER_LOT_TRACKING_ENABLED", "true")
    with lot_ledger_db.begin() as conn:
        _change_order_stock(conn, [("DC-1", 1, -4)], "주문 출고", 7)
        restore_order(conn, 7, "반품 복구")
        restore_order(conn, 7, "반품 복구")
        assert conn.execute(text("SELECT quantity FROM warehouse_lot_stock WHERE warehouse_id='DC-1' "
                                 "ORDER BY lot_id")).scalars().all() == [3, 3]
        assert conn.execute(text("SELECT lot_id, quantity FROM stock_lot_movements "
                                 "ORDER BY movement_id, lot_id")).all() == [(10, -3), (11, -1), (10, 3), (11, 1)]


def test_legacy_transfer_keeps_lots_and_has_one_transfer_id(lot_ledger_db):
    with lot_ledger_db.begin() as conn:
        change_stock(conn, [("DC-1", 1, -4), ("ST-2", 1, 4)], "이동")
        transfer = conn.execute(text("SELECT DISTINCT transfer_id FROM stock_movements")).scalar_one()
        assert transfer
        assert conn.execute(text("SELECT lot_id,quantity FROM warehouse_lot_stock WHERE warehouse_id='ST-2' "
                                 "ORDER BY lot_id")).all() == [(10, 3), (11, 1)]


def test_lot_discrepancy_rolls_back_aggregate(lot_ledger_db):
    before = state(lot_ledger_db)
    with pytest.raises(ConflictException), lot_ledger_db.begin() as conn:
        change_stock(conn, [("DC-1", 2, -1)], "조정")
    assert state(lot_ledger_db) == before


def sites():
    result = [dict(id=f"DC-{a}", kind="중앙 물류센터", area=a) for a in range(1, 7)]
    result += [dict(id=f"RC-{a}-{i}", kind="지역 물류센터", area=a) for a in range(1, 7) for i in range(a % 3 + 1)]
    result += [dict(id="HB-1", kind="택배 허브", area=5), dict(id="TM-1", kind="배송 터미널", area=4)]
    return result + [dict(id=f"ST-{i:03}", kind="오프라인 매장", area=i % 6 + 1) for i in range(100)]


@pytest.mark.parametrize("total", [0, 1, 5, 31, 100, 10000])
def test_plan_puts_forty_percent_in_centers_spread_over_regions(total):
    places = sites()
    kinds = {s["id"]: s["kind"] for s in places}
    rows = list(plan([(11, total)], places))
    by_kind = Counter()
    for r in rows:
        by_kind[kinds[r["site"]]] += r["qty"]
    assert sum(r["qty"] for r in rows) == total and all(r["qty"] > 0 for r in rows)
    assert sum(by_kind[k] for k in CENTERS) == math.ceil(total * 0.4)
    assert by_kind["택배 허브"] == by_kind["배송 터미널"] == 0
    assert len({r["site"] for r in rows if kinds[r["site"]] == "오프라인 매장"}) <= 64
    if total >= 100:
        # 6개 권역 모두에 센터 재고가 있어 어느 권역에서든 출고할 수 있다.
        areas = {s["id"]: s["area"] for s in places}
        assert {areas[r["site"]] for r in rows if kinds[r["site"]] in CENTERS} == set(range(1, 7))


def test_plan_fills_central_center_first_for_small_quantities():
    rows = list(plan([(0, 5)], sites()))  # 센터 몫 2개
    assert [r["site"] for r in rows if not r["site"].startswith("ST")] == ["DC-1", "DC-2"]


def test_plan_requires_centers_in_every_region():
    with pytest.raises(ValueError):
        list(plan([(1, 10)], [s for s in sites() if s["area"] != 6 or s["kind"] == "오프라인 매장"]))


def test_capacity_keeps_mock_fill_rates():
    result = capacity(Counter({"A": 650, "B": 0}), ["A", "B"])
    assert result == {"A": 684, "B": 1}  # A는 첫 거점이라 95% 적재율


# ---- 2단계: 주문 출고와 취소·반품 복구 ----

@pytest.fixture
def shop(tmp_path):
    # 권역 1(수도권)에 중앙·지역 물류센터와 매장, 권역 4(영남)에 중앙 물류센터를 둔다.
    engine = create_engine(f"sqlite:///{tmp_path / 'shop.db'}")
    with engine.begin() as c:
        for sql in [
            "CREATE TABLE warehouse (warehouse_id PRIMARY KEY, region_id, facility_type, latitude, longitude)",
            """INSERT INTO warehouse VALUES
                   ('DC-1',1,'중앙 물류센터',37.5662,126.9777),
                   ('RC-1',1,'지역 물류센터',37.7149,126.6886),
                   ('ST-1',1,'오프라인 매장',37.5000,127.0000),
                   ('DC-4',4,'중앙 물류센터',35.1726,129.1266)""",
            "CREATE TABLE products (product_id PRIMARY KEY, product_name)",
            "INSERT INTO products VALUES (1,'독도 크림'),(2,'수분 토너')",
            "CREATE TABLE product_stock (product_id PRIMARY KEY, quantity)",
            "INSERT INTO product_stock VALUES (1, 115), (2, 13)",
            "CREATE TABLE warehouse_stock (warehouse_id, product_id, quantity, PRIMARY KEY (warehouse_id, product_id))",
            """INSERT INTO warehouse_stock VALUES ('DC-1',1,2),('RC-1',1,5),('RC-1',2,1),('ST-1',1,100),
                   ('DC-4',1,8),('DC-4',2,12)""",
            """CREATE TABLE stock_movements (movement_id INTEGER PRIMARY KEY, warehouse_id, product_id, quantity,
                   reason, order_id)""",
            "CREATE TABLE orders (order_id PRIMARY KEY, postcode)",
            "INSERT INTO orders VALUES (1,'04524'),(2,'48058'),(3,'99999')",
            "CREATE TABLE order_items (order_id, product_id, quantity)",
            "INSERT INTO order_items VALUES (3,1,2),(3,2,1)",
        ]:
            c.execute(text(sql))
    return engine


def balanced(engine):
    # 상품 총재고는 언제나 상품별 거점 재고 합계와 같아야 한다.
    with engine.connect() as c:
        return not c.scalar(text(MISMATCH))


@pytest.mark.parametrize("postcode, region", [
    ("04524", 1), ("10881", 1), ("21999", 1), ("25508", 2), ("28644", 5), ("30100", 5), ("35200", 5),
    ("41940", 4), ("48058", 4), ("52961", 4), ("54999", 3), ("61475", 3), ("63309", 6),
    ("64000", None), ("", None), (None, None), ("ab123", None),
])
def test_region_of_postcode(postcode, region):
    assert region_of(postcode) == region


@pytest.mark.parametrize("need, region, center", [
    ({1: 2}, 1, "DC-1"),          # 배송지 권역의 중앙 물류센터부터
    ({1: 3}, 1, "RC-1"),          # 중앙에 모자라면 같은 권역의 지역 물류센터
    ({1: 2, 2: 1}, 1, "RC-1"),    # 한 센터에서 모두 보낼 수 있어야 한다
    ({1: 6}, 1, "DC-4"),          # 권역 안에 없으면 다른 권역
    ({1: 2}, 4, "DC-4"),
    ({1: 2}, None, "DC-1"),       # 알 수 없는 권역은 중앙 물류센터·권역 번호 순
])
def test_pick_center_prefers_home_region_and_one_center(shop, need, region, center):
    with shop.connect() as c:
        assert pick_center(c, need, region) == center


def test_pick_center_uses_postcode_distance_before_facility_type(shop):
    with shop.connect() as c:
        assert pick_center(c, {1: 2}, "10881") == "RC-1"
        assert pick_center(c, {1: 2}, "04524") == "DC-1"
        assert pick_center(c, {1: 2}, "99999") == "DC-1"


def test_pick_center_ignores_store_stock_and_explains_shortage(shop):
    with shop.connect() as c:
        # 매장(ST-1)에 100개가 있어도 온라인 주문은 센터 재고(15개)만 쓴다.
        with pytest.raises(ConflictException) as error:
            pick_center(c, {1: 16, 2: 1}, 1)
        assert error.value.message == "재고가 부족해요: 독도 크림 (15개 남음). 수량을 조정해 주세요."
        with pytest.raises(ConflictException) as error:
            pick_center(c, {1: 9, 2: 1}, 1)   # 합계는 되지만 한 센터에 모이지 않는다
        assert "나눠 주문" in error.value.message
        with pytest.raises(ConflictException) as error:
            pick_center(c, {9: 1}, 1)
        assert "판매 종료 상품" in error.value.message


def test_ship_and_cancel_restore_use_the_same_center(shop):
    with shop.begin() as c:
        assert ship_order(c, 1, {1: 3, 2: 1}, "04524") == "RC-1"
    totals, stock, history = state(shop)
    assert totals == {1: 112, 2: 12} and stock[("RC-1", 1)] == 2 and stock[("RC-1", 2)] == 0
    assert history == [("RC-1", 1, -3, "주문 출고", 1), ("RC-1", 2, -1, "주문 출고", 1)]
    with shop.begin() as c:
        restore_order(c, 1, "취소 복구")
        restore_order(c, 1, "취소 복구")  # 이미 되돌린 주문은 다시 더하지 않는다
    totals, stock, history = state(shop)
    assert totals == {1: 115, 2: 13} and stock[("RC-1", 1)] == 5 and stock[("RC-1", 2)] == 1
    assert history[2:] == [("RC-1", 1, 3, "취소 복구", 1), ("RC-1", 2, 1, "취소 복구", 1)]
    assert balanced(shop)


def test_ship_order_failure_changes_nothing(shop):
    before = state(shop)
    with pytest.raises(ConflictException):
        with shop.begin() as c:
            ship_order(c, 2, {1: 9, 2: 1}, "48058")
    assert state(shop) == before


def test_restore_order_without_history_returns_to_home_center(shop):
    # 재고 원장 도입 전 주문(3)은 출고 이력이 없다. 알 수 없는 우편번호면 첫 중앙 물류센터(DC-1)로 되돌린다.
    with shop.begin() as c:
        restore_order(c, 3, "반품 복구")
    totals, stock, history = state(shop)
    assert totals == {1: 117, 2: 14} and stock[("DC-1", 1)] == 4 and stock[("DC-1", 2)] == 1
    assert [h[3] for h in history] == ["반품 복구", "반품 복구"] and balanced(shop)
