# 재고 원장(거점 재고)과 상품 총재고, 이동 이력을 함께 바꾸는 공통 함수와 재배분 계획을 검사합니다.
import math
import re
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text

from app.core.exceptions import ConflictException, InvalidRequestException
from app.repositories.inventory_repository import REASONS, change_stock
from scripts.rebalance_stock import CENTERS, capacity, plan

SQL = Path(__file__).resolve().parents[2] / "sql/modules/stock_movement.sql"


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
