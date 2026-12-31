# 주문 및 주문 상세 관련 SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
# 주문 단계는 0 접수, 1 준비, 2 배송, 3 완료이며 앞으로만 진행합니다.
from sqlalchemy import text

from common.order_progress import CLAIM_EXISTS, FINAL_STAGE, NO_CLAIM, SHIPMENT_EXISTS
from common.stock import ledger, shipment_lots


def find_orders(connection, stage=None, limit=50, offset=0, claim_status=None):
    # 전체 주문을 연결한 뒤 정렬하면 몇 초가 걸리므로, 화면에 보일 주문 번호를 먼저 고르고 나머지 정보를 연결한다.
    filters = []
    if stage is not None:
        filters.append("o.stage=:stage")
    if claim_status is not None:
        filters.append("pc.status=:claim_status")
    claims = "" if claim_status is None else "JOIN order_claims pc ON pc.user_id=o.user_id AND pc.order_id=o.order_id"
    where = "WHERE " + " AND ".join(filters) if filters else ""
    center = "COALESCE(s.warehouse_id, sm.warehouse_id)" if shipment_lots.enabled(connection) else "sm.warehouse_id"
    return [dict(row) for row in connection.execute(text(f"""
        SELECT o.order_id, o.user_id, u.email, o.created_at, o.stage, o.amount, o.recipient,
               {center} AS fulfillment_center_id,
               w.name AS fulfillment_center_name,
               c.claim_type, c.status AS claim_status, s.status AS shipment_status,
               (SELECT COALESCE(SUM(i.quantity), 0) FROM order_items i
                WHERE i.user_id=o.user_id AND i.order_id=o.order_id) AS item_count
        FROM (
            SELECT o.order_id FROM orders o {claims} {where}
            ORDER BY o.order_id DESC
            LIMIT :limit OFFSET :offset
        ) page
        JOIN orders o ON o.order_id=page.order_id
        JOIN users u ON u.user_id=o.user_id
        LEFT JOIN stock_movements sm ON sm.movement_id = (
            SELECT MIN(m.movement_id) FROM stock_movements m
            WHERE m.order_id=o.order_id AND m.reason='주문 출고' AND m.quantity < 0
        )
        LEFT JOIN shipments s ON s.order_id=o.order_id
        LEFT JOIN warehouse w ON w.warehouse_id={center}
        LEFT JOIN order_claims c ON c.user_id=o.user_id AND c.order_id=o.order_id
        ORDER BY o.order_id DESC
    """), {"stage": stage, "claim_status": claim_status, "limit": limit, "offset": offset}).mappings()]


def find_order_state(connection, order_id):
    return connection.execute(text(f"""
        SELECT o.stage, {CLAIM_EXISTS} AS claimed, {SHIPMENT_EXISTS} AS has_shipment FROM orders o
        WHERE o.order_id=:oid FOR UPDATE
    """), {"oid": order_id}).mappings().first()


def advance_one_stage(connection, order_id, expected_stage):
    # 화면에서 본 단계와 현재 단계가 같을 때만 한 단계 올려 중복 클릭과 동시 변경을 막는다.
    return connection.execute(text(f"""
        UPDATE orders o SET o.stage=o.stage+1
        WHERE o.order_id=:oid AND o.stage=:expected AND o.stage<{FINAL_STAGE} AND {NO_CLAIM}
    """), {"oid": order_id, "expected": expected_stage}).rowcount


def find_claim(connection, order_id):
    # 처리할 클레임을 잠가 두 관리자가 동시에 처리하지 못하게 한다. 주문번호는 전체에서 고유하다.
    return connection.execute(text("""
        SELECT claim_type, status FROM order_claims WHERE order_id=:oid FOR UPDATE
    """), {"oid": order_id}).mappings().first()


def resolve_claim(connection, order_id, status):
    # 신청 상태일 때만 완료·거절로 바꾼다.
    return connection.execute(text("""
        UPDATE order_claims SET status=:status, processed_at=CURRENT_TIMESTAMP
        WHERE order_id=:oid AND status='신청'
    """), {"oid": order_id, "status": status}).rowcount


def restore_stock(connection, order_id, reason):
    # 주문으로 나간 재고를 출고한 물류센터로 되돌린다. 주문 취소(취소 복구)와 반품 완료(반품 복구) 때 한 번만 호출한다.
    ledger.restore_order(connection, order_id, reason)


def refund_payment(connection, order_id):
    # 모의 결제를 환불 처리한다. 이미 환불된 결제는 그대로 둔다.
    connection.execute(text("""
        UPDATE order_payments SET refunded_at=CURRENT_TIMESTAMP
        WHERE order_id=:oid AND refunded_at IS NULL
    """), {"oid": order_id})
