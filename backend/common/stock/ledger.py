# 재고 관련 SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
import os
import csv
import math
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path
from uuid import uuid4

from sqlalchemy import bindparam, text

from ..core.exceptions import ConflictException, InvalidRequestException
from . import lots, shipment_lots
from .lot_ledger import apply_stock_lots, lot_tables_ready

# 원장은 거점 재고(warehouse_stock)이고, 상품 총재고(product_stock)는 상품별 거점 재고 합계와 항상 같다.
REASONS = ("입고", "주문 출고", "취소 복구", "반품 복구", "이동", "조정", "출고")
# 온라인 주문은 이 유형의 거점(물류센터)에서만 출고한다. 같은 권역이면 앞 유형(중앙 물류센터)부터 고른다.
CENTERS = ("중앙 물류센터", "지역 물류센터")
# 온라인 재고: 상품별 물류센터 재고 합계. 쇼핑몰 화면의 재고 표시와 주문 가능 수량이 이 값을 쓴다.
# product_filter는 합산하기 전에 거를 상품 조건이다(예: "IN :ids", "= :pid"). 값은 부르는 쪽에서 바인딩한다.
# 특정 상품만 볼 때는 꼭 넘긴다. 바깥 쿼리의 상품 조건만으로는 전체 LOT 재고를 먼저 합산해 수 초가 걸린다.
def online_stock(connection, product_filter=None):
    return f"""(
        SELECT ws.product_id, SUM(ws.quantity{_reserved_subtraction(connection)}) AS quantity
        FROM {_online_stock_source(connection, product_filter)}
        WHERE w.facility_type IN ('{CENTERS[0]}', '{CENTERS[1]}')
          {f"AND p.product_id {product_filter}" if product_filter else ""}
        GROUP BY ws.product_id
    )"""


def _reserved_subtraction(connection):
    return " - COALESCE(r.quantity, 0)" if shipment_lots.enabled(connection) else ""


def _online_stock_source(connection, product_filter):
    if shipment_lots.enabled(connection):
        # LOT 재고는 대부분 매장 몫이다. STRAIGHT_JOIN으로 물류센터를 먼저 읽어 매장 LOT를 건너뛰고,
        # 상품이 정해져 있으면 (센터, 상품) 조합을 기본 키로 바로 찾는다.
        lot_stock = "warehouse_lot_stock ws ON ws.warehouse_id = w.warehouse_id"
        if product_filter:
            lot_stock = """products p STRAIGHT_JOIN warehouse_lot_stock ws FORCE INDEX (PRIMARY)
                    ON ws.warehouse_id = w.warehouse_id AND ws.product_id = p.product_id"""
        return f"""warehouse w STRAIGHT_JOIN {lot_stock}
                  LEFT JOIN shipment_lot_reserved_stock r
                    ON (r.warehouse_id, r.product_id, r.lot_id) = (ws.warehouse_id, ws.product_id, ws.lot_id)"""
    products = "JOIN products p ON p.product_id = ws.product_id" if product_filter else ""
    return f"warehouse_stock ws JOIN warehouse w USING (warehouse_id) {products}"


# 우편번호 앞 두 자리의 상한 → 권역(warehouse.region_id).
# 서울·경기·인천 1, 강원 2, 충북·세종·충남·대전 5, 경북·대구·울산·부산·경남 4, 전북·전남·광주 3, 제주 6
_POSTCODE_REGIONS = ((23, 1), (26, 2), (35, 5), (53, 4), (62, 3), (63, 6))
_POSTCODE_COORDINATES = Path(__file__).with_name("data") / "postcode_centroids.csv"


@lru_cache(maxsize=1)
def _postcode_points():
    with _POSTCODE_COORDINATES.open(encoding="utf-8", newline="") as source:
        return {row["postcode"]: (float(row["latitude"]), float(row["longitude"]))
                for row in csv.DictReader(source)}


def _distance_km(start, end):
    lat1, lon1 = map(math.radians, start)
    lat2, lon2 = map(math.radians, end)
    arc = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(min(1.0, math.sqrt(arc)))


def region_of(postcode):
    """배송지 우편번호의 권역. 알 수 없는 우편번호는 None이고, 이때는 모든 권역을 같은 순위로 본다."""
    prefix = str(postcode or "")[:2]
    if len(prefix) == 2 and prefix.isdigit():
        return next((region for upper, region in _POSTCODE_REGIONS if int(prefix) <= upper), None)
    return None


