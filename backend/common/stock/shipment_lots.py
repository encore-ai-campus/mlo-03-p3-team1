"""Reservation and finalization for the shipment LOT ledger."""

from collections import defaultdict
from uuid import uuid4

from sqlalchemy import text

from ..core.exceptions import ConflictException
from . import lots


ACTIVATION_KEY = "shipment_lot_reservation_enabled"


def enabled(conn, *, write=False):
    dialect = getattr(getattr(conn, "dialect", None), "name", None)
    if dialect not in {"mysql", "mariadb"}:
        return False
    lock = " LOCK IN SHARE MODE" if write else ""
    return conn.scalar(text(f"""
        SELECT setting_value FROM logistics_settings WHERE setting_key=:key{lock}
    """), {"key": ACTIVATION_KEY}) == "true"


def available(conn, warehouse_id, product_id, holdings):
    reserved = dict(conn.execute(text("""
        SELECT lot_id, quantity FROM shipment_lot_reserved_stock
        WHERE warehouse_id=:wid AND product_id=:pid FOR UPDATE
    """), {"wid": warehouse_id, "pid": product_id}).all())
    result = {lot_id: quantity - reserved.get(lot_id, 0) for lot_id, quantity in holdings.items()}
    if any(quantity < 0 for quantity in result.values()):
        raise ConflictException("Reserved LOT stock exceeds physical stock.")
    return result


def reserve(conn, order_id, need, postcode):
    from ..shipment.workflow import create
    from .ledger import pick_center

    lock_products(conn, need)
    warehouse_id = pick_center(conn, need, postcode, reserved=True)
    lines = []
    for product_id, quantity in sorted(need.items()):
        holdings = dict(lots.lock_saleable_lots(conn, warehouse_id, product_id))
        allocation = lots.allocate_outbound(available(conn, warehouse_id, product_id, holdings), quantity)
        for lot_id, delta in allocation.items():
            params = {"wid": warehouse_id, "pid": product_id, "lot": lot_id, "qty": -delta}
            conn.execute(text("""
                INSERT INTO shipment_lot_reserved_stock (warehouse_id, product_id, lot_id, quantity)
                VALUES (:wid, :pid, :lot, :qty)
                ON DUPLICATE KEY UPDATE quantity=quantity + VALUES(quantity)
            """), params)
            lines.append({"product_id": product_id, "lot_id": lot_id, "quantity": -delta})
    shipment_id = create(conn, order_id, warehouse_id, need, lines=lines)
    conn.execute(text("""
        INSERT INTO shipment_lot_reservations (shipment_id, state) VALUES (:sid, 'RESERVED')
    """), {"sid": shipment_id})
    return warehouse_id


def lock_products(conn, product_ids):
    for product_id in sorted(product_ids):
        if conn.scalar(text("SELECT product_id FROM products WHERE product_id=:pid FOR UPDATE"),
                       {"pid": product_id}) is None:
            raise ConflictException("Inventory product no longer exists.")


def write_movement(conn, warehouse_id, product_id, deltas, reason, order_id=None, transfer_id=None):
    movement_id = conn.execute(text("INSERT INTO lot_movement_ids (id) VALUES (NULL)")).lastrowid
    for lot_id, delta in deltas.items():
        params = {"wid": warehouse_id, "pid": product_id, "lot": lot_id, "delta": delta,
                  "required": max(-delta, 0), "mid": movement_id, "reason": reason,
                  "oid": order_id, "transfer": transfer_id}
        if delta < 0:
            result = conn.execute(text("""
                UPDATE warehouse_lot_stock SET quantity=quantity + :delta
                WHERE warehouse_id=:wid AND product_id=:pid AND lot_id=:lot AND quantity>=:required
            """), params)
            if result.rowcount != 1:
                raise ConflictException("Insufficient physical LOT stock.")
        else:
            conn.execute(text("""
                INSERT INTO warehouse_lot_stock (warehouse_id, product_id, lot_id, quantity)
                VALUES (:wid, :pid, :lot, :delta)
                ON DUPLICATE KEY UPDATE quantity=quantity + VALUES(quantity)
            """), params)
        conn.execute(text("""
            INSERT INTO stock_lot_movements
                (movement_id, product_id, lot_id, quantity, warehouse_id, order_id, reason, occurred_at, transfer_id)
            VALUES (:mid, :pid, :lot, :delta, :wid, :oid, :reason, UTC_TIMESTAMP(6), :transfer)
        """), params)
    return movement_id


def _shipment(conn, shipment_id):
    return conn.execute(text("""
        SELECT s.shipment_id, s.order_id, s.warehouse_id, s.status, r.state
        FROM shipments s JOIN shipment_lot_reservations r USING (shipment_id)
        WHERE s.shipment_id=:sid FOR UPDATE
    """), {"sid": shipment_id}).mappings().one_or_none()


def _lines(conn, shipment_id):
    grouped = defaultdict(dict)
    for product_id, lot_id, quantity in conn.execute(text("""
        SELECT product_id, lot_id, SUM(quantity) FROM shipment_items
        WHERE shipment_id=:sid GROUP BY product_id, lot_id ORDER BY product_id, lot_id
    """), {"sid": shipment_id}):
        if lot_id is None:
            raise ConflictException("Reserved shipment has a missing LOT.")
        grouped[product_id][lot_id] = int(quantity)
    if not grouped:
        raise ConflictException("Reserved shipment has no LOT lines.")
    return grouped


