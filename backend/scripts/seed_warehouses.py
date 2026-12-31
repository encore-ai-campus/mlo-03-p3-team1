"""python -m scripts.seed_warehouses <SEMAS 전국 상가 ZIP> [--apply]"""
import argparse
import csv
import json
import zipfile
from collections import Counter
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text

from common.database.connection import get_engine

ROOT = Path(__file__).resolve().parents[1]
REGIONS = ((11, 28, 41), (42, 51), (12, 29, 45, 46, 52), (26, 27, 31, 47, 48), (30, 36, 43, 44), (49, 50))
# 원본 상권 CSV에서 기존 상호를 일관되게 식별한다.
SOURCE_STORE_NAME = "\uc62c\ub9ac\ube0c\uc601"
SOURCE_STORE_NAME_BYTES = SOURCE_STORE_NAME.encode()
RETAIL = {"G21503", "G22199", "G20405", "G20404", "G20508", "G20909"}


def stores(archive):
    # 도로명 주소가 같은 중복 등록은 지점명이 있는 항목을 우선한다.
    by_address = {}
    with zipfile.ZipFile(archive) as source:
        for file in sorted(source.namelist()):
            if not file.lower().endswith(".csv"):
                continue
            with source.open(file) as stream:
                header = next(csv.reader([stream.readline().decode("utf-8-sig")]))
                for line in stream:
                    if SOURCE_STORE_NAME_BYTES not in line:
                        continue
                    row = dict(zip(header, next(csv.reader([line.decode()]))))
                    name = row["상호명"] + row["지점명"]
                    if row["상권업종소분류코드"] not in RETAIL or SOURCE_STORE_NAME not in name:
                        continue
                    address = row["도로명주소"].strip()
                    if not address or "씨제이남산더센터" in name:
                        continue
                    branch = name.split(SOURCE_STORE_NAME, 1)[1] or name.removesuffix(SOURCE_STORE_NAME)
                    if branch in ("", "씨제이", "CJ"):
                        branch = row["행정동명"] + " · " + address.split()[-1]
                    area = next(i for i, codes in enumerate(REGIONS, 1) if int(row["시도코드"]) in codes)
                    item = dict(id="ST-" + row["상가업소번호"], name="엄니도영 " + branch,
                                area=area, kind="오프라인 매장", address=address,
                                lon=float(row["경도"]), lat=float(row["위도"]), source="SEMAS_202609")
                    score = ("·" not in branch, name.startswith("씨제이"), item["id"])
                    if address not in by_address or score > by_address[address][0]:
                        by_address[address] = score, item
    return sorted((item for _, item in by_address.values()), key=lambda p: p["id"])


def facilities(archive):
    result = stores(archive)
    if {p["area"] for p in result} != set(range(1, 7)):
        raise ValueError("전국 6개 권역이 모두 필요합니다.")
    network = ROOT.parent / "frontend/admin/src/network/network.json"
    for area, code, name, lon, lat in json.loads(network.read_text(encoding="utf8"))["places"]:
        if code.startswith("ST"):
            continue
        kind = {"DC": "중앙 물류센터", "HB": "택배 허브", "TM": "배송 터미널"}.get(code.split("-")[0], "지역 물류센터")
        result.append(dict(id=code, name=name, kind=kind, area=area, lon=lon, lat=lat,
                           address=None, source="SIMULATION"))
    return result


def distribute(products, sites):
    # 한 상품은 최대 64개 거점에 배분한다. 0인 조합은 행을 저장하지 않는다.
    for pid, total in products:
        count = min(64, len(sites), total)
        if not count:
            continue
        base, extra = divmod(total, count)
        for offset in range(count):
            site = sites[(pid * 37 + offset) % len(sites)]
            yield dict(site=site["id"], pid=pid, qty=base + int(offset < extra))


def seed(engine, sites):
    ddl = (ROOT / "sql/modules/warehouse.sql").read_text(encoding="utf8")
    with engine.begin() as conn:
        for sql in ddl.split(";"):
            if sql.strip():
                conn.execute(text(sql))
    with engine.begin() as conn:
        if conn.scalar(text("SELECT COUNT(*) FROM warehouse")):
            raise ValueError("이미 등록된 거점이 있어 초기 적재를 중단합니다.")
        products = conn.execute(text("SELECT product_id, quantity FROM product_stock ORDER BY product_id")).all()
        if not products:
            raise ValueError("원본 상품 재고가 없습니다.")
        rows = list(distribute(products, sites))
        totals = Counter()
        for row in rows:
            totals[row["site"]] += row["qty"]
        for i, p in enumerate(sites):
            # 운영 상태 시연용 수용량과 배송 지연 건수
            pct = 95 if i % 13 == 0 else 15 if i % 11 == 0 else 65
            p["capacity"] = max(1, totals[p["id"]] * 100 // pct)
            p["delayed"] = int(i % 17 == 0)
        conn.execute(text("""
            INSERT INTO warehouse (warehouse_id,name,facility_type,region_id,address,longitude,latitude,source,capacity,delayed_count)
            VALUES (:id,:name,:kind,:area,:address,:lon,:lat,:source,:capacity,:delayed)
        """), sites)
        for i in range(0, len(rows), 2000):
            conn.execute(text("INSERT INTO warehouse_stock (warehouse_id,product_id,quantity) VALUES (:site,:pid,:qty)"),
                         rows[i:i+2000])
        mismatch = conn.scalar(text("""
            SELECT COUNT(*) FROM product_stock p LEFT JOIN
              (SELECT product_id,SUM(quantity) qty FROM warehouse_stock GROUP BY product_id) s USING(product_id)
            WHERE p.quantity <> COALESCE(s.qty,0)
        """))
        if mismatch:
            raise ValueError("상품별 원본과 배분 합계 불일치")
        print("products, allocations, stock, mismatch:", len(products), len(rows), sum(totals.values()), mismatch)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("archive")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    sites = facilities(args.archive)
    print(Counter(p["kind"] for p in sites), Counter(p["area"] for p in sites))
    if args.apply:
        load_dotenv(ROOT / ".env")
        seed(get_engine(), sites)
