# 출고 작업의 생성, 상태 변경, 취소입니다. 상태, 고객에게 보이는 주문 단계, 이벤트를 한 트랜잭션에서 함께 바꿉니다.
# 호출하는 쪽의 트랜잭션(engine.begin()) 안에서 불러야 합니다. 재고는 결제할 때 이미 차감했으므로 건드리지 않습니다.
# 교착을 피하려고 주문 → 출고 작업 → 재고 순서로 잠급니다.
import json
import logging
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from sqlalchemy import text

from ..core.exceptions import ConflictException, NotFoundException
from . import settings

logger = logging.getLogger(__name__)

# 상태는 이 순서로만 진행한다. 건너뛰거나 되돌릴 수 없다.
FLOW = ("REQUESTED", "PICKING", "PICKED", "PACKING", "PACKED", "SHIPPED", "DELIVERED")
CANCELED = "CANCELED"
CREATED_EVENT, CANCELED_EVENT = "ORDER_CREATED", "ORDER_CANCELED"
# 이벤트 → (바뀐 뒤 상태, 고객에게 보이는 주문 단계)
STEPS = {
    "PICKING_STARTED": ("PICKING", 1),
    "PICKING_COMPLETED": ("PICKED", 1),
    "PACKING_STARTED": ("PACKING", 1),
    "PACKING_COMPLETED": ("PACKED", 1),
    "SHIPPING_COMPLETED": ("SHIPPED", 2),
    "DELIVERY_COMPLETED": ("DELIVERED", 3),
}
# 관리자가 3D 창고에서 작업을 맡는 시간. 작업할 때마다 다시 늘어난다.
CLAIM_TIME = timedelta(minutes=2)
LOT_EVENTS = (CREATED_EVENT, "PICKING_COMPLETED")


def create(connection, order_id, warehouse_id, need, *, lines=None):
    """결제한 주문의 출고 작업을 만든다. need는 상품 ID → 수량이고, 재고 차감 뒤에 불러야 배정된 LOT를 찾는다."""
    now = utc_now()
    if lines is None:
        lines = _item_lines(connection, order_id, need)
    shipment = {
        "order_id": order_id, "warehouse_id": warehouse_id, "status": FLOW[0], "now": now,
        "item_count": len(need), "total_quantity": sum(need.values()),
        "promised_ship_at": now + timedelta(hours=settings.promised_hours(connection)),
    }
    shipment["shipment_id"] = connection.execute(text("""
        INSERT INTO shipments (order_id, warehouse_id, status, status_changed_at, item_count, total_quantity,
                               promised_ship_at, created_at)
        VALUES (:order_id, :warehouse_id, :status, :now, :item_count, :total_quantity, :promised_ship_at, :now)
    """), shipment).lastrowid
    connection.execute(text("""
        INSERT INTO shipment_items (shipment_id, line_no, product_id, lot_id, quantity)
        VALUES (:shipment_id, :line_no, :product_id, :lot_id, :quantity)
    """), [{"shipment_id": shipment["shipment_id"], "line_no": number, **line}
           for number, line in enumerate(lines, start=1)])
    saved = connection.execute(text("SELECT SUM(quantity) FROM shipment_items WHERE shipment_id=:sid"),
                               {"sid": shipment["shipment_id"]}).scalar()
    if saved is None or int(saved) != shipment["total_quantity"]:
        _stop(order_id, "SHIPMENT_QUANTITY_MISMATCH", f"총수량 {shipment['total_quantity']}, 피킹 수량 {saved}")
    _record(connection, shipment, CREATED_EVENT, now, lines=lines)
    return shipment["shipment_id"]


