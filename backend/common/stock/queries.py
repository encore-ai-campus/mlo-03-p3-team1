from sqlalchemy import Connection, bindparam, text

from .ledger import online_stock
from .shipment_lots import site_balances

STORE_TYPE = "오프라인 매장"


def read_stores(connection: Connection):
    rows = connection.execute(text("""
        SELECT warehouse_id AS code, name, region_id, address,
               latitude AS lat, longitude AS lon
        FROM warehouse
        WHERE facility_type = :store_type
        ORDER BY warehouse_id
    """), {"store_type": STORE_TYPE}).mappings()
    return [dict(row) for row in rows]


def read_stock_by_store(connection: Connection, store_code: str):
    rows = connection.execute(text(f"""
        SELECT ws.product_id, ws.quantity
        FROM warehouse w
        LEFT JOIN {site_balances(connection)} ws
            ON ws.warehouse_id = w.warehouse_id AND ws.quantity > 0
        WHERE w.warehouse_id = :store_code AND w.facility_type = :store_type
    """), {"store_code": store_code, "store_type": STORE_TYPE}).all()
    if not rows:
        return None
    return {product_id: quantity for product_id, quantity in rows if product_id is not None}


def read_stock_by_product(connection: Connection, product_id: int):
    rows = connection.execute(text(f"""
        SELECT ws.warehouse_id, ws.quantity
        FROM {site_balances(connection)} ws JOIN warehouse w USING (warehouse_id)
        WHERE ws.product_id = :product_id AND ws.quantity > 0
          AND w.facility_type = :store_type
    """), {"product_id": product_id, "store_type": STORE_TYPE})
    return {store_code: quantity for store_code, quantity in rows}


def read_stock(connection, ids):
    """상품 ID별 현재 온라인 재고(물류센터 재고 합계). 센터 재고가 없는 상품은 0(품절), 없는 상품은 빠진다."""
    ids = list(dict.fromkeys(ids))
    if not ids:
        return {}
    rows = connection.execute(text(f"""
        SELECT p.product_id, CAST(COALESCE(st.quantity,0) AS UNSIGNED)
        FROM products p LEFT JOIN {online_stock(connection, "IN :ids")} st USING(product_id)
        WHERE p.product_id IN :ids
    """).bindparams(bindparam("ids", expanding=True)), {"ids": ids})
    return {product_id: stock for product_id, stock in rows}