def _center_rank(region, area, kind, warehouse_id):
    # 배송지 권역 → 중앙 물류센터 → 권역 번호 → 거점 ID 순으로 앞선다.
    return (area != region, CENTERS.index(kind), area, warehouse_id)


def pick_center(connection, need, region, *, reserved=False):
    """need(상품 ID → 수량)를 한 곳에서 모두 보낼 수 있는 물류센터를 고른다.

    배송지 권역의 센터를 먼저, 없으면 다른 권역의 센터를 고른다. 한 주문은 한 센터에서만 보낸다.
    센터 재고 합계가 모자라면 상품별 남은 수량을, 합계는 되지만 한 곳에 모이지 않으면 나눠 주문하라고 알린다.
    """
    point = _postcode_points().get(region) if isinstance(region, str) else None
    if isinstance(region, str):
        region = region_of(region)
    tracking = os.getenv("ORDER_LOT_TRACKING_ENABLED", "").lower() == "true"
    stock_query = """
        SELECT w.warehouse_id, w.region_id, w.facility_type, w.latitude, w.longitude,
               ws.product_id, ws.quantity
        FROM warehouse_stock ws JOIN warehouse w ON w.warehouse_id = ws.warehouse_id
        WHERE w.facility_type IN :kinds AND ws.product_id IN :ids AND ws.quantity > 0
    """
    if tracking or reserved:
        stock_query = """
            SELECT w.warehouse_id, w.region_id, w.facility_type, w.latitude, w.longitude,
                   s.product_id, SUM(s.quantity) AS quantity
            FROM warehouse_lot_stock s
            JOIN inventory_lots l ON l.lot_id=s.lot_id
            JOIN warehouse w ON w.warehouse_id=s.warehouse_id
            WHERE w.facility_type IN :kinds AND s.product_id IN :ids AND s.quantity > 0
              AND l.date_status IN ('GENERATED','VERIFIED')
              AND (l.expires_on IS NULL OR l.expires_on >= CURRENT_DATE)
            GROUP BY w.warehouse_id, w.region_id, w.facility_type, w.latitude, w.longitude, s.product_id
        """
    if reserved:
        stock_query = stock_query.replace("SUM(s.quantity)", "SUM(s.quantity - COALESCE(r.quantity, 0))")
        stock_query = stock_query.replace("JOIN warehouse w ON", """LEFT JOIN shipment_lot_reserved_stock r
                 ON (r.warehouse_id, r.product_id, r.lot_id) = (s.warehouse_id, s.product_id, s.lot_id)
            JOIN warehouse w ON""")
    rows = connection.execute(text(stock_query).bindparams(
        bindparam("kinds", expanding=True), bindparam("ids", expanding=True)),
        {"kinds": list(CENTERS), "ids": sorted(need)}).all()
    stock, rank, totals = defaultdict(dict), {}, Counter()
    for warehouse_id, area, kind, latitude, longitude, product_id, quantity in rows:
        stock[warehouse_id][product_id] = quantity
        if point is not None and latitude is not None and longitude is not None:
            rank[warehouse_id] = (0, _distance_km(point, (float(latitude), float(longitude))), warehouse_id)
        else:
            rank[warehouse_id] = (1, *_center_rank(region, area, kind, warehouse_id))
        totals[product_id] += quantity
    ready = [w for w, held in stock.items() if all(held.get(pid, 0) >= qty for pid, qty in need.items())]
    if ready:
        return min(ready, key=rank.get)
    names = dict(connection.execute(
        text("SELECT product_id, product_name FROM products WHERE product_id IN :ids")
        .bindparams(bindparam("ids", expanding=True)), {"ids": sorted(need)}).all())
    short = [f"{names[pid]} ({totals[pid]}개 남음)" if pid in names else "판매 종료 상품"
             for pid in sorted(need) if totals[pid] < need[pid]]
    if short:
        raise ConflictException("재고가 부족해요: " + ", ".join(short) + ". 수량을 조정해 주세요.")
    raise ConflictException("한 물류센터에서 함께 보낼 재고가 없어요. 상품을 나눠 주문해 주세요.")


