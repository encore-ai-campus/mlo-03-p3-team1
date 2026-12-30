"""SQL for the administrator LOT transaction."""

import json

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from common.core.exceptions import ConflictException


def claim_operation(conn, request_id, payload):
    try:
        with conn.begin_nested():
            conn.execute(text("""
                INSERT INTO inventory_admin_operations (request_id, request_json)
                VALUES (:id, :payload)
            """), {"id": request_id, "payload": json.dumps(payload)})
    except IntegrityError:
        existing = conn.execute(text("""
            SELECT request_json, result_json FROM inventory_admin_operations
            WHERE request_id=:id FOR UPDATE
        """), {"id": request_id}).one_or_none()
        if existing is None:
            raise
        if json.loads(existing.request_json) != payload:
            raise ConflictException("이미 사용된 요청 ID입니다.")
        return json.loads(existing.result_json)
    return None


def complete_operation(conn, request_id, result):
    conn.execute(text("""
        UPDATE inventory_admin_operations SET result_json=:result WHERE request_id=:id
    """), {"id": request_id, "result": json.dumps(result, ensure_ascii=False)})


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


def receive_lot(conn, product_id, operation_id):
    result = conn.execute(text("""
        INSERT INTO inventory_lots (product_id, lot_code, received_on, date_status)
        VALUES (:pid, :lot_code, CURRENT_DATE, 'UNKNOWN')
    """), {"pid": product_id, "lot_code": f"ADMIN-{operation_id}"})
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
