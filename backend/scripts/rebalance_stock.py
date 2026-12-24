"""python -m scripts.rebalance_stock [--apply]

상품별 총재고는 그대로 두고 거점 배분만 다시 나눈다.
- 총재고의 40%(올림)를 중앙·지역 물류센터에, 나머지를 오프라인 매장에 둔다. 택배 허브·배송 터미널은 0이다.
- 센터 몫은 6개 권역에 고르게 나누고, 권역 안에서는 중앙 물류센터부터 지역 물류센터 순으로 채운다.
- 매장 몫은 초기 적재와 같은 방식으로 상품당 최대 64개 매장에 나눈다.
--apply 없이 실행하면 결과 요약만 보여 주고 DB를 바꾸지 않는다.
"""
import argparse
import math
from collections import Counter, defaultdict
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text

from common.database.connection import get_engine

ROOT = Path(__file__).resolve().parents[1]
CENTER_SHARE = 0.4
CENTERS = ("중앙 물류센터", "지역 물류센터")
STORE = "오프라인 매장"
REGIONS = range(1, 7)
MAX_STORES = 64
# 상품 총재고와 거점 재고 합계가 다른 상품 수
MISMATCH = """
    SELECT COUNT(*) FROM product_stock p LEFT JOIN
      (SELECT product_id, SUM(quantity) qty FROM warehouse_stock GROUP BY product_id) s USING(product_id)
    WHERE p.quantity <> COALESCE(s.qty, 0)
"""


def split(total, count):
    # total을 count칸에 앞칸부터 1씩 더 주며 나눈다.
    base, extra = divmod(total, count)
    return [base + int(i < extra) for i in range(count)]


def plan(products, sites, share=CENTER_SHARE):
    """products: (상품 ID, 총재고) 목록, sites: id·kind·area를 가진 거점 목록. 수량이 있는 배분만 돌려준다."""
    centers = defaultdict(list)
    for site in sorted(sites, key=lambda s: (CENTERS.index(s["kind"]) if s["kind"] in CENTERS else 9, s["id"])):
        if site["kind"] in CENTERS:
            centers[site["area"]].append(site["id"])
    if set(centers) != set(REGIONS):
        raise ValueError("6개 권역 모두에 물류센터가 필요합니다.")
    stores = sorted(s["id"] for s in sites if s["kind"] == STORE)
    if not stores:
        raise ValueError("오프라인 매장이 없습니다.")
    for pid, total in products:
        center_total = math.ceil(total * share)
        # 남는 몫을 받는 권역이 한쪽에 몰리지 않도록 상품마다 시작 권역을 돌린다.
        order = [REGIONS[(pid + i) % len(REGIONS)] for i in range(len(REGIONS))]
        for area, area_total in zip(order, split(center_total, len(REGIONS))):
            for site, qty in zip(centers[area], split(area_total, len(centers[area]))):
                if qty:
                    yield dict(site=site, pid=pid, qty=qty)
        store_total = total - center_total
        count = min(MAX_STORES, len(stores), store_total)
        for offset, qty in enumerate(split(store_total, count) if count else []):
            yield dict(site=stores[(pid * 37 + offset) % len(stores)], pid=pid, qty=qty)


def summary(rows, sites):
    kinds = {s["id"]: s["kind"] for s in sites}
    areas = {s["id"]: s["area"] for s in sites}
    stock, online = Counter(), defaultdict(set)
    for row in rows:
        stock[kinds[row["site"]]] += row["qty"]
        if kinds[row["site"]] in CENTERS:
            online[areas[row["site"]]].add(row["pid"])
    return {"유형별 재고": dict(stock), "권역별 센터 재고 보유 상품 수": {a: len(online[a]) for a in REGIONS}}


def capacity(site_totals, site_ids):
    # 초기 적재와 같은 모의 수용량: 대부분 65%, 일부 95%(과잉)·15%(부족) 적재율이 되게 정한다.
    result = {}
    for i, site in enumerate(sorted(site_ids)):
        pct = 95 if i % 13 == 0 else 15 if i % 11 == 0 else 65
        result[site] = max(1, site_totals[site] * 100 // pct)
    return result


def rebalance(engine, apply=False):
    with engine.begin() as conn:
        if conn.execute(text("SHOW TABLES LIKE 'stock_movements'")).first() and \
                conn.scalar(text("SELECT COUNT(*) FROM stock_movements")):
            raise ValueError("재고 이동 이력이 있어 재배분을 중단합니다. 재배분은 이력이 쌓이기 전에만 합니다.")
        mismatch = conn.scalar(text(MISMATCH))
        if mismatch:
            raise ValueError(f"상품 총재고와 거점 합계가 다른 상품 {mismatch}개가 있어 중단합니다.")
        sites = [dict(r) for r in conn.execute(text(
            "SELECT warehouse_id AS id, facility_type AS kind, region_id AS area FROM warehouse")).mappings()]
        products = conn.execute(text("SELECT product_id, quantity FROM product_stock ORDER BY product_id")).all()
        rows = list(plan(products, sites))
        if sum(r["qty"] for r in rows) != sum(q for _, q in products):
            raise ValueError("재배분 합계가 총재고와 다릅니다.")
        print("상품", len(products), "배분 행", len(rows), summary(rows, sites))
        if not apply:
            return
        conn.execute(text("DELETE FROM warehouse_stock"))
        for i in range(0, len(rows), 2000):
            conn.execute(text("INSERT INTO warehouse_stock (warehouse_id, product_id, quantity) VALUES (:site, :pid, :qty)"),
                         rows[i:i + 2000])
        site_totals = Counter()
        for row in rows:
            site_totals[row["site"]] += row["qty"]
        conn.execute(text("UPDATE warehouse SET capacity=:capacity WHERE warehouse_id=:id"),
                     [{"id": k, "capacity": v} for k, v in capacity(site_totals, [s["id"] for s in sites]).items()])
        if conn.scalar(text(MISMATCH)):
            raise ValueError("재배분 후 합계가 맞지 않아 롤백합니다.")
        print("재배분 완료")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    rebalance(get_engine(), args.apply)