def ship_order(connection, order_id, need, postcode):
    """주문 상품을 배송지 권역 우선으로 고른 한 물류센터에서 출고하고, 고른 센터 ID를 돌려준다.
    출고 거점은 재고 이동 이력(stock_movements)의 '주문 출고' 행으로 남는다."""
    center = pick_center(connection, need, postcode)
    _change_order_stock(connection, [(center, pid, -qty) for pid, qty in need.items()], "주문 출고", order_id)
    return center


def restore_order(connection, order_id, reason):
    """주문으로 나간 재고를 출고한 거점으로 되돌린다. 주문 취소와 반품 완료 때 한 번만 부른다.

    이력에서 이 주문의 거점·상품별 순증감을 구해 아직 돌아오지 않은 만큼만 되돌리므로 두 번 불러도 한 번만 반영된다.
    재고 원장 도입 전 주문은 출고 이력이 없어 배송지 권역의 물류센터로 되돌린다.
    """
    if shipment_lots.enabled(connection, write=True) and shipment_lots.restore(connection, order_id, reason):
        return
    rows = connection.execute(text(f"""
        SELECT warehouse_id, product_id, SUM(quantity) FROM {shipment_lots.movement_history(connection)} AS movement
        WHERE order_id=:oid GROUP BY warehouse_id, product_id
    """), {"oid": order_id}).all()
    if rows:
        changes = [(warehouse_id, product_id, -int(net)) for warehouse_id, product_id, net in rows if net < 0]
    else:
        postcode = connection.execute(text("SELECT postcode FROM orders WHERE order_id=:oid"),
                                      {"oid": order_id}).scalar()
        items = connection.execute(text("SELECT product_id, quantity FROM order_items WHERE order_id=:oid"),
                                   {"oid": order_id}).all()
        center = _home_center(connection, region_of(postcode)) if items else None
        changes = [(center, pid, qty) for pid, qty in items]
    _change_order_stock(connection, changes, reason, order_id)


def _change_order_stock(connection, changes, reason, order_id):
    if shipment_lots.enabled(connection, write=True) or os.getenv("ORDER_LOT_TRACKING_ENABLED", "").lower() != "true":
        return change_stock(connection, changes, reason, order_id)
    if not changes:
        return

    for product_id in sorted({pid for _, pid, _ in changes}):
        if lots.lock_product(connection, product_id) is None:
            raise ConflictException(f"상품 {product_id}의 재고 원장을 찾을 수 없습니다.")

    by_site = {}
    for warehouse_id, product_id, quantity in sorted(changes, key=lambda row: (row[1], row[0])):
        key = (warehouse_id, product_id)
        total = lots.lock_stock(connection, *key)
        available = dict(lots.lock_lots(connection, *key))
        if sum(available.values()) != total:
            raise ConflictException(f"{warehouse_id}의 상품 재고와 LOT 합계가 일치하지 않습니다.")
        if quantity < 0:
            allocation = lots.allocate_outbound(dict(lots.lock_saleable_lots(connection, *key)), -quantity)
        else:
            allocation = lots.order_restore_allocation(connection, order_id, *key, quantity)
        by_site[key] = (available, allocation)

    movement_ids = change_stock(connection, changes, reason, order_id, capture_movement_ids=True)
    for key, (available, allocation) in by_site.items():
        lots.apply_lots(connection, *key, movement_ids[key], allocation, available)


def _home_center(connection, region):
    centers = connection.execute(text("""
        SELECT warehouse_id, region_id, facility_type FROM warehouse WHERE facility_type IN :kinds
    """).bindparams(bindparam("kinds", expanding=True)), {"kinds": list(CENTERS)}).all()
    if not centers:
        raise ConflictException("재고를 되돌릴 물류센터가 없어요.")
    return min(centers, key=lambda c: _center_rank(region, c[1], c[2], c[0]))[0]


