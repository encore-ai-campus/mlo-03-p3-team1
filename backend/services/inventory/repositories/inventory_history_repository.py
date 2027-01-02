# 재고 이동 이력(stock_movements) 조회 SQL입니다. 재고 변경은 common.stock.ledger.change_stock만 합니다.
from sqlalchemy import bindparam, text

from common.stock import shipment_lots
from common.stock.shipment_lots import site_balances


def facility(connection, warehouse_id):
    """거점 유형(facility_type). 없는 거점이면 None."""
    return connection.execute(text("SELECT facility_type FROM warehouse WHERE warehouse_id=:wid"),
                              {"wid": warehouse_id}).scalar()


def stocks(connection, pairs):
    """(거점 ID, 상품 ID) 목록의 현재 거점 재고."""
    if not pairs:
        return {}
    rows = connection.execute(text(f"""
        SELECT warehouse_id, product_id, quantity FROM {site_balances(connection)} ws
        WHERE warehouse_id IN :wids AND product_id IN :pids
    """).bindparams(bindparam("wids", expanding=True), bindparam("pids", expanding=True)),
        {"wids": sorted({w for w, _ in pairs}), "pids": sorted({p for _, p in pairs})}).all()
    return {(w, int(p)): int(q) for w, p, q in rows}


def movements(connection, warehouse_id=None, product_id=None, reason=None, order_id=None, limit=50, offset=0):
    """최근 이력부터. 거점·상품·사유·주문으로 거를 수 있다."""
    params = {"limit": limit, "offset": offset, "top": limit + offset}
    filters = {"warehouse_id": warehouse_id, "product_id": product_id, "reason": reason, "order_id": order_id}
    conditions = [f"{column}=:{column}" for column, value in filters.items() if value is not None]
    params.update((column, value) for column, value in filters.items() if value is not None)
    return connection.execute(text(f"""
        SELECT m.movement_id, m.created_at, m.warehouse_id, w.name AS warehouse_name,
               m.product_id, p.product_name, m.quantity, m.reason, m.order_id, m.transfer_id
        FROM ({_recent_movements(shipment_lots.enabled(connection), conditions)}) m
        LEFT JOIN warehouse w ON w.warehouse_id = m.warehouse_id
        LEFT JOIN products p ON p.product_id = m.product_id
        ORDER BY m.movement_id DESC LIMIT :limit OFFSET :offset
    """), params).mappings().all()


def _recent_movements(lots_enabled, conditions):
    """조건에 맞는 최근 이력을 앞에서 :top건까지만 읽는 SQL.

    거점 하나의 이력이 수만 건이고 본문이 디스크에 흩어져 있어, 번호만 먼저 골라 건수를 자른 뒤 본문을 읽는다.
    """
    where = "WHERE " + " AND ".join(conditions) if conditions else ""
    recent = f"""
        SELECT s.movement_id, s.created_at, s.warehouse_id, s.product_id, s.quantity, s.reason, s.order_id, s.transfer_id
        FROM (SELECT movement_id FROM stock_movements {where} ORDER BY movement_id DESC LIMIT :top) ids
        JOIN stock_movements s ON s.movement_id = ids.movement_id"""
    if not lots_enabled:
        return recent
    # 한 이력이 여러 LOT로 나뉘어 있어 번호별로 합친다. (common.stock.shipment_lots.movement_history와 같은 모양)
    return f"""{recent}
        UNION ALL
        SELECT * FROM (
            SELECT movement_id, occurred_at, warehouse_id, product_id, SUM(quantity), reason, order_id, transfer_id
            FROM stock_lot_movements WHERE {" AND ".join(["warehouse_id IS NOT NULL", *conditions])}
            GROUP BY movement_id, occurred_at, warehouse_id, product_id, reason, order_id, transfer_id
            ORDER BY movement_id DESC LIMIT :top) lots"""
