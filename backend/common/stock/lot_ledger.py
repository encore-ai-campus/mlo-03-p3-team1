from collections import defaultdict

from sqlalchemy import inspect, text

from ..core.exceptions import ConflictException


def lot_tables_ready(connection):
    return inspect(connection).has_table("warehouse_lot_stock")


def lock_lots(conn, warehouse_id, product_id):
    return dict(conn.execute(text("""
        SELECT lot_id, quantity FROM warehouse_lot_stock
        WHERE warehouse_id=:wid AND product_id=:pid ORDER BY lot_id FOR UPDATE
    """), {"wid": warehouse_id, "pid": product_id}).all())


def allocate_outbound(available, quantity):
    result = {}
    for lot_id, stock in available.items():
        used = min(stock, quantity)
        if used:
            result[lot_id] = -used
            quantity -= used
        if not quantity:
            return result
    raise ConflictException("출고 또는 이동할 LOT 재고가 부족합니다.")


def create_unknown_lot(conn, product_id, lot_code):
    return conn.execute(text("""
        INSERT INTO inventory_lots (product_id, lot_code, received_on, date_status)
        VALUES (:pid, :code, CURRENT_DATE, 'UNKNOWN')
    """), {"pid": product_id, "code": lot_code}).lastrowid


def apply_lots(conn, warehouse_id, product_id, movement_id, quantities, existing):
    for lot_id, delta in quantities.items():
        params = {"wid": warehouse_id, "pid": product_id, "lot": lot_id,
                  "mid": movement_id, "delta": delta, "required": max(-delta, 0)}
        if lot_id in existing:
            changed = conn.execute(text("""
                UPDATE warehouse_lot_stock SET quantity=quantity + :delta
                WHERE warehouse_id=:wid AND product_id=:pid AND lot_id=:lot AND quantity>=:required
            """), params).rowcount
            if changed != 1:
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


def _restorable_lots(conn, warehouse_id, product_id, order_id):
    return conn.execute(text("""
        SELECT lm.lot_id, -SUM(lm.quantity) AS quantity
        FROM stock_movements AS m JOIN stock_lot_movements AS lm USING (movement_id)
        WHERE m.order_id=:oid AND m.warehouse_id=:wid AND m.product_id=:pid
        GROUP BY lm.lot_id HAVING SUM(lm.quantity)<0 ORDER BY lm.lot_id
    """), {"oid": order_id, "wid": warehouse_id, "pid": product_id}).all()


def apply_stock_lots(conn, deltas, reason, order_id, movement_ids):
    """Project already-locked aggregate changes into LOT holdings in the same transaction."""
    held = {}
    allocations = {}
    transfers = defaultdict(lambda: defaultdict(int))
    for (product_id, warehouse_id), delta in deltas.items():
        key = (warehouse_id, product_id)
        stock_after = conn.execute(text("""
            SELECT quantity FROM warehouse_stock WHERE warehouse_id=:wid AND product_id=:pid FOR UPDATE
        """), {"wid": warehouse_id, "pid": product_id}).scalar_one()
        held[key] = lock_lots(conn, warehouse_id, product_id)
        if sum(held[key].values()) != stock_after - delta:
            raise ConflictException(f"{warehouse_id}의 상품 {product_id} 재고와 LOT 합계가 일치하지 않습니다.")
        if delta < 0:
            allocations[key] = allocate_outbound(held[key], -delta)
            if reason == "이동":
                for lot_id, used in allocations[key].items():
                    transfers[product_id][lot_id] -= used

    for (product_id, warehouse_id), delta in deltas.items():
        key = (warehouse_id, product_id)
        movement_id = movement_ids[key]
        if delta > 0:
            remaining = delta
            allocated = {}
            if reason == "이동":
                allocated = {lot_id: -used for lot_id, used in
                             allocate_outbound(transfers[product_id], delta).items()}
                for lot_id, quantity in allocated.items():
                    transfers[product_id][lot_id] -= quantity
                remaining = 0
            elif order_id is not None and reason in ("반품 복구", "취소 복구"):
                for lot_id, quantity in _restorable_lots(conn, warehouse_id, product_id, order_id):
                    used = min(int(quantity), remaining)
                    if used:
                        allocated[lot_id] = used
                        remaining -= used
                    if not remaining:
                        break
            if remaining:
                allocated[create_unknown_lot(conn, product_id, f"LEDGER-{movement_id}")] = remaining
            allocations[key] = allocated
        apply_lots(conn, warehouse_id, product_id, movement_id, allocations[key], held[key])

    if any(quantity for lots in transfers.values() for quantity in lots.values()):
        raise ConflictException("이동 출고와 입고 수량이 일치하지 않습니다.")
