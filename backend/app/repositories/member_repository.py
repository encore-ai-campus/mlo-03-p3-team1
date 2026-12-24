from secrets import token_hex

from sqlalchemy import bindparam, text

from common.search import literal_contains_pattern, split_keywords
from common.stock import ledger
from services.order.repositories import order_repository
from common.product_queries import read_products
from common.stock.queries import STORE_TYPE
from common.core.exceptions import ConflictException, InvalidRequestException


def order_with_claim(row):
    """주문 행의 클레임(claim_type·claim_status)을 화면용 cancelled·claim으로 바꾼다.
    취소는 cancelled로, 반품·교환은 "반품 신청"·"교환 완료"·"반품 거절"처럼 상태를 붙여 보낸다."""
    data = dict(row)
    kind, status = data.pop("claim_type"), data.pop("claim_status", None) or "신청"
    return dict(data, items={}, prices={}, cancelled=kind == "취소",
                claim=f"{kind} {status}" if kind and kind != "취소" else None)


class Members:
    def __init__(self, connection):
        self.db = connection
        self.uid = None

    def run(self, sql, **values):
        return self.db.execute(text(sql), {"uid": self.uid, **values})

    def rows(self, sql):
        return [dict(row) for row in self.run(sql).mappings()]

    def find(self, email):
        return self.run("SELECT user_id,password_hash FROM users WHERE email=:email",
                        email=email).first()

    def current_credentials(self):
        return self.run("SELECT user_id,password_hash FROM users WHERE user_id=:uid").first()

    def identify(self, token):
        self.uid = self.run("""
            SELECT user_id FROM user_sessions WHERE token_hash=:token
            AND expires_at>UNIX_TIMESTAMP()
        """, token=token).scalar()
        return self.uid

    def start(self, uid, token, old):
        self.uid = uid
        self.run("DELETE FROM user_sessions WHERE token_hash=:old OR expires_at<=UNIX_TIMESTAMP()", old=old)
        self.run("""INSERT INTO user_sessions(user_id,token_hash,expires_at)
                    VALUES(:uid,:token,UNIX_TIMESTAMP()+28800)""", token=token)
        self.event("로그인 · 회원 인증")

    def end(self, token):
        self.run("DELETE FROM user_sessions WHERE token_hash=:token", token=token)

    def withdraw(self):
        self.run("DELETE FROM users WHERE user_id=:uid")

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
            SELECT o.order_id AS id,o.created_at AS date,o.stage,o.amount,c.claim_type,c.status AS claim_status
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

    def search_order_ids(self, criteria):
        keyword = criteria.keyword.strip().lower()
        words = split_keywords(criteria.keyword)
        # 단어마다 주문번호 또는 주문 상품의 브랜드+상품명(대소문자·띄어쓰기 무시) 중 하나와 일치해야 한다(AND).
        word_match = " AND ".join(f"""(
                  CONCAT(
                      DATE_FORMAT(DATE_ADD(o.created_at, INTERVAL 9 HOUR), '%Y%m%d%H%i%s'),
                      '-', LPAD(o.order_id, GREATEST(6, CHAR_LENGTH(o.order_id)), '0')
                  ) LIKE :word{i} ESCAPE '!' OR EXISTS (
                      SELECT 1 FROM order_items i JOIN products p USING(product_id)
                      WHERE i.user_id = o.user_id AND i.order_id = o.order_id
                        AND LOWER(REPLACE(CONCAT_WS('', p.brand_name, p.product_name), ' ', '')) LIKE :word{i} ESCAPE '!'
                  ))""" for i in range(len(words))) or "TRUE"
        source = """
            FROM orders o LEFT JOIN order_claims c USING(user_id,order_id)
            WHERE o.user_id = :uid
              AND (NOT :claims OR c.claim_type IS NOT NULL)
              AND (:start IS NULL OR DATE(DATE_ADD(o.created_at, INTERVAL 9 HOUR)) >= :start)
              AND (:end IS NULL OR DATE(DATE_ADD(o.created_at, INTERVAL 9 HOUR)) <= :end)
              AND (:status = '전체' OR :status = CASE
                  WHEN c.claim_type = '취소' THEN '취소 완료'
                  WHEN c.claim_type IS NOT NULL THEN CONCAT(c.claim_type, ' ', c.status)
                  WHEN o.stage = 1 THEN '상품 준비 중'
                  WHEN o.stage = 2 THEN '배송 중'
                  WHEN o.stage = 3 THEN '배송 완료'
                  ELSE '주문 완료'
              END)
              AND (:keyword = '' OR CAST(o.order_id AS CHAR) = :keyword OR (""" + word_match + """))
        """
        params = {**criteria.model_dump(), "keyword": keyword, "offset": criteria.offset,
                  **{f"word{i}": literal_contains_pattern(word) for i, word in enumerate(words)}}
        total = self.run("SELECT COUNT(*) " + source, **params).scalar_one()
        rows = self.run("""SELECT o.order_id AS id, o.created_at AS date, o.stage, o.amount, c.claim_type,
                   c.status AS claim_status
        """ + source + """
            ORDER BY o.order_id DESC LIMIT :page_size OFFSET :offset
        """, **params).mappings().all()
        orders = {}
        for row in rows:
            orders[row["id"]] = order_with_claim(row)
        if orders:
            query = text("""
                SELECT order_id, product_id, quantity, unit_price FROM order_items
                WHERE user_id = :uid AND order_id IN :order_ids
            """).bindparams(bindparam("order_ids", expanding=True))
            for order_id, product_id, quantity, unit_price in self.db.execute(
                query, {"uid": self.uid, "order_ids": list(orders)}
            ):
                orders[order_id]["items"][product_id] = quantity
                orders[order_id]["prices"][product_id] = unit_price
            self.attach_payments(orders)
            # 화면이 첫 화면 카탈로그 없이도 상품명·이미지를 그리도록 주문 상품 정보를 함께 보낸다.
            info = {p["id"]: p for p in read_products(self.db, [pid for o in orders.values() for pid in o["items"]])}
            for order in orders.values():
                order["products"] = [info[pid] for pid in order["items"] if pid in info]
        return criteria.result(list(orders.values()), total)

    def check_stores(self, ids):
        # 새로 저장하는 매장 ID가 DB의 오프라인 매장인지 확인한다. 없는 매장은 외래 키 오류(500) 대신 400으로 알린다.
        ids = set(ids)
        if not ids:
            return
        found = set(self.db.execute(text("""
            SELECT warehouse_id FROM warehouse WHERE warehouse_id IN :ids AND facility_type=:kind
        """).bindparams(bindparam("ids", expanding=True)), {"ids": sorted(ids), "kind": STORE_TYPE}).scalars())
        if ids - found:
            raise InvalidRequestException("매장 정보가 바뀌었어요. 새로고침한 뒤 매장을 다시 선택해 주세요.")

    def preferences(self, data):
        current = self.saved_items()
        self.check_stores((set(data.favorites) - set(current["favorites"]))
                          | ({a.store for a in data.alerts} - {a["store"] for a in current["alerts"]}))
        if data.name != self.run("SELECT nickname FROM users WHERE user_id=:uid").scalar():
            self.run("UPDATE users SET nickname=:name WHERE user_id=:uid", name=data.name)
            self.event("회원정보 수정")
        if current["addresses"] != [a.model_dump() for a in data.addresses]:
            self.run("DELETE FROM user_addresses WHERE user_id=:uid")
            for seq, address in enumerate(data.addresses):
                self.run("""INSERT INTO user_addresses(user_id,seq,recipient,postcode,street,detail)
                            VALUES(:uid,:seq,:recipient,:zip,:street,:detail)""",
                         seq=seq, **address.model_dump())
            self.event("배송지 변경")
        for pid in current["cart"].keys() - data.cart.keys():
            self.run("DELETE FROM cart_items WHERE user_id=:uid AND product_id=:pid", pid=pid)
        for pid, qty in data.cart.items():
            if current["cart"].get(pid) != qty:
                self.run("""INSERT INTO cart_items(user_id,product_id,quantity) VALUES(:uid,:pid,:qty)
                            ON DUPLICATE KEY UPDATE quantity=:qty""", pid=pid, qty=qty)
        for old, new, table, column in (
            (set(current["likes"]), set(data.likes), "wishlists", "product_id"),
            (set(current["favorites"]), set(data.favorites), "user_favorite_stores", "store_id"),
        ):
            # 테이블 및 컬럼명은 위 고정 목록으로만 결정한다.
            for key in old-new:
                self.run(f"DELETE FROM {table} WHERE user_id=:uid AND {column}=:key", key=key)
            for key in new-old:
                self.run(f"INSERT INTO {table}(user_id,{column}) VALUES(:uid,:key)", key=key)
        old = {(a["id"], a["store"]) for a in current["alerts"]}
        new = {(a.id, a.store) for a in data.alerts}
        for pid, store in old-new:
            self.run("""DELETE FROM restock_alerts WHERE user_id=:uid AND product_id=:pid
                        AND store_id=:store""", pid=pid, store=store)
        for pid, store in new-old:
            self.run("""INSERT INTO restock_alerts(user_id,product_id,store_id)
                        VALUES(:uid,:pid,:store)""", pid=pid, store=store)

    def checkout(self, data):
        if data.direct:
            items = self.run("""SELECT product_id,:quantity,sale_price FROM products
                                WHERE product_id=:pid FOR UPDATE""",
                             pid=data.direct.id, quantity=data.direct.quantity).all()
        else:
            items = self.run("""SELECT product_id,quantity,sale_price FROM cart_items
                                JOIN products USING(product_id) WHERE user_id=:uid FOR UPDATE""").all()
        total = sum(qty*price for _, qty, price in items)
        if not items or total + (3000 if total < 30000 else 0) != data.amount:
            raise ConflictException("장바구니 또는 가격이 변경됐어요. 새로고침해 주세요.")
        oid = self.run("""INSERT INTO orders(user_id,amount,recipient,postcode,street,detail)
                          VALUES(:uid,:amount,:recipient,:zip,:street,:detail)""",
                       amount=data.amount, **data.address.model_dump()).lastrowid
        for pid, qty, price in items:
            self.run("""INSERT INTO order_items(user_id,order_id,product_id,quantity,unit_price)
                        VALUES(:uid,:oid,:pid,:qty,:price)""", oid=oid, pid=pid, qty=qty, price=price)
        # 배송지 권역 우선으로 고른 한 물류센터에서 출고한다. 재고가 모자라면 409로 주문 전체가 롤백된다.
        ledger.ship_order(self.db, oid, {pid: qty for pid, qty, _ in items}, data.address.zip)
        # 결제대행 연동 전 모의 결제: 항상 승인하고 결제수단과 무작위 승인번호만 남긴다.
        self.run("""INSERT INTO order_payments(user_id,order_id,method,approval_no,amount)
                    VALUES(:uid,:oid,:method,:approval,:amount)""",
                 oid=oid, method=data.method, approval=token_hex(6).upper(), amount=data.amount)
        if not data.direct:
            self.run("DELETE FROM cart_items WHERE user_id=:uid")
        self.event("주문 접수 · 배송지 이용")

    def claim(self, data):
        stage = self.run("""SELECT stage FROM orders WHERE user_id=:uid AND order_id=:oid
                            FOR UPDATE""", oid=data.order).scalar()
        if stage not in ((0, 1) if data.action == "주문 취소" else (3,)):
            raise InvalidRequestException("주문 상태를 확인해 주세요.")
        cancel = data.action == "주문 취소"
        # 취소는 신청 즉시 완료, 반품·교환은 관리자가 완료·거절로 처리한다.
        self.run("""INSERT INTO order_claims(user_id,order_id,claim_type,status,processed_at)
                    VALUES(:uid,:oid,:kind,:status,IF(:cancel,CURRENT_TIMESTAMP,NULL))""",
                 oid=data.order, kind=data.action.replace("주문 ", ""),
                 status="완료" if cancel else "신청", cancel=cancel)
        if cancel:
            # 클레임은 주문당 하나(PK)라 위 INSERT가 중복 취소를 막고, 재고 복원·환불은 한 번만 일어난다.
            order_repository.restore_stock(self.db, data.order, "취소 복구")
            order_repository.refund_payment(self.db, data.order)

    def review(self, data):
        if data.remove:
            self.run("""DELETE FROM reviews WHERE user_id=:uid AND order_id=:oid AND product_id=:pid""",
                     oid=data.order, pid=data.id)
            return
        if data.edit:
            result = self.run("""UPDATE reviews SET stars=:stars, body=:body
                                 WHERE user_id=:uid AND order_id=:oid AND product_id=:pid""",
                              oid=data.order, pid=data.id, stars=data.stars, body=data.body)
            if not result.rowcount:
                raise ConflictException("수정할 리뷰를 찾을 수 없어요. 새로고침해 주세요.")
            return
        if not self.run("""INSERT INTO reviews(user_id,order_id,product_id,stars,body)
            SELECT user_id,order_id,product_id,:stars,:body FROM orders
            JOIN order_items USING(user_id,order_id) LEFT JOIN order_claims USING(user_id,order_id)
            WHERE user_id=:uid AND order_id=:oid AND product_id=:pid AND stage=3 AND claim_type IS NULL
            """, oid=data.order, pid=data.id, stars=data.stars, body=data.body).rowcount:
            raise InvalidRequestException("배송 완료된 주문을 확인해 주세요.")

    def inquiry(self, data):
        self.run("""INSERT INTO inquiries(user_id,product_id,title,body,category,is_public)
                    VALUES(:uid,:product,:title,:body,:category,:public)""",
                 product=data.product, title=data.title, body=data.body, category=data.category,
                 public=bool(data.public and data.product))

    def profile(self, data):
        if data.preferred_store_id:
            self.check_stores([data.preferred_store_id])
        self.run("""UPDATE users SET nickname=:name, age=:age, gender=:gender,
                    preferred_store_id=:store WHERE user_id=:uid""",
                 name=data.name.strip(), age=data.age, gender=data.gender, store=data.preferred_store_id)
        if data.preferred_store_id:
            self.run("""INSERT INTO user_favorite_stores(user_id,store_id) VALUES(:uid,:store)
                        ON DUPLICATE KEY UPDATE store_id=:store""", store=data.preferred_store_id)
        self.event("회원정보 수정")

    def change_password(self, password_hash):
        self.run("UPDATE users SET password_hash=:value WHERE user_id=:uid", value=password_hash)
        self.run("DELETE FROM user_sessions WHERE user_id=:uid")
        self.event("비밀번호 변경")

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
