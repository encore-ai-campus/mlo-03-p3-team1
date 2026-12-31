from sqlalchemy import text

from common.stock.queries import STORE_TYPE


DEFAULT_SIZE = "CASE WHEN w.capacity < 3000 THEN 'small' WHEN w.capacity < 10000 THEN 'medium' ELSE 'large' END"
DEFAULT_VISITORS = "CASE WHEN w.capacity < 3000 THEN 3 WHEN w.capacity < 10000 THEN 6 ELSE 10 END"
SCENE_COLUMNS = f"""w.warehouse_id, w.name,
    COALESCE(s.size, {DEFAULT_SIZE}) AS size,
    COALESCE(s.visitor_count, {DEFAULT_VISITORS}) AS visitor_count,
    COALESCE(s.simulation_running, 1) AS running"""
STORE_SCENES = """FROM warehouse w LEFT JOIN store_scenes s USING (warehouse_id)
    WHERE w.facility_type=:store_type"""


def read_scene(conn, store_code):
    return conn.execute(text(f"""
        SELECT {SCENE_COLUMNS} {STORE_SCENES} AND w.warehouse_id=:store_code
    """), {"store_code": store_code, "store_type": STORE_TYPE}).mappings().first()


def list_scenes(conn):
    return conn.execute(text(f"""
        SELECT {SCENE_COLUMNS}, w.address {STORE_SCENES} ORDER BY w.name, w.warehouse_id
    """), {"store_type": STORE_TYPE}).mappings().all()


def save_scene(conn, store_code, size, visitor_count):
    conn.execute(text("""
        INSERT INTO store_scenes (warehouse_id, size, visitor_count)
        VALUES (:store_code, :size, :visitor_count)
        ON DUPLICATE KEY UPDATE size=VALUES(size), visitor_count=VALUES(visitor_count)
    """), {"store_code": store_code, "size": size, "visitor_count": visitor_count})


def save_visitor_count_for_all(conn, visitor_count):
    conn.execute(text(f"""
        INSERT INTO store_scenes (warehouse_id, size, visitor_count)
        SELECT w.warehouse_id, {DEFAULT_SIZE}, :visitor_count
        FROM warehouse w WHERE w.facility_type=:store_type
        ON DUPLICATE KEY UPDATE visitor_count=VALUES(visitor_count)
    """), {"visitor_count": visitor_count, "store_type": STORE_TYPE})
    return count_stores(conn)


def save_visitor_assignments(conn, rows):
    if rows:
        conn.execute(text("""
            INSERT INTO store_scenes (warehouse_id, size, visitor_count)
            VALUES (:warehouse_id, :size, :visitor_count)
            ON DUPLICATE KEY UPDATE visitor_count=VALUES(visitor_count)
        """), rows)


def save_simulation_status(conn, running, store_code=None):
    conn.execute(text(f"""
        INSERT INTO store_scenes (warehouse_id, size, visitor_count, simulation_running)
        SELECT w.warehouse_id, {DEFAULT_SIZE}, {DEFAULT_VISITORS}, :running
        FROM warehouse w
        WHERE w.facility_type=:store_type AND (:store_code IS NULL OR w.warehouse_id=:store_code)
        ON DUPLICATE KEY UPDATE simulation_running=VALUES(simulation_running)
    """), {"running": running, "store_code": store_code, "store_type": STORE_TYPE})


def count_stores(conn):
    return conn.scalar(text("""
        SELECT COUNT(*) FROM warehouse WHERE facility_type=:store_type
    """), {"store_type": STORE_TYPE})
