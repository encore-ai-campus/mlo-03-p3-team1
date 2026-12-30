"""Compare current LOT holdings with the aggregate ledger and reconcile eligible gaps."""

import argparse
import json
import os
from contextlib import nullcontext
from pathlib import Path

from lot_inventory_io import maria


def mismatches(conn, warehouse_id):
    with conn.cursor() as cursor:
        cursor.execute("""
            SELECT w.product_id, CAST(w.quantity AS SIGNED) - CAST(COALESCE(l.quantity, 0) AS SIGNED) AS difference
            FROM warehouse_stock w
            LEFT JOIN (SELECT product_id, SUM(quantity) quantity FROM warehouse_lot_stock
                       WHERE warehouse_id=%s GROUP BY product_id) l USING (product_id)
            WHERE w.warehouse_id=%s AND w.quantity<>COALESCE(l.quantity, 0)
            ORDER BY w.product_id
        """, (warehouse_id, warehouse_id))
        return [(pid, int(difference)) for pid, difference in cursor]


def reconcile(conn, warehouse_id, product_id, journal):
    with conn.cursor() as cursor:
        cursor.execute("SELECT quantity FROM product_stock WHERE product_id=%s FOR UPDATE", (product_id,))
        if cursor.fetchone() is None:
            return False
        cursor.execute("SELECT quantity FROM warehouse_stock WHERE warehouse_id=%s AND product_id=%s FOR UPDATE",
                       (warehouse_id, product_id))
        source = cursor.fetchone()
        if source is None:
            return False
        cursor.execute("""
            SELECT w.lot_id,w.quantity,l.date_status FROM warehouse_lot_stock w
            JOIN inventory_lots l USING(lot_id) WHERE w.warehouse_id=%s AND w.product_id=%s
            ORDER BY w.lot_id DESC FOR UPDATE
        """, (warehouse_id, product_id))
        previous = cursor.fetchall()
        difference = source[0] - sum(row[1] for row in previous)
        if not difference:
            return False
        if difference < 0 and -difference > sum(row[1] for row in previous if row[2] != "VERIFIED"):
            raise ValueError(f"Verified LOT reconciliation requires stock evidence: {warehouse_id}/{product_id}")
        print(json.dumps({"warehouse_id": warehouse_id, "product_id": product_id, "aggregate": source[0],
                          "previous": previous, "difference": difference}), file=journal, flush=True)
        os.fsync(journal.fileno())
        if difference > 0:
            cursor.execute("""
                INSERT INTO inventory_lots (product_id,lot_code,received_on,date_status)
                VALUES (%s,'RECONCILED-STOCK',CURRENT_DATE,'UNKNOWN')
                ON DUPLICATE KEY UPDATE lot_id=LAST_INSERT_ID(lot_id)
            """, (product_id,))
            cursor.execute("""
                INSERT INTO warehouse_lot_stock (warehouse_id,product_id,lot_id,quantity)
                VALUES (%s,%s,%s,%s) ON DUPLICATE KEY UPDATE quantity=quantity+VALUES(quantity)
            """, (warehouse_id, product_id, cursor.lastrowid, difference))
        else:
            remaining = -difference
            for lot_id, quantity, date_status in previous:
                if date_status == "VERIFIED":
                    continue
                used = min(quantity, remaining)
                if used:
                    cursor.execute("""
                        UPDATE warehouse_lot_stock SET quantity=quantity-%s
                        WHERE warehouse_id=%s AND product_id=%s AND lot_id=%s
                    """, (used, warehouse_id, product_id, lot_id))
                    remaining -= used
                if not remaining:
                    break
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--warehouse", action="append")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--journal", type=Path)
    args = parser.parse_args()
    if args.apply and args.journal is None:
        parser.error("--apply requires --journal for original LOT values")
    count = 0
    applied = 0
    with maria() as conn:
        with conn.cursor() as cursor:
            cursor.execute("SELECT warehouse_id FROM warehouse ORDER BY warehouse_id")
            sites = [row[0] for row in cursor]
        if args.warehouse and not set(args.warehouse).issubset(sites):
            parser.error("Unknown warehouse")
        with args.journal.open("x", encoding="utf-8") if args.apply else nullcontext() as journal:
            for site in args.warehouse or sites:
                candidates = mismatches(conn, site)
                conn.rollback()
                count += len(candidates)
                for product_id, difference in candidates:
                    print(f"{site} {product_id} {difference:+d}", flush=True)
                    if args.apply:
                        applied += reconcile(conn, site, product_id, journal)
                        conn.commit()
        print(f"LOT discrepancies: {count}; reconciled: {applied}", flush=True)


if __name__ == "__main__":
    main()
