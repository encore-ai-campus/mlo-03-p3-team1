"""Shared queries and allocation rules for LOT-backed stock writes."""

from sqlalchemy import text

from ..core.exceptions import ConflictException


def allocate_outbound(available, quantity):
    result = {}
    for lot_id, stock in available.items():
        used = min(stock, quantity)
        if used:
            result[lot_id] = -used
            quantity -= used
        if quantity == 0:
            return result
    raise ConflictException("출고 또는 이동할 LOT 재고가 부족합니다.")


def lock_product(conn, product_id):
    return conn.execute(text("""
        SELECT quantity FROM product_stock WHERE product_id=:pid FOR UPDATE
    """), {"pid": product_id}).scalar_one_or_none()


def lock_stock(conn, warehouse_id, product_id):
    return conn.execute(text("""
        SELECT quantity FROM warehouse_stock
        WHERE warehouse_id=:wid AND product_id=:pid FOR UPDATE
    """), {"wid": warehouse_id, "pid": product_id}).scalar_one_or_none() or 0


def lock_lots(conn, warehouse_id, product_id):
    return conn.execute(text("""
        SELECT lot_id, quantity FROM warehouse_lot_stock
        WHERE warehouse_id=:wid AND product_id=:pid ORDER BY lot_id FOR UPDATE
    """), {"wid": warehouse_id, "pid": product_id}).all()


def lock_saleable_lots(conn, warehouse_id, product_id):
    """Lock saleable balances in FEFO order for a customer order."""
    return conn.execute(text("""
        SELECT s.lot_id, s.quantity FROM warehouse_lot_stock s
        JOIN inventory_lots l ON l.lot_id=s.lot_id AND l.product_id=s.product_id
        WHERE s.warehouse_id=:wid AND s.product_id=:pid AND s.quantity>0
          AND l.date_status IN ('GENERATED','VERIFIED')
          AND (l.expires_on IS NULL OR l.expires_on>=CURRENT_DATE)
        ORDER BY CASE WHEN l.expires_on IS NULL THEN 1 ELSE 0 END,
                 l.expires_on, l.received_on, s.lot_id
        FOR UPDATE
    """), {"wid": warehouse_id, "pid": product_id}).all()


def create_unknown_lot(conn, product_id, lot_code):
    result = conn.execute(text("""
        INSERT INTO inventory_lots (product_id, lot_code, received_on, date_status)
        VALUES (:pid, :lot_code, CURRENT_DATE, 'UNKNOWN')
    """), {"pid": product_id, "lot_code": lot_code})
    return result.lastrowid


def apply_lots(conn, warehouse_id, product_id, movement_id, quantities, existing):
    for lot_id, delta in quantities.items():
        params = {"wid": warehouse_id, "pid": product_id, "lot": lot_id,
                  "mid": movement_id, "delta": delta, "required": max(-delta, 0)}
        if lot_id in existing:
            result = conn.execute(text("""
                UPDATE warehouse_lot_stock SET quantity=quantity + :delta
                WHERE warehouse_id=:wid AND product_id=:pid AND lot_id=:lot AND quantity>=:required
            """), params)
            if result.rowcount != 1:
                raise ConflictException("LOT 재고가 부족합니다.")
        else:
            conn.execute(text("""
                INSERT INTO warehouse_lot_stock (warehouse_id, product_id, lot_id, quantity)
                VALUES (:wid, :pid, :lot, :delta)
            """), params)
        conn.execute(text("""
            INSERT INTO stock_lot_movements (movement_id, product_id, lot_id, quantity)
            VALUES (:mid, :pid, :lot, :delta)
        """), params)


def order_restore_allocation(conn, order_id, warehouse_id, product_id, quantity):
    rows = conn.execute(text('''
        SELECT lots.lot_id, -SUM(lots.quantity) AS outstanding
        FROM stock_lot_movements lots
        JOIN stock_movements movement ON movement.movement_id=lots.movement_id
        WHERE movement.order_id=:oid AND movement.warehouse_id=:wid AND lots.product_id=:pid
        GROUP BY lots.lot_id HAVING SUM(lots.quantity)<0
        ORDER BY lots.lot_id
    '''), {"oid": order_id, "wid": warehouse_id, "pid": product_id}).all()
    allocation = {lot_id: int(outstanding) for lot_id, outstanding in rows}
    missing = quantity - sum(allocation.values())
    if missing < 0:
        raise ConflictException("주문 복구량과 LOT 출고 이력이 일치하지 않습니다.")
    if missing:
        # LOT 이력이 없는 이전 출고는 실제 번호·사용기한을 알 수 없는 별도 LOT로 보존한다.
        lot_code = f"RETURN-{order_id}-{warehouse_id}"
        allocation[create_unknown_lot(conn, product_id, lot_code)] = missing
    return allocation
