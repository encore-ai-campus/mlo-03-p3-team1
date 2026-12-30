# 출고 작업 목록과 상품별 LOT를 읽습니다. 상태를 바꾸는 SQL은 common/shipment/workflow.py에만 둡니다.
from collections import defaultdict

from sqlalchemy import bindparam, text

SELECT = """
    SELECT s.shipment_id, s.order_id, s.warehouse_id, w.name AS warehouse_name, s.status, s.status_changed_at,
           s.item_count, s.total_quantity, s.promised_ship_at, s.created_at, s.claimed_by, s.claimed_until
    FROM shipments s LEFT JOIN warehouse w ON w.warehouse_id=s.warehouse_id
"""
UNSHIPPED = ("REQUESTED", "PICKING", "PICKED", "PACKING", "PACKED")


def find_shipments(connection, *, warehouse_id=None, status=None, limit=50, offset=0):
    """status가 없으면 아직 출고하지 않은 작업을 오래된 순서로, 출고·취소한 작업은 최근 순서로 돌려준다."""
    statuses = (status,) if status else UNSHIPPED
    order = "ASC" if statuses[0] in UNSHIPPED else "DESC"
    where = " AND s.warehouse_id=:warehouse" if warehouse_id else ""
    query = text(f"{SELECT} WHERE s.status IN :statuses{where} ORDER BY s.shipment_id {order} LIMIT :limit OFFSET :offset")
    return _with_items(connection, connection.execute(
        query.bindparams(bindparam("statuses", expanding=True)),
        {"statuses": statuses, "warehouse": warehouse_id, "limit": limit, "offset": offset}).mappings().all())


def find_shipment(connection, shipment_id):
    rows = connection.execute(text(f"{SELECT} WHERE s.shipment_id=:sid"), {"sid": shipment_id}).mappings().all()
    return next(iter(_with_items(connection, rows)), None)


def find_switch_change(connection, key):
    return connection.execute(text("""
        SELECT s.updated_at, a.name AS updated_by FROM logistics_settings s
        LEFT JOIN admin_users a ON a.admin_id=s.updated_by WHERE s.setting_key=:key
    """), {"key": key}).mappings().first()


def _with_items(connection, shipments):
    if not shipments:
        return []
    items = defaultdict(list)
    for row in connection.execute(text("""
        SELECT i.shipment_id, i.product_id, p.product_name, i.quantity, i.lot_id, l.lot_code, l.expires_on
        FROM shipment_items i LEFT JOIN products p ON p.product_id=i.product_id
        LEFT JOIN inventory_lots l ON l.lot_id=i.lot_id
        WHERE i.shipment_id IN :ids ORDER BY i.shipment_id, i.line_no
    """).bindparams(bindparam("ids", expanding=True)), {"ids": [s["shipment_id"] for s in shipments]}).mappings():
        items[row["shipment_id"]].append(row)
    return [{**shipment, "items": items[shipment["shipment_id"]]} for shipment in shipments]
