"""Split the current warehouse stock into reproducible, generated LOTs.

Run only after inventory_lots.sql has been applied and while stock writers are idle.
The receipt and expiry dates are generated, never observed supplier dates.
"""

import argparse
import re
from datetime import date, timedelta
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL


BATCH_PRODUCTS = 100
LOT_SLOTS = 4


def shelf_months(description):
    """Use a manufacturer-based shelf life only when the disclosure states one."""
    if not description or "제조" not in description:
        return None
    match = re.search(r"(\d+)\s*(개월|년)", description)
    if not match:
        return None
    months = int(match.group(1)) * (12 if match.group(2) == "년" else 1)
    return months if 3 <= months <= 120 else None


def lot_dates(product_id, slot, as_of, months):
    """Return dates that get newer as the slot, and so the lot_id, increases."""
    if slot == 3:
        age = 15 + product_id % 10
    elif slot == 2:
        age = 40 + product_id % 20
    elif slot == 1:
        age = 70 + product_id % 20
    elif months and months >= 6 and product_id % 5 == 0:
        age = max(120, months * 30 - 25)
    else:
        age = 120 + product_id % 30
    received = as_of - timedelta(days=age)
    manufactured = received - timedelta(days=7) if months else None
    expires = manufactured + timedelta(days=months * 30) if manufactured else None
    return received, manufactured, expires


def engine_from_env():
    config = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    required = ("DB_HOST", "DB_USER", "DB_PASSWORD", "DB_NAME")
    missing = [name for name in required if not config.get(name)]
    if missing:
        raise RuntimeError("Missing DB settings: " + ", ".join(missing))
    url = URL.create(
        "mysql+pymysql", username=config["DB_USER"], password=config["DB_PASSWORD"],
        host=config["DB_HOST"], port=int(config.get("DB_PORT") or 3306),
        database=config["DB_NAME"], query={"charset": "utf8mb4"},
    )
    return create_engine(url, hide_parameters=True, pool_pre_ping=True)


def source_rows(connection):
    return connection.execute(text("""
        SELECT p.product_id, d.shelf_life
        FROM products AS p
        LEFT JOIN product_disclosures AS d ON d.product_id = p.product_id
        ORDER BY p.product_id
    """)).mappings().all()


def prepare_lots(connection, products, as_of):
    rows = []
    for product in products:
        product_id = product["product_id"]
        months = shelf_months(product["shelf_life"])
        for slot in range(LOT_SLOTS):
            received, manufactured, expires = lot_dates(product_id, slot, as_of, months)
            rows.append({"product_id": product_id, "lot_code": f"GEN-{slot:02d}",
                         "received": received, "manufactured": manufactured, "expires": expires})
    existing = connection.execute(text("""
        SELECT product_id, lot_code, received_on, manufactured_on, expires_on, date_status
        FROM inventory_lots ORDER BY product_id, lot_code
    """)).all()
    if existing:
        expected = [(row["product_id"], row["lot_code"], row["received"],
                     row["manufactured"], row["expires"], "GENERATED") for row in rows]
        if [tuple(row) for row in existing] != expected:
            raise RuntimeError("Existing LOT baseline differs from this generation plan")
        return len(rows)
    connection.execute(text("""
        INSERT INTO inventory_lots
            (product_id, lot_code, received_on, manufactured_on, expires_on, date_status)
        VALUES (:product_id, :lot_code, :received, :manufactured, :expires, 'GENERATED')
    """), rows)
    return len(rows)


INSERT_LOT_STOCK = text("""
    INSERT INTO warehouse_lot_stock (warehouse_id, product_id, lot_id, quantity)
    SELECT ws.warehouse_id, ws.product_id, lot.lot_id, {quantity}
    FROM warehouse_stock AS ws
    JOIN inventory_lots AS lot
      ON lot.product_id = ws.product_id
     AND lot.lot_code = CONCAT('GEN-', LPAD({slot}, 2, '0'))
    WHERE ws.product_id BETWEEN :low_id AND :high_id AND ws.quantity > {minimum}
""")


def insert_statement(second=False):
    raw_slot = "MOD(CRC32(CONCAT(ws.warehouse_id, ':', ws.product_id)), 4)"
    slot = f"MOD({raw_slot} + 1, 4)" if second else raw_slot
    quantity = "ws.quantity DIV 2" if second else "(ws.quantity + 1) DIV 2"
    minimum = "1" if second else "0"
    return text(INSERT_LOT_STOCK.text.format(slot=slot, quantity=quantity, minimum=minimum))


