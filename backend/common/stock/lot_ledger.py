from collections import defaultdict

from sqlalchemy import inspect

from ..core.exceptions import ConflictException
from . import lots


def lot_tables_ready(conn):
    return inspect(conn).has_table("warehouse_lot_stock")


def apply_stock_lots(conn, deltas, reason, movement_ids):
    """Update LOT holdings for legacy stock writes in the aggregate transaction."""
    held = {}
    allocations = {}
    transfers = defaultdict(lambda: defaultdict(int))
    for (product_id, warehouse_id), delta in deltas.items():
        key = (warehouse_id, product_id)
        stock_after = lots.lock_stock(conn, *key)
        held[key] = dict(lots.lock_lots(conn, *key))
        if sum(held[key].values()) != stock_after - delta:
            raise ConflictException(f"{warehouse_id}의 상품 {product_id} 재고와 LOT 합계가 일치하지 않습니다.")
        if delta < 0:
            allocations[key] = lots.allocate_outbound(held[key], -delta)
            if reason == "이동":
                for lot_id, used in allocations[key].items():
                    transfers[product_id][lot_id] -= used

    for (product_id, warehouse_id), delta in deltas.items():
        key = (warehouse_id, product_id)
        movement_id = movement_ids[key]
        if delta > 0:
            if reason == "이동":
                available = transfers[product_id]
                allocation = {lot_id: -used for lot_id, used in lots.allocate_outbound(available, delta).items()}
                for lot_id, amount in allocation.items():
                    available[lot_id] -= amount
            else:
                allocation = {lots.create_unknown_lot(conn, product_id, f"LEDGER-{movement_id}"): delta}
            allocations[key] = allocation
        lots.apply_lots(conn, warehouse_id, product_id, movement_id, allocations[key], held[key])

    if any(quantity for stock in transfers.values() for quantity in stock.values()):
        raise ConflictException("이동 출고와 입고 수량이 일치하지 않습니다.")
