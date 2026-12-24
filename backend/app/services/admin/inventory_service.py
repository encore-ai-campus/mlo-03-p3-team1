# 관리자 재고 입고·조정·이동과 이력 조회. 재고는 inventory_repository.change_stock 하나로만 바꾼다.
from common.core.exceptions import InvalidRequestException, NotFoundException
from ...repositories import inventory_history_repository as history
from ...repositories.inventory_repository import CENTERS, change_stock


class AdminInventoryService:
    def __init__(self, engine):
        self.engine = engine

    def receive(self, data):
        """공급처에서 들어온 재고를 물류센터에 넣는다. 매장은 센터에서 이동으로만 채운다."""
        with self.engine.begin() as conn:
            self._require(conn, data.warehouse_id, CENTERS, "입고는 물류센터에만 할 수 있습니다.")
            changes = [(data.warehouse_id, i.product_id, i.quantity) for i in data.items]
            return self._apply(conn, changes, "입고")

    def adjust(self, data):
        """실사와 다른 재고를 증감 수량으로 맞춘다. 모든 거점에 쓸 수 있다."""
        with self.engine.begin() as conn:
            self._require(conn, data.warehouse_id)
            changes = [(data.warehouse_id, i.product_id, i.quantity) for i in data.items]
            return self._apply(conn, changes, "조정")

    def transfer(self, data):
        """물류센터 재고를 다른 거점(매장·센터)으로 옮긴다. 상품 총재고는 그대로다."""
        with self.engine.begin() as conn:
            self._require(conn, data.from_warehouse_id, CENTERS, "이동은 물류센터에서만 보낼 수 있습니다.")
            self._require(conn, data.to_warehouse_id)
            changes = []
            for i in data.items:
                changes += [(data.from_warehouse_id, i.product_id, -i.quantity),
                            (data.to_warehouse_id, i.product_id, i.quantity)]
            return self._apply(conn, changes, "이동")

    def movements(self, **filters):
        with self.engine.begin() as conn:
            return history.movements(conn, **filters)

    @staticmethod
    def _require(conn, warehouse_id, kinds=None, message=""):
        kind = history.facility(conn, warehouse_id)
        if kind is None:
            raise NotFoundException(f"거점을 찾을 수 없습니다: {warehouse_id}")
        if kinds and kind not in kinds:
            raise InvalidRequestException(message)

    @staticmethod
    def _apply(conn, changes, reason):
        change_stock(conn, changes, reason)
        totals = {}
        for warehouse_id, product_id, quantity in changes:
            key = (warehouse_id, int(product_id))
            totals[key] = totals.get(key, 0) + quantity
        totals = {key: qty for key, qty in totals.items() if qty}
        after = history.stocks(conn, list(totals))
        return {"reason": reason, "changes": [
            {"warehouse_id": w, "product_id": p, "quantity": qty, "stock": after.get((w, p), 0)}
            for (w, p), qty in sorted(totals.items(), key=lambda kv: (kv[0][1], kv[0][0]))]}