def range_totals(connection, low_id, high_id):
    params = {"low_id": low_id, "high_id": high_id}
    source = connection.execute(text("""
        SELECT COUNT(*) AS rows_count, COALESCE(SUM(quantity), 0) AS units,
               COALESCE(SUM(quantity > 1), 0) AS split_rows
        FROM warehouse_stock WHERE product_id BETWEEN :low_id AND :high_id
    """), params).mappings().one()
    target = connection.execute(text("""
        SELECT COUNT(*) AS rows_count, COALESCE(SUM(quantity), 0) AS units
        FROM warehouse_lot_stock WHERE product_id BETWEEN :low_id AND :high_id
    """), params).mappings().one()
    return source, target


def verify_range(connection, low_id, high_id):
    mismatch = connection.execute(text("""
        SELECT ws.warehouse_id, ws.product_id
        FROM warehouse_stock AS ws
        LEFT JOIN (
            SELECT warehouse_id, product_id, SUM(quantity) AS quantity
            FROM warehouse_lot_stock
            WHERE product_id BETWEEN :low_id AND :high_id
            GROUP BY warehouse_id, product_id
        ) AS lots ON lots.warehouse_id = ws.warehouse_id AND lots.product_id = ws.product_id
        WHERE ws.product_id BETWEEN :low_id AND :high_id
          AND ws.quantity <> COALESCE(lots.quantity, 0)
        LIMIT 1
    """), {"low_id": low_id, "high_id": high_id}).first()
    if mismatch:
        raise RuntimeError(f"LOT quantity differs from warehouse_stock at {mismatch}")


def run(as_of, apply):
    engine = engine_from_env()
    try:
        with engine.connect() as connection:
            products = source_rows(connection)
            counts = connection.execute(text("""
                SELECT (SELECT COUNT(*) FROM warehouse_stock) AS stock_rows,
                       (SELECT COALESCE(SUM(quantity), 0) FROM warehouse_stock) AS stock_units,
                       (SELECT MAX(movement_id) FROM stock_movements) AS last_movement
            """)).mappings().one()
            mismatch = connection.execute(text("""
                SELECT ps.product_id FROM product_stock AS ps
                LEFT JOIN (SELECT product_id, SUM(quantity) AS quantity
                           FROM warehouse_stock GROUP BY product_id) AS ws
                  ON ws.product_id = ps.product_id
                WHERE ps.quantity <> COALESCE(ws.quantity, 0) LIMIT 1
            """)).first()
            if mismatch:
                raise RuntimeError(f"product_stock and warehouse_stock differ at {mismatch}")
        print(f"as_of={as_of} products={len(products)} stock_rows={counts['stock_rows']} "
              f"stock_units={counts['stock_units']} last_movement={counts['last_movement']}", flush=True)
        if not apply:
            print("Dry run only. Add --apply to write generated LOTs.", flush=True)
            return
        with engine.begin() as connection:
            total_lots = prepare_lots(connection, products, as_of)
        print(f"created_lots={total_lots}", flush=True)
        first_insert, second_insert = insert_statement(), insert_statement(second=True)
        product_ids = [row["product_id"] for row in products]
        for position in range(0, len(product_ids), BATCH_PRODUCTS):
            group = product_ids[position:position + BATCH_PRODUCTS]
            low_id, high_id = group[0], group[-1]
            with engine.begin() as connection:
                params = {"low_id": low_id, "high_id": high_id}
                existing_rows = connection.scalar(text("""
                    SELECT COUNT(*) FROM warehouse_lot_stock
                    WHERE product_id BETWEEN :low_id AND :high_id
                """), params)
                if not existing_rows:
                    connection.execute(first_insert, params)
                    connection.execute(second_insert, params)
                source, target = range_totals(connection, low_id, high_id)
                expected_rows = source["rows_count"] + source["split_rows"]
                if target["rows_count"] != expected_rows or target["units"] != source["units"]:
                    raise RuntimeError(f"batch total mismatch at product IDs {low_id}..{high_id}")
                verify_range(connection, low_id, high_id)
            if position % (BATCH_PRODUCTS * 10) == 0 or position + BATCH_PRODUCTS >= len(product_ids):
                print(f"verified_products={min(position + BATCH_PRODUCTS, len(product_ids))}", flush=True)
        with engine.connect() as connection:
            last_movement = connection.scalar(text("SELECT MAX(movement_id) FROM stock_movements"))
            lot_rows = connection.scalar(text("SELECT COUNT(*) FROM warehouse_lot_stock"))
            lot_units = connection.scalar(text("SELECT COALESCE(SUM(quantity), 0) FROM warehouse_lot_stock"))
        print(f"lot_rows={lot_rows} lot_units={lot_units} last_movement={last_movement}", flush=True)
        if last_movement != counts["last_movement"]:
            raise RuntimeError("Stock movements occurred during backfill; reconcile before using LOT balances")
        if lot_units != counts["stock_units"]:
            raise RuntimeError("LOT units differ from the initial warehouse stock snapshot")
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--as-of-date", required=True, type=date.fromisoformat)
    parser.add_argument("--apply", action="store_true")
    arguments = parser.parse_args()
    run(arguments.as_of_date, arguments.apply)
