from sqlalchemy import bindparam, text

from common.stock import shipment_lots
from common.stock.shipment_lots import product_balances, site_balances

from .mongo_inventory_repository import projected_warehouse_totals


def warehouses(conn):
    totals = projected_warehouse_totals()
    stock_column = "0" if totals is not None else "COALESCE(s.qty,0)"
    stock_join = "" if totals is not None else f"""
        LEFT JOIN (
            SELECT warehouse_id, SUM(quantity) AS qty FROM {site_balances(conn)} ws GROUP BY warehouse_id
        ) s USING(warehouse_id)
    """
    rows = conn.execute(text(f"""
        SELECT w.warehouse_id AS id, w.name, w.facility_type AS type, w.region_id AS area,
               w.address, w.longitude AS lon, w.latitude AS lat, w.source, w.capacity, w.delayed_count AS `delayed`,
               {stock_column} AS stock
        FROM warehouse w {stock_join}
        ORDER BY w.region_id, w.warehouse_id
    """)).mappings().all()
    if totals is None:
        return rows
    return [{**row, "stock": totals.get(row["id"], 0)} for row in rows]



def product_select(conn):
    return f"""
    SELECT p.product_id AS id, p.product_name AS name, p.brand_name AS brand, ps.quantity AS total
    FROM {product_balances(conn)} ps JOIN products p USING(product_id)
"""


def search_products(conn, keyword):
    return conn.execute(text(product_select(conn) + """
        WHERE LOCATE(:term, p.product_name) > 0 OR LOCATE(:term, p.brand_name) > 0
           OR CAST(p.product_id AS CHAR) = :term
        ORDER BY (CAST(p.product_id AS CHAR) = :term) DESC, p.product_id LIMIT 50
    """), {"term": keyword}).mappings().all()


def product(conn, product_id):
    return conn.execute(text(product_select(conn) + " WHERE p.product_id=:pid"), {"pid": product_id}).mappings().first()


def allocations(conn, product_id):
    return conn.execute(text(f"""
        SELECT warehouse_id AS id, quantity FROM {site_balances(conn)} ws
        WHERE product_id=:pid AND quantity>0 ORDER BY quantity DESC, warehouse_id
    """), {"pid": product_id}).mappings().all()


def exists(conn, warehouse_id):
    return conn.scalar(text("SELECT 1 FROM warehouse WHERE warehouse_id=:id"), {"id": warehouse_id})


def product_totals(conn, product_ids):
    """요청한 상품의 전국 재고 합계. 전체 LOT 재고를 합산하지 않도록 상품부터 거른다."""
    source = "warehouse_lot_stock" if shipment_lots.enabled(conn) else "product_stock"
    rows = conn.execute(text(f"""
        SELECT product_id, SUM(quantity) FROM {source} WHERE product_id IN :ids GROUP BY product_id
    """).bindparams(bindparam("ids", expanding=True)), {"ids": product_ids})
    return {product_id: int(quantity) for product_id, quantity in rows}


def items(conn, warehouse_id):
    """거점의 상품별 재고. 전국 합계까지 붙이면 전체 LOT 재고를 읽어 수십 초가 걸리므로 product_totals로 따로 읽는다."""
    return conn.execute(text(f"""
        SELECT p.product_id AS id, p.product_name AS name, p.brand_name AS brand, ws.quantity
        FROM {site_balances(conn)} ws JOIN products p USING(product_id)
        WHERE ws.warehouse_id=:id AND ws.quantity>0
        ORDER BY ws.quantity DESC, ws.product_id
    """), {"id": warehouse_id}).mappings().all()
