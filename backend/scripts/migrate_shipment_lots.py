"""Apply and verify the shipment LOT schema using an operator DB account."""

import argparse
from pathlib import Path

from dotenv import dotenv_values, load_dotenv
from sqlalchemy import inspect, text

from common.database.connection import get_engine
from common.shipment import settings
from common.shipment.workflow import utc_now
from common.stock.shipment_lots import ACTIVATION_KEY


MIGRATION = Path(__file__).resolve().parents[1] / "sql/modules/shipment_lot_reservations.sql"
MOVEMENT_ID_START = 1099511627776
MOVEMENT_COLUMNS = {"warehouse_id", "order_id", "reason", "occurred_at", "transfer_id"}


def steps():
    sql = "\n".join(line for line in MIGRATION.read_text(encoding="ascii").splitlines()
                    if not line.lstrip().startswith("--"))
    statements = [part.strip() for part in sql.split(";") if part.strip()]
    if len(statements) != 5:
        raise RuntimeError("Unexpected shipment LOT migration statements")
    return statements


def foreign_keys(conn, table):
    return {key["name"] for key in inspect(conn).get_foreign_keys(table)}


def schema_ready(conn):
    inspector = inspect(conn)
    return (
        all(inspector.has_table(table) for table in
            ("shipment_lot_reservations", "shipment_lot_reserved_stock", "lot_movement_ids"))
        and "fk_warehouse_lot_stock_warehouse" in foreign_keys(conn, "warehouse_lot_stock")
        and "fk_warehouse_lot_stock_warehouse_product" not in foreign_keys(conn, "warehouse_lot_stock")
        and "fk_stock_lot_movements_movement" not in foreign_keys(conn, "stock_lot_movements")
        and MOVEMENT_COLUMNS <= {column["name"] for column in inspector.get_columns("stock_lot_movements")}
    )


def apply(conn):
    lock = "omni.shipment_lot_schema"
    if conn.scalar(text("SELECT GET_LOCK(:lock, 0)"), {"lock": lock}) != 1:
        raise RuntimeError("Another shipment LOT migration is running")
    try:
        conn.execute(text("""
            INSERT IGNORE INTO logistics_settings (setting_key, setting_value, updated_at)
            VALUES (:key, 'false', UTC_TIMESTAMP(6))
        """), {"key": ACTIVATION_KEY})
        conn.commit()
        if schema_ready(conn):
            return
        high = conn.scalar(text("SELECT MAX(movement_id) FROM stock_movements")) or 0
        if high >= MOVEMENT_ID_START:
            raise RuntimeError("Existing movement IDs overlap the independent LOT sequence")

        *create, switch_stock_fk, switch_movement_fk = steps()
        for statement in create:
            conn.exec_driver_sql(statement)
        stock_fks = foreign_keys(conn, "warehouse_lot_stock")
        if "fk_warehouse_lot_stock_warehouse" not in stock_fks:
            if "fk_warehouse_lot_stock_warehouse_product" not in stock_fks:
                raise RuntimeError("Unexpected warehouse LOT foreign keys")
            conn.exec_driver_sql(switch_stock_fk)
        movement_fks = foreign_keys(conn, "stock_lot_movements")
        if "fk_stock_lot_movements_movement" in movement_fks:
            conn.exec_driver_sql(switch_movement_fk)
        conn.commit()
        if not schema_ready(conn):
            raise RuntimeError("Shipment LOT schema verification failed")
    finally:
        conn.execute(text("SELECT RELEASE_LOCK(:lock)"), {"lock": lock})


def wait_for_projection(env_file):
    from datetime import datetime, timedelta, timezone
    from time import monotonic, sleep

    from pymongo import MongoClient
    from services.inventory.repositories.mongo_inventory_repository import (
        STATE_COLLECTION, STATE_ID, WAREHOUSE_COLLECTION, WAREHOUSE_DATABASE,
    )

    config = dotenv_values(env_file)
    until = monotonic() + 600
    with MongoClient(config["INVENTORY_READ_MODEL_MONGO_URI"], tz_aware=True, timeoutMS=5000) as client:
        states = client[config["MONGO_DB"]][STATE_COLLECTION]
        while monotonic() < until:
            state = states.find_one({
                "_id": STATE_ID, "ready": True, "warehouse_projection": True, "lag_records": 0,
                "heartbeat_at": {"$gte": datetime.now(timezone.utc) - timedelta(seconds=15)},
            })
            if state and client[WAREHOUSE_DATABASE][WAREHOUSE_COLLECTION].find_one({
                "generation": state["generation"], "deleted": {"$ne": True},
            }, {"_id": 1}):
                print("MongoDB administrator LOT projection is ready")
                return
            sleep(5)
    raise RuntimeError("MongoDB administrator LOT projection did not become ready")


def activate(conn):
    if not schema_ready(conn):
        raise RuntimeError("Shipment LOT schema is not ready")
    now = utc_now()
    if not settings.worker_alive(conn, now):
        raise RuntimeError("The existing shipment progress worker is not reporting a heartbeat")
    for key in (settings.FLOW_ENABLED, ACTIVATION_KEY):
        conn.execute(text("""
            INSERT INTO logistics_settings (setting_key, setting_value, updated_at)
            VALUES (:key, 'true', :now)
            ON DUPLICATE KEY UPDATE setting_value=VALUES(setting_value), updated_at=VALUES(updated_at)
        """), {"key": key, "now": now})



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--activate", type=Path, metavar="PROJECTION_ENV")
    args = parser.parse_args()
    if not args.env_file.is_file():
        parser.error("Environment file does not exist")
    load_dotenv(args.env_file, override=True)
    if args.activate:
        wait_for_projection(args.activate)
        with get_engine().begin() as conn:
            activate(conn)
        print("Shipment LOT processing activated")
        return
    with get_engine().connect() as conn:
        if args.apply:
            apply(conn)
        if not schema_ready(conn):
            raise SystemExit("Shipment LOT schema is not ready")
    print("Warehouse LOT stock and movement schema verified")


if __name__ == "__main__":
    main()