def advance(connection, shipment_id, event_type, worker_id, available_workers=None, admin_id=None):
    """다음 작업으로 넘긴다. 이미 처리된 작업을 다시 보내면 아무것도 바꾸지 않고 False를 돌려준다.

    admin_id가 있으면 그 관리자가 맡은 작업만, 없으면(자동 작업자) 아무도 맡지 않은 작업만 처리한다.
    """
    if event_type not in STEPS:
        raise ConflictException("알 수 없는 출고 작업입니다.", "SHIPMENT_STEP_INVALID")
    order_id = connection.execute(text("SELECT order_id FROM shipments WHERE shipment_id=:sid"),
                                  {"sid": shipment_id}).scalar()
    if order_id is None:
        raise NotFoundException("출고 작업을 찾을 수 없습니다.", "SHIPMENT_NOT_FOUND")
    # 주문 취소와 같은 순서로 잠가 둘 중 하나만 성공하게 한다. 탈퇴로 주문이 지워졌으면 출고 작업만 잠근다.
    connection.execute(text("SELECT stage FROM orders WHERE order_id=:oid FOR UPDATE"), {"oid": order_id}).scalar()
    shipment = _lock(connection, shipment_id)
    if shipment["status"] == CANCELED:
        raise ConflictException("취소된 출고 작업입니다.", "SHIPMENT_CANCELED")
    status, stage = STEPS[event_type]
    current, target = FLOW.index(shipment["status"]), FLOW.index(status)
    if current >= target:
        return False
    if current != target - 1:
        raise ConflictException("앞 단계의 작업을 먼저 끝내야 합니다.", "SHIPMENT_STEP_INVALID")
    now = utc_now()
    holder = shipment["claimed_by"] if shipment["claimed_until"] and as_datetime(shipment["claimed_until"]) > now else None
    if admin_id is None and holder is not None:
        raise ConflictException("관리자가 처리 중인 출고 작업입니다.", "SHIPMENT_CLAIMED")
    if admin_id is not None and holder != admin_id:
        raise ConflictException("맡은 시간이 지났거나 맡지 않은 출고 작업입니다. 다시 맡아 주세요.", "SHIPMENT_NOT_CLAIMED")
    _change_status(connection, shipment_id, status, now)
    connection.execute(text("UPDATE orders SET stage=:stage WHERE order_id=:oid AND stage<:stage"),
                       {"stage": stage, "oid": order_id})
    if admin_id is not None:
        # 출고까지 끝나면 놓아 주고, 그전에는 맡은 시간을 늘린다.
        done = status == "SHIPPED"
        connection.execute(text("UPDATE shipments SET claimed_by=:admin, claimed_until=:until WHERE shipment_id=:sid"),
                           {"admin": None if done else admin_id, "until": None if done else now + CLAIM_TIME,
                            "sid": shipment_id})
    _record(connection, shipment, event_type, now, worker_id=worker_id, available_workers=available_workers)
    return True


def claim(connection, warehouse_id, admin_id):
    """관리자가 이 센터에서 처리할 작업 하나를 맡는다. 이미 맡은 작업이 있으면 시간을 늘린다. 없으면 None."""
    now = utc_now()
    values = {"warehouse": warehouse_id, "admin": admin_id, "now": now, "until": now + CLAIM_TIME}
    own = connection.execute(text("""
        SELECT shipment_id FROM shipments
        WHERE status IN ('REQUESTED','PICKING','PICKED','PACKING','PACKED') AND warehouse_id=:warehouse
          AND claimed_by=:admin AND claimed_until>:now ORDER BY shipment_id LIMIT 1
    """), values).scalar()
    if own is not None:
        extended = connection.execute(text("""
            UPDATE shipments SET claimed_until=:until
            WHERE shipment_id=:sid AND claimed_by=:admin AND claimed_until>:now AND status NOT IN ('SHIPPED','DELIVERED','CANCELED')
        """), {**values, "sid": own}).rowcount
        if extended:
            return own
    # 자동 작업자가 하는 중인 작업은 뺏지 않는다. 피킹 전 대기 시간은 고객의 취소 시간이므로 관리자도 지킨다.
    values["ready"] = now - timedelta(minutes=settings.minutes(connection)["wait"])
    free = """status IN ('REQUESTED','PICKED','PACKED') AND (claimed_until IS NULL OR claimed_until<=:now)
              AND (status<>'REQUESTED' OR status_changed_at<=:ready)"""
    candidates = connection.execute(text(f"""
        SELECT shipment_id FROM shipments WHERE warehouse_id=:warehouse AND {free} ORDER BY shipment_id LIMIT 10
    """), values).scalars().all()
    for shipment_id in candidates:
        # 고른 뒤 다른 관리자나 자동 작업자가 먼저 가져갔으면 조건이 맞지 않아 다음 작업으로 넘어간다.
        if connection.execute(text(f"UPDATE shipments SET claimed_by=:admin, claimed_until=:until WHERE shipment_id=:sid AND {free}"),
                              {**values, "sid": shipment_id}).rowcount:
            return shipment_id
    return None


def cancel(connection, order_id):
    """고객의 주문 취소와 함께 출고 작업을 취소한다. 피킹을 시작하기 전에만 할 수 있다.

    주문 행을 먼저 잠근 뒤 부른다. 출고 작업이 없는 주문이면 False를 돌려주고, 기존 취소 기준을 따른다.
    """
    # 없는 행을 잠그면 빈 구간이 잠겨 다른 결제를 막을 수 있으므로, 번호를 먼저 찾고 기본 키로 잠근다.
    shipment_id = connection.execute(text("SELECT shipment_id FROM shipments WHERE order_id=:oid"),
                                     {"oid": order_id}).scalar()
    if shipment_id is None:
        return False
    shipment = _lock(connection, shipment_id)
    if shipment["status"] == CANCELED:
        return False
    if shipment["status"] != FLOW[0]:
        raise ConflictException("상품 준비를 시작해 직접 취소할 수 없어요. 1:1 문의로 알려 주세요.", "SHIPMENT_STARTED")
    now = utc_now()
    _change_status(connection, shipment_id, CANCELED, now)
    _record(connection, shipment, CANCELED_EVENT, now)
    return True


