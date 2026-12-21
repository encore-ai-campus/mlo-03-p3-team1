# 주문 및 주문 상세 관련 SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
# 주문 단계는 0 접수, 1 준비, 2 배송, 3 완료이며 앞으로만 진행합니다.
from sqlalchemy import text

FINAL_STAGE = 3

# 취소·반품·교환 클레임이 있는 주문은 단계를 진행하지 않는다.
_CLAIM = """EXISTS (SELECT 1 FROM order_claims c
              WHERE c.user_id=o.user_id AND c.order_id=o.order_id)"""
_NO_CLAIM = "NOT " + _CLAIM


def progress_by_elapsed_time(connection, interval_seconds, user_id=None):
    # 접수 시각부터 지난 시간으로 도달해야 할 단계를 계산하고, 현재 단계보다 높을 때만 올린다.
    # 관리자가 수동으로 앞당긴 단계는 낮추지 않는다.
    if interval_seconds <= 0:
        return 0
    target = f"LEAST({FINAL_STAGE}, FLOOR(TIMESTAMPDIFF(SECOND, o.created_at, NOW()) / :interval))"
    owner = "AND o.user_id=:uid" if user_id is not None else ""
    return connection.execute(text(f"""
        UPDATE orders o SET o.stage={target}
        WHERE o.stage<{FINAL_STAGE} AND o.stage<{target} AND {_NO_CLAIM} {owner}
    """), {"interval": interval_seconds, "uid": user_id}).rowcount


def find_orders(connection, stage=None, limit=50, offset=0):
    stage_filter = "WHERE o.stage=:stage" if stage is not None else ""
    return [dict(row) for row in connection.execute(text(f"""
        SELECT o.order_id, o.user_id, u.email, o.created_at, o.stage, o.amount, o.recipient,
               c.claim_type,
               (SELECT COALESCE(SUM(i.quantity), 0) FROM order_items i
                WHERE i.user_id=o.user_id AND i.order_id=o.order_id) AS item_count
        FROM orders o
        JOIN users u ON u.user_id=o.user_id
        LEFT JOIN order_claims c ON c.user_id=o.user_id AND c.order_id=o.order_id
        {stage_filter}
        ORDER BY o.order_id DESC
        LIMIT :limit OFFSET :offset
    """), {"stage": stage, "limit": limit, "offset": offset}).mappings()]


def find_order_state(connection, order_id):
    return connection.execute(text(f"""
        SELECT o.stage, {_CLAIM} AS claimed FROM orders o
        WHERE o.order_id=:oid FOR UPDATE
    """), {"oid": order_id}).mappings().first()


def advance_one_stage(connection, order_id, expected_stage):
    # 화면에서 본 단계와 현재 단계가 같을 때만 한 단계 올려 중복 클릭과 동시 변경을 막는다.
    return connection.execute(text(f"""
        UPDATE orders o SET o.stage=o.stage+1
        WHERE o.order_id=:oid AND o.stage=:expected AND o.stage<{FINAL_STAGE} AND {_NO_CLAIM}
    """), {"oid": order_id, "expected": expected_stage}).rowcount
