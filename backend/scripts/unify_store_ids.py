"""python -m scripts.unify_store_ids --places <옛 store_locations.json> [--apply]

옛 쇼핑몰 매장 ID(숫자, 예: 101001)를 DB 매장 ID(warehouse.warehouse_id, 예: ST-MA...)로 옮긴다. 기존 DB에 한 번만 쓴다.
- 관심 매장(user_favorite_stores)과 재입고 알림(restock_alerts)은 옛 매장 좌표에서 가장 가까운 DB 오프라인 매장으로 옮긴다.
  두 옛 매장이 같은 DB 매장으로 모이면 먼저 등록한 행 하나만 남긴다.
- 옛 숫자 ID인 선호 매장(users.preferred_store_id)은 비운다. 이미 DB 매장 ID인 값은 그대로 둔다.
- 옛 좌표 파일은 frontend/shop/src/data/store_locations.json이다. 이 파일은 매장 통일 PR에서 지웠으므로
  `git show <삭제 전 커밋>:frontend/shop/src/data/store_locations.json`으로 꺼내 --places에 넘긴다.

--apply 없이 실행하면 옮길 내용만 보여 주고 DB를 바꾸지 않는다.
--apply는 sql/modules/store_unify.sql의 칼럼 형식 변경(MODIFY) → 데이터 이전(한 트랜잭션) → 외래 키 추가 순서로 진행한다.
MariaDB DDL은 자동 커밋되므로 데이터 이전이 실패하면 칼럼 형식만 바뀐 채로 남는다. 그 상태에서 다시 실행해도 된다.
"""
import argparse
import json
import math
import re
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text

from common.database.connection import get_engine

ROOT = Path(__file__).resolve().parents[1]
SQL = ROOT / "sql/modules/store_unify.sql"
STORE = "오프라인 매장"
LEGACY = re.compile(r"^[0-9]+$")


def statements():
    body = "\n".join(line for line in SQL.read_text(encoding="utf-8").splitlines() if not line.startswith("--"))
    parts = [part.strip() for part in body.split(";") if part.strip()]
    return [p for p in parts if " MODIFY " in p], [p for p in parts if " ADD CONSTRAINT " in p]


def legacy_places(path):
    """옛 매장 ID(숫자) → (위도, 경도). store_locations.json의 places 행은 [권역, 코드, 이름, 경도, 위도]다."""
    places = json.loads(Path(path).read_text(encoding="utf-8"))["places"]
    return {int(code[3:]): (lat, lon) for _, code, _, lon, lat in places if code.startswith("ST-")}


def distance(a, b):
    radians = math.pi / 180
    lat_half = math.sin((b[0] - a[0]) * radians / 2)
    lon_half = math.sin((b[1] - a[1]) * radians / 2)
    arc = lat_half ** 2 + math.cos(a[0] * radians) * math.cos(b[0] * radians) * lon_half ** 2
    return 6371 * 2 * math.asin(math.sqrt(min(1, arc)))


def nearest(point, stores):
    # 거리가 같으면 매장 ID가 작은 쪽을 고른다.
    return min(stores, key=lambda store: (distance(point, store[1]), store[0]))[0]


def plan(rows, keys, places, stores):
    """옛 숫자 매장 ID 행을 DB 매장 행으로 바꾼다. rows는 created_at 순서이고 keys는 기본 키에서 매장을 뺀 칼럼이다.
    돌려주는 값: (새 행 목록, 좌표를 몰라 버리는 옛 매장 ID 목록). 이미 DB 매장 ID인 행은 그대로 둔다."""
    result, seen, unknown = [], set(), []
    for row in rows:
        old = str(row["store_id"])
        if not LEGACY.match(old):
            continue
        if int(old) not in places:
            unknown.append(old)
            continue
        new = dict(row, store_id=nearest(places[int(old)], stores), old_store_id=old)
        key = tuple(new[k] for k in keys) + (new["store_id"],)
        if key not in seen:
            seen.add(key)
            result.append(new)
    return result, unknown


def column_type(conn, table, column):
    return conn.scalar(text("""
        SELECT data_type FROM information_schema.columns
        WHERE table_schema=DATABASE() AND table_name=:t AND column_name=:c
    """), {"t": table, "c": column})


def existing_constraints(conn):
    return set(conn.scalars(text("""
        SELECT constraint_name FROM information_schema.table_constraints
        WHERE table_schema=DATABASE() AND constraint_type='FOREIGN KEY'
    """)))


def unify(engine, places, apply=False):
    modify, constraints = statements()
    with engine.connect() as conn:
        stores = [(code, (float(lat), float(lon))) for code, lat, lon in conn.execute(text(
            "SELECT warehouse_id, latitude, longitude FROM warehouse WHERE facility_type=:kind ORDER BY warehouse_id"),
            {"kind": STORE})]
        if not stores:
            raise ValueError("DB에 오프라인 매장이 없습니다. warehouse를 먼저 적재하세요.")
        print("칼럼 형식:", {t: column_type(conn, t, c) for t, c in (
            ("user_favorite_stores", "store_id"), ("restock_alerts", "store_id"), ("users", "preferred_store_id"))})
    if apply:
        with engine.connect() as conn:
            for sql in modify:
                conn.execute(text(sql))
            conn.commit()
    with engine.begin() as conn:
        favorites = conn.execute(text(
            "SELECT created_at, user_id, store_id FROM user_favorite_stores ORDER BY created_at, user_id")).mappings().all()
        alerts = conn.execute(text(
            "SELECT created_at, user_id, product_id, store_id FROM restock_alerts ORDER BY created_at, user_id")
        ).mappings().all()
        preferred = conn.scalar(text("SELECT COUNT(*) FROM users WHERE preferred_store_id REGEXP '^[0-9]+$'"))
        new_favorites, lost_favorites = plan(favorites, ("user_id",), places, stores)
        new_alerts, lost_alerts = plan(alerts, ("user_id", "product_id"), places, stores)
        for label, rows in (("관심 매장", new_favorites), ("재입고 알림", new_alerts)):
            for row in rows:
                print(f"{label}: 회원 {row['user_id']} {row['old_store_id']} -> {row['store_id']}")
        print("좌표를 몰라 지우는 옛 매장 ID:", {"관심 매장": lost_favorites, "재입고 알림": lost_alerts})
        print("비울 선호 매장:", preferred)
        if not apply:
            return
        conn.execute(text("DELETE FROM user_favorite_stores WHERE store_id REGEXP '^[0-9]+$'"))
        conn.execute(text("DELETE FROM restock_alerts WHERE store_id REGEXP '^[0-9]+$'"))
        if new_favorites:
            conn.execute(text("""INSERT IGNORE INTO user_favorite_stores (created_at, user_id, store_id)
                                 VALUES (:created_at, :user_id, :store_id)"""), new_favorites)
        if new_alerts:
            conn.execute(text("""INSERT IGNORE INTO restock_alerts (created_at, user_id, product_id, store_id)
                                 VALUES (:created_at, :user_id, :product_id, :store_id)"""), new_alerts)
        conn.execute(text("UPDATE users SET preferred_store_id=NULL WHERE preferred_store_id REGEXP '^[0-9]+$'"))
    with engine.connect() as conn:
        done = existing_constraints(conn)
        for sql in constraints:
            if re.search(r"ADD CONSTRAINT (\w+)", sql).group(1) not in done:
                conn.execute(text(sql))
        conn.commit()
    print("매장 ID 통일 완료")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--places", required=True, help="옛 frontend/shop/src/data/store_locations.json 경로")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    load_dotenv(ROOT / ".env")
    unify(get_engine(), legacy_places(args.places), args.apply)