def utc_now():
    # MariaDB DATETIME에는 시간대가 없어 UTC 값을 시간대 없이 저장한다.
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _lock(connection, shipment_id):
    return dict(connection.execute(text("""
        SELECT shipment_id, order_id, warehouse_id, status, item_count, total_quantity, promised_ship_at,
               claimed_by, claimed_until
        FROM shipments WHERE shipment_id=:sid FOR UPDATE
    """), {"sid": shipment_id}).mappings().one())


def _change_status(connection, shipment_id, status, now):
    connection.execute(text("""
        UPDATE shipments SET status=:status, status_changed_at=:now WHERE shipment_id=:sid
    """), {"status": status, "now": now, "sid": shipment_id})


def _item_lines(connection, order_id, need):
    """피킹할 상품·LOT·수량. LOT를 추적하는 주문은 상품마다 배정 합계가 주문 수량과 같아야 한다."""
    lots = defaultdict(list)
    for product_id, lot_id, quantity in connection.execute(text("""
        SELECT l.product_id, l.lot_id, -SUM(l.quantity) FROM stock_movements m
        JOIN stock_lot_movements l ON l.movement_id=m.movement_id
        WHERE m.order_id=:oid AND m.reason='주문 출고'
        GROUP BY l.product_id, l.lot_id ORDER BY l.product_id, l.lot_id
    """), {"oid": order_id}):
        lots[product_id].append((lot_id, int(quantity)))
    # 추적이 꺼져 있고 이력도 없으면 LOT 없이 한 줄로 만든다. 한 상품이라도 이력이 있으면 추적한 주문이다.
    if not lots and not _lot_tracking_enabled():
        return [{"product_id": product_id, "lot_id": None, "quantity": quantity}
                for product_id, quantity in sorted(need.items())]
    allocated = {product_id: sum(quantity for _, quantity in rows) for product_id, rows in lots.items()}
    missing = sorted(set(need) - set(allocated))
    if missing:
        _stop(order_id, "SHIPMENT_LOT_MISSING", f"LOT 배정이 없는 상품 {missing}")
    if allocated != need:
        _stop(order_id, "SHIPMENT_LOT_MISMATCH", f"주문 수량 {need}, LOT 배정 {allocated}")
    return [{"product_id": product_id, "lot_id": lot_id, "quantity": quantity}
            for product_id in sorted(lots) for lot_id, quantity in lots[product_id]]


def _lot_tracking_enabled():
    # 재고 원장(common/stock/ledger.py)과 같은 환경변수를 같은 방법으로 읽는다.
    return os.getenv("ORDER_LOT_TRACKING_ENABLED", "").lower() == "true"


def _stop(order_id, code, detail):
    # 결제 트랜잭션 전체가 롤백되므로 원인은 로그로 남긴다.
    logger.error("출고 작업 생성 중단 order_id=%s code=%s %s", order_id, code, detail)
    raise ConflictException("출고 준비 중 문제가 생겨 결제하지 않았어요. 잠시 후 다시 시도해 주세요.", code)


def _saved_lines(connection, shipment_id):
    return connection.execute(text("""
        SELECT product_id, lot_id, quantity FROM shipment_items WHERE shipment_id=:sid ORDER BY line_no
    """), {"sid": shipment_id}).mappings().all()


def as_datetime(value):
    # SQLite(테스트)는 시각을 문자열로 돌려준다.
    return datetime.fromisoformat(value) if isinstance(value, str) else value


def _utc_text(value):
    return as_datetime(value).replace(tzinfo=timezone.utc).isoformat(timespec="microseconds")


def _record(connection, shipment, event_type, now, *, worker_id=None, available_workers=None, lines=None):
    event_id = str(uuid4())
    body = {
        "schema_version": 1, "event_id": event_id, "event_type": event_type, "event_time": _utc_text(now),
        "order_id": shipment["order_id"], "shipment_id": shipment["shipment_id"],
        "warehouse_id": shipment["warehouse_id"], "worker_id": worker_id,
        "item_count": shipment["item_count"], "total_quantity": shipment["total_quantity"],
        "available_workers": available_workers, "promised_ship_at": _utc_text(shipment["promised_ship_at"]),
    }
    if event_type in LOT_EVENTS:
        lines = lines if lines is not None else _saved_lines(connection, shipment["shipment_id"])
        body["lots"] = [dict(line) for line in lines if line["lot_id"] is not None]
    connection.execute(text("""
        INSERT INTO logistics_outbox (id, aggregatetype, aggregateid, type, payload, created_at)
        VALUES (:id, 'shipment', :shipment_id, :type, :payload, :now)
    """), {"id": event_id, "shipment_id": str(shipment["shipment_id"]), "type": event_type,
           "payload": json.dumps(body, ensure_ascii=False), "now": now})
