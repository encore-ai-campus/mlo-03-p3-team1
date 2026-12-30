# 로그인한 회원의 세션 확인과 화면용 회원 상태 조회입니다. 사용자·주문·상품 서비스가 함께 씁니다.
from sqlalchemy import bindparam, text

from ..core.exceptions import ConflictException
from ..shipment.workflow import FLOW


def order_with_claim(row):
    """주문 행의 클레임(claim_type·claim_status)을 화면용 cancelled·claim으로 바꾼다.
    취소는 cancelled로, 반품·교환은 "반품 신청"·"교환 완료"·"반품 거절"처럼 상태를 붙여 보낸다.
    cancellable은 고객이 직접 취소할 수 있는지다. 출고 작업이 있으면 피킹을 시작하기 전에만 취소할 수 있다."""
    data = dict(row)
    kind, status = data.pop("claim_type"), data.pop("claim_status", None) or "신청"
    shipment_status = data.pop("shipment_status")
    cancellable = not kind and data["stage"] in (0, 1) and shipment_status in (None, FLOW[0])
    return dict(data, items={}, prices={}, cancelled=kind == "취소", cancellable=cancellable,
                claim=f"{kind} {status}" if kind and kind != "취소" else None)


class Members:
    def __init__(self, connection):
        self.db = connection
        self.uid = None

    def run(self, sql, **values):
        return self.db.execute(text(sql), {"uid": self.uid, **values})

    def rows(self, sql):
        return [dict(row) for row in self.run(sql).mappings()]

    def identify(self, token):
        self.uid = self.run("""
            SELECT user_id FROM user_sessions WHERE token_hash=:token
            AND expires_at>UNIX_TIMESTAMP()
        """, token=token).scalar()
        return self.uid

    def event(self, name):
        self.run("INSERT INTO user_privacy_events(user_id,event_name) VALUES(:uid,:name)", name=name)

    def advance(self, body):
        if body.user_id != self.uid or not self.run("""
            UPDATE users SET revision=revision+1 WHERE user_id=:uid AND revision=:revision
        """, revision=body.revision).rowcount:
            raise ConflictException("다른 창에서 변경되었습니다. 새로고침해 주세요.")

    def read(self):
        user = self.run("""SELECT user_id,email,nickname AS name,revision,age,gender,preferred_store_id
                           FROM users WHERE user_id=:uid""").mappings().one()
        orders = {}
        for row in self.rows("""
            SELECT o.order_id AS id,o.created_at AS date,o.stage,o.amount,c.claim_type,c.status AS claim_status,
                   (SELECT s.status FROM shipments s WHERE s.order_id=o.order_id) AS shipment_status
            FROM orders o LEFT JOIN order_claims c USING(user_id,order_id)
            WHERE o.user_id=:uid ORDER BY o.order_id DESC
        """):
            orders[row["id"]] = order_with_claim(row)
        for oid, pid, qty, price in self.run("""
            SELECT order_id,product_id,quantity,unit_price FROM order_items WHERE user_id=:uid
        """):
            orders[oid]["items"][pid] = qty
            orders[oid]["prices"][pid] = price
        self.attach_payments(orders)
        return dict(user, age_picks=self.age_picks() if user["age"] else [], orders=list(orders.values()), **self.saved_items(),
            questions=self.rows("""SELECT created_at AS date,category,title,body,answer,answered_at AS answered,product_id AS product,
                                  is_public AS public
                                  FROM inquiries WHERE user_id=:uid ORDER BY inquiry_id DESC"""),
            activity=self.rows("""SELECT created_at AS date,event_name AS event FROM user_privacy_events
                                 WHERE user_id=:uid ORDER BY event_id DESC"""),
            reviews=self.rows("""SELECT product_id AS id,order_id AS `order`,stars,body
                                FROM reviews WHERE user_id=:uid ORDER BY created_at DESC"""))

    def attach_payments(self, orders):
        """주문(id → 주문 dict)마다 모의 결제 정보를 payment에 넣는다. 결제 기록 전 주문은 None."""
        for order in orders.values():
            order["payment"] = None
        if not orders:
            return
        query = text("""
            SELECT order_id, method, approval_no AS approval, created_at AS paid_at, refunded_at
            FROM order_payments WHERE user_id = :uid AND order_id IN :order_ids
        """).bindparams(bindparam("order_ids", expanding=True))
        for row in self.db.execute(query, {"uid": self.uid, "order_ids": list(orders)}).mappings():
            payment = dict(row)
            orders[payment.pop("order_id")]["payment"] = payment

    def saved_items(self):
        return dict(
            cart=dict(self.run("SELECT product_id,quantity FROM cart_items WHERE user_id=:uid").all()),
            likes=self.run("SELECT product_id FROM wishlists WHERE user_id=:uid").scalars().all(),
            favorites=self.run("SELECT store_id FROM user_favorite_stores WHERE user_id=:uid").scalars().all(),
            alerts=self.rows("SELECT product_id AS id,store_id AS store FROM restock_alerts WHERE user_id=:uid"),
            addresses=self.rows("""SELECT recipient,postcode AS zip,street,detail
                                  FROM user_addresses WHERE user_id=:uid ORDER BY seq"""),
        )

    def age_picks(self):
        # 소수 고객의 구매 이력이 노출되지 않도록 그룹별 구매자 3명 이상만 사용한다.
        return self.run("""
            SELECT i.product_id FROM users me JOIN users u ON u.age DIV 10 = me.age DIV 10
            JOIN orders o ON o.user_id=u.user_id
            JOIN order_items i ON i.order_id=o.order_id AND i.user_id=o.user_id
            LEFT JOIN order_claims c ON c.order_id=o.order_id AND c.user_id=o.user_id
            WHERE me.user_id=:uid AND c.claim_type IS NULL
            GROUP BY i.product_id HAVING COUNT(DISTINCT u.user_id)>=3
            ORDER BY SUM(i.quantity) DESC, i.product_id LIMIT 20
        """).scalars().all()
