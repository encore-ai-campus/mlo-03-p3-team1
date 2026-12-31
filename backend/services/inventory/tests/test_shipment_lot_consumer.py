import json
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine, event, text

from common.core.exceptions import ConflictException
from common.stock.shipment_lots import finalize
from services.inventory.shipment_lot_consumer import completed_shipment, process_record


@pytest.fixture
def ledger():
    engine = create_engine("sqlite://")
    # SQLite test adapter for MariaDB row-lock syntax and UTC clock.
    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def adapt(conn, cursor, statement, parameters, context, executemany):
        return statement.replace(" FOR UPDATE", "").replace("UTC_TIMESTAMP(6)", "CURRENT_TIMESTAMP"), parameters

    with engine.begin() as conn:
        for statement in (
            "CREATE TABLE products (product_id INTEGER PRIMARY KEY)",
            "CREATE TABLE shipments (shipment_id, order_id, warehouse_id, status)",
            "CREATE TABLE shipment_lot_reservations (shipment_id, state)",
            "CREATE TABLE shipment_items (shipment_id, product_id, lot_id, quantity)",
            "CREATE TABLE shipment_lot_reserved_stock (warehouse_id, product_id, lot_id, quantity)",
            "CREATE TABLE warehouse_lot_stock (warehouse_id, product_id, lot_id, quantity)",
            "CREATE TABLE lot_movement_ids (id INTEGER PRIMARY KEY)",
            """CREATE TABLE stock_lot_movements (movement_id, product_id, lot_id, quantity,
                warehouse_id, order_id, reason, occurred_at, transfer_id)""",
            "INSERT INTO products VALUES (1)",
            "INSERT INTO shipments VALUES (2, 3, 'DC-01', 'SHIPPED')",
            "INSERT INTO shipment_lot_reservations VALUES (2, 'RESERVED')",
            "INSERT INTO shipment_items VALUES (2, 1, 10, 2), (2, 1, 11, 1)",
            "INSERT INTO shipment_lot_reserved_stock VALUES ('DC-01', 1, 10, 2), ('DC-01', 1, 11, 1)",
            "INSERT INTO warehouse_lot_stock VALUES ('DC-01', 1, 10, 4), ('DC-01', 1, 11, 3)",
        ):
            conn.execute(text(statement))
    yield engine
    engine.dispose()


def message(op="u", before="PACKED", after="SHIPPED"):
    return SimpleNamespace(value=json.dumps({"payload": {
        "op": op, "before": {"status": before}, "after": {
            "status": after, "shipment_id": 2, "order_id": 3, "warehouse_id": "DC-01",
        },
    }}).encode())


@pytest.mark.parametrize("replay", [message("r"), message(before="SHIPPED"), message(after="DELIVERED")])
def test_non_dispatch_changes_are_ignored(replay):
    assert completed_shipment(replay.value) is None


def test_ship_debits_exact_reserved_lots_once(ledger):
    process_record(ledger, message(), finalize)
    process_record(ledger, message(), finalize)
    with ledger.connect() as conn:
        assert conn.execute(text("SELECT quantity FROM warehouse_lot_stock ORDER BY lot_id")).scalars().all() == [2, 2]
        assert conn.scalar(text("SELECT SUM(quantity) FROM shipment_lot_reserved_stock")) == 0
        assert conn.execute(text("SELECT quantity FROM stock_lot_movements ORDER BY lot_id")).scalars().all() == [-2, -1]
        assert conn.scalar(text("SELECT state FROM shipment_lot_reservations")) == "FINALIZED"


def test_failed_second_lot_rolls_back_entire_dispatch(ledger):
    with ledger.begin() as conn:
        conn.execute(text("UPDATE warehouse_lot_stock SET quantity=0 WHERE lot_id=11"))
    with pytest.raises(ConflictException):
        process_record(ledger, message(), finalize)
    with ledger.connect() as conn:
        assert conn.scalar(text("SELECT quantity FROM warehouse_lot_stock WHERE lot_id=10")) == 4
        assert conn.scalar(text("SELECT SUM(quantity) FROM shipment_lot_reserved_stock")) == 3
        assert conn.scalar(text("SELECT COUNT(*) FROM stock_lot_movements")) == 0
        assert conn.scalar(text("SELECT state FROM shipment_lot_reservations")) == "RESERVED"


def test_legacy_shipments_already_debited_at_checkout_are_skipped(ledger):
    with ledger.begin() as conn:
        conn.execute(text("DELETE FROM shipment_lot_reservations"))
    process_record(ledger, message(), finalize)
    with ledger.connect() as conn:
        assert conn.scalar(text("SELECT SUM(quantity) FROM warehouse_lot_stock")) == 7
        assert conn.scalar(text("SELECT COUNT(*) FROM stock_lot_movements")) == 0

def test_reserved_stock_is_unavailable_for_another_allocation(ledger):
    from common.stock import lots, shipment_lots

    with ledger.begin() as conn:
        available = shipment_lots.available(conn, "DC-01", 1, {10: 4, 11: 3})
        assert available == {10: 2, 11: 2}
        assert lots.allocate_outbound(available, 3) == {10: -2, 11: -1}
        with pytest.raises(ConflictException):
            lots.allocate_outbound(available, 5)


def test_pre_dispatch_cancel_releases_reservation_without_movement(ledger):
    from common.stock.shipment_lots import restore

    with ledger.begin() as conn:
        conn.execute(text("UPDATE shipments SET status='CANCELED'"))
        assert restore(conn, 3, "cancel")
        assert restore(conn, 3, "cancel")
        assert conn.scalar(text("SELECT SUM(quantity) FROM warehouse_lot_stock")) == 7
        assert conn.scalar(text("SELECT SUM(quantity) FROM shipment_lot_reserved_stock")) == 0
        assert conn.scalar(text("SELECT state FROM shipment_lot_reservations")) == "RELEASED"
        assert conn.scalar(text("SELECT COUNT(*) FROM stock_lot_movements")) == 0
