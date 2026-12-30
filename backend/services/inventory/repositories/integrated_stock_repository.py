from sqlalchemy import text


def warehouse_stock(conn, warehouse_id, status, threshold, query, limit, offset):
    search_filter = ""
    params = {"warehouse_id": warehouse_id, "threshold": threshold, "limit": limit, "offset": offset}
    if query:
        search_filter = """
            WHERE INSTR(LOWER(p.product_name), LOWER(:query)) > 0
               OR INSTR(LOWER(p.brand_name), LOWER(:query)) > 0
               OR p.product_id = :product_id
        """
        params["query"] = query
        product_id = int(query) if query.isascii() and query.isdecimal() else None
        params["product_id"] = product_id if product_id is not None and product_id < 2**63 else None

    quantity_filter = {
        "all": "",
        "out": "HAVING SUM(quantity) = 0",
        "low": "HAVING SUM(quantity) BETWEEN 1 AND :threshold",
    }[status]
    stock = f"""
        FROM (
            SELECT product_id, SUM(quantity) AS quantity
            FROM warehouse_lot_stock
            WHERE warehouse_id = :warehouse_id
            GROUP BY product_id
            {quantity_filter}
        ) s JOIN products p ON p.product_id = s.product_id
        {search_filter}
    """
    total = conn.scalar(text(f"SELECT COUNT(*) {stock}"), params)
    rows = conn.execute(text(f"""
        SELECT p.product_id, p.product_name, p.brand_name, s.quantity
        {stock}
        ORDER BY p.product_id
        LIMIT :limit OFFSET :offset
    """), params).mappings().all()
    return total, rows


def product_stock(conn, product_id):
    return conn.execute(text("""
        SELECT p.product_name, w.warehouse_id, w.name, w.facility_type AS type,
               w.latitude AS lat, w.longitude AS lon, s.quantity
        FROM products p
        LEFT JOIN (
            SELECT product_id, warehouse_id, SUM(quantity) AS quantity
            FROM warehouse_lot_stock
            WHERE product_id = :product_id
            GROUP BY product_id, warehouse_id
        ) s ON s.product_id = p.product_id
        LEFT JOIN warehouse w ON w.warehouse_id = s.warehouse_id
        WHERE p.product_id = :product_id
        ORDER BY w.warehouse_id
    """), {"product_id": product_id}).mappings().all()
