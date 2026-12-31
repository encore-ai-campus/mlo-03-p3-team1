"""Update the aggregate and LOT ledgers in one administrator transaction."""

from common.core.exceptions import ConflictException, InvalidRequestException, NotFoundException
from common.stock import lots, shipment_lots
from common.stock.ledger import CENTERS, change_stock

from ..repositories import inventory_history_repository as history
from ..repositories import lot_operations_repository as operations

STOCK_FACILITIES = (*CENTERS, "오프라인 매장")
REASONS = {"receipt": "입고", "issue": "출고", "transfer": "이동"}


class LotOperationsService:
    def __init__(self, engine):
        self.engine = engine

    def apply(self, data):
        request_id = data.request_id.hex
        payload = data.model_dump(mode="json", exclude={"request_id"})
        with self.engine.begin() as conn:
            saved = operations.claim_operation(conn, request_id, payload)
            if saved is not None:
                return saved
            result = self._change(conn, data, request_id)
            operations.complete_operation(conn, request_id, result)
            return result

    @staticmethod
    def _change(conn, data, request_id):
        source, target, pid = data.warehouse_id, data.to_warehouse_id, data.product_id
        sites = sorted([source, target] if target else [source])
        allowed = STOCK_FACILITIES if target else (CENTERS[0],)
        for site in sites:
            facility = history.facility(conn, site)
            if facility is None:
                raise NotFoundException(f"거점을 찾을 수 없습니다: {site}")
            if facility not in allowed:
                raise InvalidRequestException("입출고는 중앙 물류센터에서, 이동은 재고 보관 거점 간에만 할 수 있습니다.")

        if shipment_lots.enabled():
            shipment_lots.lock_products(conn, [pid])
        elif lots.lock_product(conn, pid) is None:
            raise NotFoundException(f"상품을 찾을 수 없습니다: {pid}")
        holdings = {}
        for site in sites:
            total = None if shipment_lots.enabled() else lots.lock_stock(conn, site, pid)
            holdings[site] = dict(lots.lock_lots(conn, site, pid))
            if total is not None and sum(holdings[site].values()) != total:
                raise ConflictException(f"{site}의 상품 재고와 LOT 합계가 일치하지 않습니다.")

        if data.action == "receipt":
            allocation = {lots.create_unknown_lot(conn, pid, f"ADMIN-{request_id}"): data.quantity}
        else:
            available = holdings[source]
            if shipment_lots.enabled():
                available = shipment_lots.available(conn, source, pid, available)
            allocation = lots.allocate_outbound(available, data.quantity)
        quantities = {source: allocation}
        if target:
            quantities[target] = {lot_id: -delta for lot_id, delta in allocation.items()}

        reason = REASONS[data.action]
        changes = [(site, pid, sum(quantities[site].values())) for site in sites]
        movement_ids = {} if shipment_lots.enabled() else change_stock(conn, changes, reason, operation_id=request_id)
        result = []
        for site, _, delta in changes:
            if shipment_lots.enabled():
                movement_id = shipment_lots.write_movement(
                    conn, site, pid, quantities[site], reason, transfer_id=request_id if target else None)
            else:
                movement_id = movement_ids[(site, pid)]
                lots.apply_lots(conn, site, pid, movement_id, quantities[site], holdings[site])
            result.append({"warehouse_id": site, "product_id": pid, "quantity": delta,
                           "stock": sum(holdings[site].values()) + delta,
                           "movement_id": movement_id, "lots": quantities[site]})
        return {"request_id": str(data.request_id), "reason": reason, "changes": result}
