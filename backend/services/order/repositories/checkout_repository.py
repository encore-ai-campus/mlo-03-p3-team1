# 회원의 결제, 주문 취소·반품·교환 신청, 주문 검색 SQL입니다. 첫 인자는 common.member.repository.Members입니다.
from secrets import token_hex

from sqlalchemy import bindparam, text

from common.core.exceptions import ConflictException, InvalidRequestException
from common.member.repository import order_with_claim
from common.product_queries import read_products
from common.search import literal_contains_pattern, split_keywords
from common.shipment import settings as shipment_settings, workflow as shipment_workflow
from common.stock import ledger, shipment_lots

from . import order_event_repository, order_repository


def checkout(member, data):
    if data.direct:
        items = member.run("""SELECT product_id,:quantity,sale_price FROM products
                            WHERE product_id=:pid FOR UPDATE""",
                         pid=data.direct.id, quantity=data.direct.quantity).all()
    else:
        items = member.run("""SELECT product_id,quantity,sale_price FROM cart_items
                            JOIN products USING(product_id) WHERE user_id=:uid FOR UPDATE""").all()
    total = sum(qty*price for _, qty, price in items)
    if not items or total + (3000 if total < 30000 else 0) != data.amount:
        raise ConflictException("장바구니 또는 가격이 변경됐어요. 새로고침해 주세요.")
    oid = member.run("""INSERT INTO orders(user_id,amount,recipient,postcode,street,detail)
                      VALUES(:uid,:amount,:recipient,:zip,:street,:detail)""",
                   amount=data.amount, **data.address.model_dump()).lastrowid
    for pid, qty, price in items:
        member.run("""INSERT INTO order_items(user_id,order_id,product_id,quantity,unit_price)
                    VALUES(:uid,:oid,:pid,:qty,:price)""", oid=oid, pid=pid, qty=qty, price=price)
    # 배송지 우편번호 대표 좌표에서 가까운 물류센터 중 주문 수량을 채울 수 있는 곳에서 출고한다.
    need = {pid: qty for pid, qty, _ in items}
    if shipment_lots.enabled(member.db, write=True):
        if not shipment_settings.flow_enabled(member.db):
            raise ConflictException("Shipment workflow is required for LOT reservations.")
        center = shipment_lots.reserve(member.db, oid, need, data.address.zip)
    else:
        center = ledger.ship_order(member.db, oid, need, data.address.zip)
        if shipment_settings.flow_enabled(member.db):
            shipment_workflow.create(member.db, oid, center, need)
    # 결제대행 연동 전 모의 결제: 항상 승인하고 결제수단과 무작위 승인번호만 남긴다.
    member.run("""INSERT INTO order_payments(user_id,order_id,method,approval_no,amount)
                VALUES(:uid,:oid,:method,:approval,:amount)""",
             oid=oid, method=data.method, approval=token_hex(6).upper(), amount=data.amount)
    # 같은 트랜잭션에 이벤트를 남긴다. Kafka에는 접속하지 않으므로 Kafka가 멈춰도 주문은 처리된다.
    order_event_repository.record_placed(member.db, oid, member.uid, center, data.amount, data.method, items)
    if not data.direct:
        member.run("DELETE FROM cart_items WHERE user_id=:uid")
    member.event("주문 접수 · 배송지 이용")


def claim(member, data):
    stage = member.run("""SELECT stage FROM orders WHERE user_id=:uid AND order_id=:oid
                        FOR UPDATE""", oid=data.order).scalar()
    if stage not in ((0, 1) if data.action == "주문 취소" else (3,)):
        raise InvalidRequestException("주문 상태를 확인해 주세요.")
    cancel = data.action == "주문 취소"
    # 취소는 신청 즉시 완료, 반품·교환은 관리자가 완료·거절로 처리한다.
    member.run("""INSERT INTO order_claims(user_id,order_id,claim_type,status,processed_at)
                VALUES(:uid,:oid,:kind,:status,IF(:cancel,CURRENT_TIMESTAMP,NULL))""",
             oid=data.order, kind=data.action.replace("주문 ", ""),
             status="완료" if cancel else "신청", cancel=cancel)
    if cancel:
        # 클레임은 주문당 하나(PK)라 위 INSERT가 중복 취소를 막고, 재고 복원·환불은 한 번만 일어난다.
        shipment_workflow.cancel(member.db, data.order)
        order_repository.restore_stock(member.db, data.order, "취소 복구")
        order_repository.refund_payment(member.db, data.order)


def search_order_ids(member, criteria):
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
    total = member.run("SELECT COUNT(*) " + source, **params).scalar_one()
    rows = member.run("""SELECT o.order_id AS id, o.created_at AS date, o.stage, o.amount, c.claim_type,
               c.status AS claim_status,
               (SELECT s.status FROM shipments s WHERE s.order_id=o.order_id) AS shipment_status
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
        for order_id, product_id, quantity, unit_price in member.db.execute(
            query, {"uid": member.uid, "order_ids": list(orders)}
        ):
            orders[order_id]["items"][product_id] = quantity
            orders[order_id]["prices"][product_id] = unit_price
        member.attach_payments(orders)
        # 화면이 첫 화면 카탈로그 없이도 상품명·이미지를 그리도록 주문 상품 정보를 함께 보낸다.
        info = {p["id"]: p for p in read_products(member.db, [pid for o in orders.values() for pid in o["items"]])}
        for order in orders.values():
            order["products"] = [info[pid] for pid in order["items"] if pid in info]
    return criteria.result(list(orders.values()), total)
