# 주문 이벤트를 shop_outbox에 저장합니다. Debezium이 이 테이블을 읽어 event_shop_order 토픽으로 발행합니다.
# 호출하는 쪽의 트랜잭션(engine.begin()) 안에서 불러야 주문과 이벤트가 함께 저장되거나 함께 취소됩니다.
import json
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import text

PLACED_EVENT = "ORDER_PLACED"


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


def record_placed(connection, order_id, user_id, warehouse_id, amount, payment_method, items):
    """접수된 주문을 이벤트로 남긴다. items는 (상품 ID, 수량, 단가) 목록이고, 이름·주소는 넣지 않는다."""
    now, event_id = utc_now(), str(uuid4())
    body = {
        "schema_version": 1, "event_id": event_id, "event_type": PLACED_EVENT,
        "event_time": now.replace(tzinfo=timezone.utc).isoformat(timespec="microseconds"),
        "order_id": order_id, "user_id": user_id, "warehouse_id": warehouse_id,
        "amount": amount, "payment_method": payment_method,
        "items": [{"product_id": product_id, "quantity": quantity, "unit_price": unit_price}
                  for product_id, quantity, unit_price in items],
    }
    connection.execute(text("""
        INSERT INTO shop_outbox (id, aggregatetype, aggregateid, type, payload, created_at)
        VALUES (:id, 'order', :order_id, :type, :payload, :now)
    """), {"id": event_id, "order_id": str(order_id), "type": PLACED_EVENT,
           "payload": json.dumps(body, ensure_ascii=False), "now": now})