def change_stock(connection, changes, reason, order_id=None, *, operation_id=None, capture_movement_ids=False):
    """재고를 바꾸는 유일한 함수. changes는 (거점 ID, 상품 ID, 증감 수량) 목록이다.

    거점 재고, 상품 총재고, 이동 이력을 같은 연결에서 함께 바꾼다. 호출하는 쪽의 트랜잭션(engine.begin()) 안에서
    불러야 하며, 하나라도 모자라면 ConflictException을 일으켜 그 트랜잭션 전체가 롤백되게 한다.
    교착을 피하려고 상품 총재고를 상품 ID 순서로 먼저 바꾸고, 거점 재고를 (상품 ID, 거점 ID) 순서로 바꾼다.
    """
    if reason not in REASONS:
        raise InvalidRequestException("알 수 없는 재고 변경 사유입니다.")
    deltas = Counter()
    for warehouse_id, product_id, quantity in changes:
        deltas[(int(product_id), str(warehouse_id))] += int(quantity)
    deltas = {key: qty for key, qty in sorted(deltas.items()) if qty}
    if not deltas:
        return
    if shipment_lots.enabled(connection, write=True):
        return shipment_lots.change(
            connection, [(wid, pid, qty) for (pid, wid), qty in deltas.items()],
            reason, order_id, (operation_id or uuid4().hex) if reason == "이동" else None,
        )


    synchronize_lots = (
        order_id is None and operation_id is None and not capture_movement_ids and lot_tables_ready(connection)
    )
    totals = Counter()
    for (product_id, _), qty in deltas.items():
        totals[product_id] += qty
    for product_id, qty in sorted(totals.items()):
        if synchronize_lots and not qty and lots.lock_product(connection, product_id) is None:
            raise InvalidRequestException(f"없는 상품입니다: {product_id}")
        if qty and not _apply(connection, "product_stock", "product_id=:pid", {"pid": product_id}, qty):
            if qty > 0:
                raise InvalidRequestException(f"없는 상품입니다: {product_id}")
            raise ConflictException(f"상품 {product_id}의 재고가 부족해요.")

    for (product_id, warehouse_id), qty in deltas.items():
        where, keys = "warehouse_id=:wid AND product_id=:pid", {"wid": warehouse_id, "pid": product_id}
        if _apply(connection, "warehouse_stock", where, keys, qty):
            continue
        # 행이 없을 때 입고는 새 행으로 넣고, 출고는 재고 부족이다.
        if qty < 0:
            raise ConflictException(f"거점 {warehouse_id}의 상품 {product_id} 재고가 부족해요.")
        if not connection.execute(text("SELECT 1 FROM warehouse WHERE warehouse_id=:wid"), keys).scalar():
            raise InvalidRequestException(f"없는 거점입니다: {warehouse_id}")
        connection.execute(text("""
            INSERT INTO warehouse_stock (warehouse_id, product_id, quantity) VALUES (:wid, :pid, :qty)
        """), {**keys, "qty": qty})

    if operation_id is not None or capture_movement_ids or synchronize_lots:
        statement = text("""
            INSERT INTO stock_movements (warehouse_id, product_id, quantity, reason, order_id, transfer_id)
            VALUES (:wid, :pid, :qty, :reason, :oid, :transfer)
        """)
        movement_ids = {}
        transfer_id = (operation_id or uuid4().hex) if reason == "이동" else None
        for (pid, wid), qty in deltas.items():
            result = connection.execute(statement, {
                "wid": wid, "pid": pid, "qty": qty, "reason": reason, "oid": order_id,
                "transfer": transfer_id,
            })
            movement_ids[(wid, pid)] = result.lastrowid
        if synchronize_lots:
            apply_stock_lots(connection, deltas, reason, movement_ids)
        return movement_ids

    connection.execute(text("""
        INSERT INTO stock_movements (warehouse_id, product_id, quantity, reason, order_id)
        VALUES (:wid, :pid, :qty, :reason, :oid)
    """), [{"wid": wid, "pid": pid, "qty": qty, "reason": reason, "oid": order_id}
           for (pid, wid), qty in deltas.items()])


def _apply(connection, table, where, keys, qty):
    # 수량 칼럼이 UNSIGNED라 차감은 "남은 수량 >= 차감 수량"을 조건으로 걸어 음수 계산을 막는다.
    if qty > 0:
        sql = f"UPDATE {table} SET quantity=quantity+:qty WHERE {where}"
    else:
        sql = f"UPDATE {table} SET quantity=quantity-:qty WHERE {where} AND quantity>=:qty"
    return connection.execute(text(sql), {**keys, "qty": abs(qty)}).rowcount == 1
