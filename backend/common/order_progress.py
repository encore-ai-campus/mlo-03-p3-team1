# 주문 단계의 기준값과 시간 경과에 따른 자동 진행입니다. 회원 요청과 관리자 주문 관리가 함께 씁니다.
# 주문 단계는 0 접수, 1 준비, 2 배송, 3 완료이며 앞으로만 진행합니다.
from sqlalchemy import text

FINAL_STAGE = 3

# 취소·반품·교환 클레임이 있는 주문은 단계를 진행하지 않는다.
CLAIM_EXISTS = """EXISTS (SELECT 1 FROM order_claims c
              WHERE c.user_id=o.user_id AND c.order_id=o.order_id)"""
NO_CLAIM = "NOT " + CLAIM_EXISTS


def progress_by_elapsed_time(connection, interval_seconds, user_id=None):
    # 접수 시각부터 지난 시간으로 도달해야 할 단계를 계산하고, 현재 단계보다 높을 때만 올린다.
    # 관리자가 수동으로 앞당긴 단계는 낮추지 않는다.
    if interval_seconds <= 0:
        return 0
    target = f"LEAST({FINAL_STAGE}, FLOOR(TIMESTAMPDIFF(SECOND, o.created_at, NOW()) / :interval))"
    owner = "AND o.user_id=:uid" if user_id is not None else ""
    return connection.execute(text(f"""
        UPDATE orders o SET o.stage={target}
        WHERE o.stage<{FINAL_STAGE} AND o.stage<{target} AND {NO_CLAIM} {owner}
    """), {"interval": interval_seconds, "uid": user_id}).rowcount
