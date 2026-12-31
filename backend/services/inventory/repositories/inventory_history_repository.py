# 재고 이동 이력(stock_movements) 조회 SQL입니다. 재고 변경은 common.stock.ledger.change_stock만 합니다.
from sqlalchemy import bindparam, text

from common.stock.shipment_lots import movement_history, site_balances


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
    where, params = [], {"limit": limit, "offset": offset}
    for column, value in (("warehouse_id", warehouse_id), ("product_id", product_id),
                          ("reason", reason), ("order_id", order_id)):
        if value is not None:
            where.append(f"m.{column}=:{column}")
            params[column] = value
    return connection.execute(text(f"""
        SELECT m.movement_id, m.created_at, m.warehouse_id, w.name AS warehouse_name,
               m.product_id, p.product_name, m.quantity, m.reason, m.order_id, m.transfer_id
        FROM {movement_history(connection)} m
        LEFT JOIN warehouse w ON w.warehouse_id = m.warehouse_id
        LEFT JOIN products p ON p.product_id = m.product_id
        {"WHERE " + " AND ".join(where) if where else ""}
        ORDER BY m.movement_id DESC LIMIT :limit OFFSET :offset
    """), params).mappings().all()
