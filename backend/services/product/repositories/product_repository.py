from sqlalchemy import bindparam, text

from common.stock import shipment_lots
from common.stock.ledger import CENTERS, change_stock

from .catalog_repository import DISCLOSURE_FIELDS


def options(conn):
    categories = conn.execute(text("""
        SELECT c.category_id, c.category_name AS name, p.category_name AS parent_name
        FROM product_categories c JOIN product_categories p ON p.category_id=c.parent_id
        WHERE c.depth=2 ORDER BY p.sort_order, c.sort_order, c.category_id
    """)).mappings().all()
    centers = conn.execute(text("""
        SELECT warehouse_id, name FROM warehouse
        WHERE facility_type IN :kinds ORDER BY warehouse_id
    """).bindparams(bindparam("kinds", expanding=True)), {"kinds": CENTERS}).mappings().all()
    return {"categories": categories, "centers": centers}


def insert_product(conn, data):
    params = data.model_dump(mode="json", exclude={"disclosure"})
    pid = conn.execute(text("""
        INSERT INTO products (source, source_goods_no, brand_name, product_name, category_id,
                              list_price, sale_price, image_url, flags, collected_at)
        VALUES ('OMNI', :source_goods_no, :brand_name, :product_name, :category_id,
                :list_price, :sale_price, :image_url, :flags, CURRENT_TIMESTAMP)
    """), params).lastrowid
    params["pid"] = pid
    conn.execute(text("""
        INSERT INTO product_category_links (product_id, category_id, collected_at)
        VALUES (:pid, :category_id, CURRENT_TIMESTAMP)
    """), params)
    conn.execute(text(f"""
        INSERT INTO product_disclosures (product_id, origin, {", ".join(DISCLOSURE_FIELDS)})
        VALUES (:pid, 'ADMIN', {", ".join(":" + field for field in DISCLOSURE_FIELDS)})
    """), {"pid": pid, **data.disclosure.model_dump()})
    if not shipment_lots.enabled(conn, write=True):
        conn.execute(text("INSERT INTO product_stock (product_id, quantity) VALUES (:pid, 0)"), params)
    if data.quantity:
        change_stock(conn, [(data.warehouse_id, pid, data.quantity)], "입고")
    elif not shipment_lots.enabled(conn, write=True):
        conn.execute(text("""
            INSERT INTO warehouse_stock (warehouse_id, product_id, quantity)
            VALUES (:warehouse_id, :pid, 0)
        """), params)
    return pid


def verified_product(conn, pid):
    # 재발행 시점에는 재고가 이미 이동했을 수 있어 현재 수량은 이벤트에 포함하지 않는다.
    row = conn.execute(text(f"""
        SELECT p.product_id, p.source, p.source_goods_no, p.brand_name, p.product_name,
               p.category_id, p.list_price, p.sale_price, p.image_url, p.flags,
               d.product_id AS disclosure_id, {", ".join("d." + field for field in DISCLOSURE_FIELDS)}
        FROM products p
        JOIN product_category_links l ON l.product_id=p.product_id AND l.category_id=p.category_id
        LEFT JOIN product_disclosures d ON d.product_id=p.product_id
        JOIN {shipment_lots.product_balances(conn)} s ON s.product_id=p.product_id
        WHERE p.product_id=:pid AND p.source='OMNI'
          AND s.quantity=(SELECT COALESCE(SUM(w.quantity), 0) FROM {shipment_lots.site_balances(conn)} w WHERE w.product_id=p.product_id)
    """), {"pid": pid}).mappings().first()
    if row is None:
        return None
    event = dict(row)
    disclosure = {field: event.pop(field) for field in DISCLOSURE_FIELDS}
    # 고시가 없는 기존 상품도 재발행할 수 있도록 null로 보낸다.
    event["disclosure"] = disclosure if event.pop("disclosure_id") is not None else None
    return event
