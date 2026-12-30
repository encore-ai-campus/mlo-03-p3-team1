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
