# 재고 관련 SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
from collections import Counter

from sqlalchemy import text

from ..core.exceptions import ConflictException, InvalidRequestException

# 원장은 거점 재고(warehouse_stock)이고, 상품 총재고(product_stock)는 상품별 거점 재고 합계와 항상 같다.
REASONS = ("입고", "주문 출고", "취소 복구", "반품 복구", "이동", "조정")


def change_stock(connection, changes, reason, order_id=None):
    """재고를 바꾸는 유일한 함수. changes는 (거점 ID, 상품 ID, 증감 수량) 목록이다.

    거점 재고, 상품 총재고, 이동 이력을 같은 연결에서 함께 바꾼다. 호출하는 쪽의 트랜잭션(engine.begin()) 안에서
    불러야 하며, 하나라도 모자라면 ConflictException을 일으켜 그 트랜잭션 전체가 롤백되게 한다.
    교착을 피하려고 상품 총재고를 상품 ID 순서로 먼저 바꾸고, 거점 재고를 (상품 ID, 거점 ID) 순서로 바꾼다.
    """
    if reason not in REASONS:
        raise InvalidRequestException("알 수 없는 재고 변경 사유입니다.")
    deltas = Counter()
    for warehouse_id, product_id, quantity in changes:
        deltas[(int(product_id), str(warehouse_id))] += int(quantity)
    deltas = {key: qty for key, qty in sorted(deltas.items()) if qty}
    if not deltas:
        return

    totals = Counter()
    for (product_id, _), qty in deltas.items():
        totals[product_id] += qty
    for product_id, qty in sorted(totals.items()):
        if qty and not _apply(connection, "product_stock", "product_id=:pid", {"pid": product_id}, qty):
            if qty > 0:
                raise InvalidRequestException(f"없는 상품입니다: {product_id}")
            raise ConflictException(f"상품 {product_id}의 재고가 부족해요.")

    for (product_id, warehouse_id), qty in deltas.items():
        where, keys = "warehouse_id=:wid AND product_id=:pid", {"wid": warehouse_id, "pid": product_id}
        if _apply(connection, "warehouse_stock", where, keys, qty):
            continue
        # 행이 없을 때 입고는 새 행으로 넣고, 출고는 재고 부족이다.
        if qty < 0:
            raise ConflictException(f"거점 {warehouse_id}의 상품 {product_id} 재고가 부족해요.")
        if not connection.execute(text("SELECT 1 FROM warehouse WHERE warehouse_id=:wid"), keys).scalar():
            raise InvalidRequestException(f"없는 거점입니다: {warehouse_id}")
        connection.execute(text("""
            INSERT INTO warehouse_stock (warehouse_id, product_id, quantity) VALUES (:wid, :pid, :qty)
        """), {**keys, "qty": qty})

    connection.execute(text("""
        INSERT INTO stock_movements (warehouse_id, product_id, quantity, reason, order_id)
        VALUES (:wid, :pid, :qty, :reason, :oid)
    """), [{"wid": wid, "pid": pid, "qty": qty, "reason": reason, "oid": order_id}
           for (pid, wid), qty in deltas.items()])


def _apply(connection, table, where, keys, qty):
    # 수량 칼럼이 UNSIGNED라 차감은 "남은 수량 >= 차감 수량"을 조건으로 걸어 음수 계산을 막는다.
    if qty > 0:
        sql = f"UPDATE {table} SET quantity=quantity+:qty WHERE {where}"
    else:
        sql = f"UPDATE {table} SET quantity=quantity-:qty WHERE {where} AND quantity>=:qty"
    return connection.execute(text(sql), {**keys, "qty": abs(qty)}).rowcount == 1
