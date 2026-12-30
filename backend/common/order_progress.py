# 주문 단계의 기준값과 시간 경과에 따른 자동 진행입니다. 회원 요청과 관리자 주문 관리가 함께 씁니다.
# 주문 단계는 0 접수, 1 준비, 2 배송, 3 완료이며 앞으로만 진행합니다.
from sqlalchemy import bindparam, text

FINAL_STAGE = 3
# 자동 진행을 한 번에 갱신하는 주문 수. 대상이 몰려도 SQL이 지나치게 커지지 않게 나눈다.
BATCH_SIZE = 1000

# 취소·반품·교환 클레임이 있는 주문은 단계를 진행하지 않는다.
CLAIM_EXISTS = """EXISTS (SELECT 1 FROM order_claims c
              WHERE c.user_id=o.user_id AND c.order_id=o.order_id)"""
NO_CLAIM = "NOT " + CLAIM_EXISTS
# 출고 작업이 있는 주문은 실제 작업(common/shipment)으로만 단계를 바꾼다.
SHIPMENT_EXISTS = "EXISTS (SELECT 1 FROM shipments s WHERE s.order_id=o.order_id)"


def progress_by_elapsed_time(connection, interval_seconds, user_id=None):
    # 접수 시각부터 지난 시간으로 도달해야 할 단계를 계산하고, 현재 단계보다 높을 때만 올린다.
    # 관리자가 수동으로 앞당긴 단계는 낮추지 않는다.
    if interval_seconds <= 0:
        return 0
    target = f"LEAST({FINAL_STAGE}, FLOOR(TIMESTAMPDIFF(SECOND, o.created_at, NOW()) / :interval))"
    owner = "AND o.user_id=:uid" if user_id is not None else ""
    due = f"o.stage<{FINAL_STAGE} AND o.stage<{target} AND {NO_CLAIM}"
    # UPDATE 안에서 shipments를 조회하면 InnoDB가 빈 구간까지 잠가 동시 결제가 교착할 수 있어, 대상을 잠금 없이 먼저 고른다.
    # 출고 작업은 주문과 같은 트랜잭션에서만 생기므로 고른 뒤에 새로 생기지 않는다.
    select = text(f"""
        SELECT o.order_id FROM orders o
        WHERE o.order_id>:after AND {due} AND NOT {SHIPMENT_EXISTS} {owner}
        ORDER BY o.order_id LIMIT :batch
    """)
    update = text(f"""
        UPDATE orders o SET o.stage={target} WHERE o.order_id IN :ids AND {due}
    """).bindparams(bindparam("ids", expanding=True))
    after, progressed = 0, 0
    while True:
        order_ids = connection.execute(select, {"interval": interval_seconds, "uid": user_id,
                                                "after": after, "batch": BATCH_SIZE}).scalars().all()
        if order_ids:
            progressed += connection.execute(update, {"interval": interval_seconds, "ids": order_ids}).rowcount
            after = order_ids[-1]
        if len(order_ids) < BATCH_SIZE:
            return progressed