def _release(conn, warehouse_id, product_id, lines):
    for lot_id, quantity in lines.items():
        result = conn.execute(text("""
            UPDATE shipment_lot_reserved_stock SET quantity=quantity - :qty
            WHERE warehouse_id=:wid AND product_id=:pid AND lot_id=:lot AND quantity>=:qty
        """), {"wid": warehouse_id, "pid": product_id, "lot": lot_id, "qty": quantity})
        if result.rowcount != 1:
            raise ConflictException("Reserved LOT stock is inconsistent.")


def _set_state(conn, shipment_id, state):
    conn.execute(text("UPDATE shipment_lot_reservations SET state=:state WHERE shipment_id=:sid"),
                 {"sid": shipment_id, "state": state})


def finalize(conn, event):
    shipment = _shipment(conn, event.shipment_id)
    if shipment is None:
        return False
    if (shipment["order_id"], shipment["warehouse_id"]) != (event.order_id, event.warehouse_id):
        raise ConflictException("Shipment CDC identifiers do not match MariaDB.")
    if shipment["state"] != "RESERVED":
        return False
    if shipment["status"] not in {"SHIPPED", "DELIVERED"}:
        raise ConflictException("Reserved shipment has not been dispatched.")
    lines = _lines(conn, event.shipment_id)
    lock_products(conn, lines)
    for product_id, quantities in lines.items():
        _release(conn, event.warehouse_id, product_id, quantities)
        write_movement(conn, event.warehouse_id, product_id, {lot: -qty for lot, qty in quantities.items()},
                       "\uc8fc\ubb38 \ucd9c\uace0", event.order_id)
    _set_state(conn, event.shipment_id, "FINALIZED")
    return True


def restore(conn, order_id, reason):
    shipment_id = conn.scalar(text("SELECT shipment_id FROM shipments WHERE order_id=:oid"), {"oid": order_id})
    if shipment_id is None:
        return False
    shipment = _shipment(conn, shipment_id)
    if shipment is None:
        return False
    state = shipment["state"]
    if state in {"RELEASED", "RESTORED"}:
        return True
    if state == "RESERVED" and shipment["status"] != "CANCELED":
        raise ConflictException("Wait for shipment LOT finalization before returning stock.")
    lines = _lines(conn, shipment_id)
    lock_products(conn, lines)
    for product_id, quantities in lines.items():
        if state == "RESERVED":
            _release(conn, shipment["warehouse_id"], product_id, quantities)
        else:
            write_movement(conn, shipment["warehouse_id"], product_id, quantities, reason, order_id)
    _set_state(conn, shipment_id, "RELEASED" if state == "RESERVED" else "RESTORED")
    return True

def change(conn, changes, reason, order_id=None, transfer_id=None):
    lock_products(conn, {product_id for _, product_id in changes})
    source_lots = defaultdict(dict)
    result = {}
    for warehouse_id, product_id, delta in sorted(changes, key=lambda row: row[2] > 0):
        if delta == 0:
            continue
        if delta < 0:
            stock = dict(lots.lock_lots(conn, warehouse_id, product_id))
            allocation = lots.allocate_outbound(available(conn, warehouse_id, product_id, stock), -delta)
            if transfer_id:
                for lot_id, quantity in allocation.items():
                    source_lots[product_id][lot_id] = source_lots[product_id].get(lot_id, 0) - quantity
        elif transfer_id:
            source = source_lots[product_id]
            allocation = {lot: -quantity for lot, quantity in lots.allocate_outbound(source, delta).items()}
            for lot_id, quantity in allocation.items():
                source[lot_id] -= quantity
        elif order_id is not None:
            allocation = lots.order_restore_allocation(conn, order_id, warehouse_id, product_id, delta)
        else:
            allocation = {lots.create_unknown_lot(conn, product_id, f"LEDGER-{uuid4().hex}"): delta}
        result[(warehouse_id, product_id)] = write_movement(
            conn, warehouse_id, product_id, allocation, reason, order_id, transfer_id)
    return result


def site_balances(conn):
    if enabled(conn):
        return """(SELECT warehouse_id, product_id, SUM(quantity) AS quantity
                    FROM warehouse_lot_stock GROUP BY warehouse_id, product_id)"""
    return "warehouse_stock"


def product_balances(conn):
    if enabled(conn):
        return """(SELECT p.product_id, COALESCE(SUM(s.quantity), 0) AS quantity
                    FROM products p LEFT JOIN warehouse_lot_stock s USING (product_id)
                    GROUP BY p.product_id)"""
    return "product_stock"


def movement_history(conn):
    if enabled(conn):
        return """(
            SELECT movement_id, created_at, warehouse_id, product_id, quantity, reason, order_id, transfer_id
            FROM stock_movements
            UNION ALL
            SELECT movement_id, occurred_at, warehouse_id, product_id, SUM(quantity), reason, order_id, transfer_id
            FROM stock_lot_movements WHERE warehouse_id IS NOT NULL
            GROUP BY movement_id, occurred_at, warehouse_id, product_id, reason, order_id, transfer_id
        )"""
    return "stock_movements"
