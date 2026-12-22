# 옛 숫자 매장 ID를 DB 매장 ID로 옮기는 계획(가장 가까운 매장, 중복 정리, 적용 SQL 순서)을 검사합니다.
import json
from datetime import datetime

from scripts.unify_store_ids import legacy_places, nearest, plan, statements

STORES = [("ST-SEOUL", (37.5665, 126.9780)), ("ST-BUSAN", (35.1796, 129.0756)), ("ST-INCHEON", (37.4563, 126.7052))]


def row(minute, user, store, **extra):
    return dict(created_at=datetime(2026, 12, 21, 5, minute), user_id=user, store_id=store, **extra)


def test_legacy_places_reads_lat_lon_from_store_locations(tmp_path):
    path = tmp_path / "store_locations.json"
    path.write_text(json.dumps({"places": [[1, "ST-100000", "인천 01호점", 126.6, 37.4], [1, "DC-01", "센터", 127, 37]]}),
                    encoding="utf-8")
    assert legacy_places(path) == {100000: (37.4, 126.6)}


def test_nearest_store_by_distance():
    assert nearest((37.55, 126.99), STORES) == "ST-SEOUL"
    assert nearest((35.1, 129.0), STORES) == "ST-BUSAN"


def test_plan_moves_legacy_ids_keeps_new_ids_and_merges_duplicates():
    places = {1: (37.56, 126.98), 2: (37.57, 126.97), 3: (35.18, 129.07)}
    rows = [row(1, 7, "1"), row(2, 7, "2"), row(3, 7, "3"), row(4, 8, 2), row(5, 9, "ST-SEOUL"), row(6, 9, "404")]
    moved, unknown = plan(rows, ("user_id",), places, STORES)
    # 회원 7의 옛 매장 1·2는 모두 서울 매장으로 모이므로 먼저 등록한 하나만 남긴다. 이미 DB 매장 ID인 행은 건드리지 않는다.
    assert [(r["user_id"], r["old_store_id"], r["store_id"]) for r in moved] == [
        (7, "1", "ST-SEOUL"), (7, "3", "ST-BUSAN"), (8, "2", "ST-SEOUL")]
    assert moved[0]["created_at"] == datetime(2026, 12, 21, 5, 1)
    assert unknown == ["404"]


def test_plan_keeps_alerts_per_product():
    places = {1: (37.56, 126.98), 2: (37.57, 126.97)}
    moved, _ = plan([row(1, 7, "1", product_id=10), row(2, 7, "2", product_id=11)], ("user_id", "product_id"),
                    places, STORES)
    assert [(r["product_id"], r["store_id"]) for r in moved] == [(10, "ST-SEOUL"), (11, "ST-SEOUL")]


def test_statements_change_types_before_adding_foreign_keys():
    modify, constraints = statements()
    assert len(modify) == len(constraints) == 3
    assert all("VARCHAR(32)" in sql for sql in modify)
    assert all("REFERENCES warehouse(warehouse_id)" in sql for sql in constraints)
