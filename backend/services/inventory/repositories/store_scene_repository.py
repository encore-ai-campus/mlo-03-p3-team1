from sqlalchemy import text

from common.stock.queries import STORE_TYPE


def read_scene(conn, store_code):
    return conn.execute(text("""
        SELECT w.capacity, s.size, s.visitor_count
        FROM warehouse w LEFT JOIN store_scenes s ON s.warehouse_id=w.warehouse_id
        WHERE w.warehouse_id=:store_code AND w.facility_type=:store_type
    """), {"store_code": store_code, "store_type": STORE_TYPE}).mappings().first()


def save_scene(conn, store_code, size, visitor_count):
    conn.execute(text("""
        INSERT INTO store_scenes (warehouse_id, size, visitor_count)
        VALUES (:store_code, :size, :visitor_count)
        ON DUPLICATE KEY UPDATE size=VALUES(size), visitor_count=VALUES(visitor_count)
    """), {"store_code": store_code, "size": size, "visitor_count": visitor_count})

def save_visitor_count_for_all(conn, visitor_count):
    conn.execute(text("""
        INSERT INTO store_scenes (warehouse_id, size, visitor_count)
        SELECT warehouse_id,
               CASE WHEN capacity < 3000 THEN 'small'
                    WHEN capacity < 10000 THEN 'medium'
                    ELSE 'large' END,
               :visitor_count
        FROM warehouse WHERE facility_type=:store_type
        ON DUPLICATE KEY UPDATE visitor_count=VALUES(visitor_count)
    """), {"visitor_count": visitor_count, "store_type": STORE_TYPE})
    return conn.scalar(text("""
        SELECT COUNT(*) FROM store_scenes s
        JOIN warehouse w USING (warehouse_id)
        WHERE w.facility_type=:store_type
    """), {"store_type": STORE_TYPE})
