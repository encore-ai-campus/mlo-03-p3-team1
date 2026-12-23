"""Copy the sales site's search data into a fresh, loopback-only MariaDB database."""

import argparse
import os
from pathlib import Path

import pymysql
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
MODULES = ROOT / "backend" / "sql" / "modules"
DATABASE = "search_bench_real"
ONLINE_WAREHOUSES = "w.facility_type IN ('중앙 물류센터', '지역 물류센터')"
TABLES = {
    "product_categories": ("category_id, parent_id, category_name, depth, sort_order, "
                           "source_disp_cat_no, created_at", "ORDER BY depth, category_id"),
    "products": ("product_id, category_id, source, source_goods_no, brand_name, product_name, "
                 "list_price, sale_price, rating_pct, review_count, review_count_capped, flags, "
                 "image_url, collected_at, created_at, updated_at", ""),
    "product_category_links": ("product_id, category_id, display_rank, collected_at", ""),
    "product_stock": ("product_id, quantity, updated_at", ""),
    "warehouse": ("warehouse_id, name, facility_type, region_id, longitude, latitude, source, capacity, delayed_count",
                  f"w WHERE {ONLINE_WAREHOUSES}"),
    "warehouse_stock": ("ws.warehouse_id, ws.product_id, ws.quantity, ws.updated_at",
                        f"ws JOIN warehouse w ON w.warehouse_id = ws.warehouse_id WHERE {ONLINE_WAREHOUSES}"),
    "reviews": ("product_id", ""),
    "wishlists": ("product_id", ""),
}


def read_snapshot(settings):
    with pymysql.connect(
        host=settings["DB_HOST"], port=int(settings.get("DB_PORT") or 3306),
        user=settings["DB_USER"], password=settings["DB_PASSWORD"], database=settings["DB_NAME"],
        charset="utf8mb4", connect_timeout=10, read_timeout=30,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            snapshot = {}
            for table, (columns, suffix) in TABLES.items():
                cursor.execute(f"SELECT {columns} FROM {table} {suffix}")
                snapshot[table] = ([column[0] for column in cursor.description], cursor.fetchall())
        connection.rollback()
    if not snapshot["products"][1]:
        raise ValueError("The source product catalog is empty.")
    return snapshot


def apply_module(cursor, name, tables=None):
    lines = (MODULES / name).read_text(encoding="utf-8").splitlines()
    source = "\n".join(line for line in lines if not line.lstrip().startswith("--"))
    for statement in source.split(";"):
        if statement.strip() and (tables is None or statement.split()[2] in tables):
            cursor.execute(statement)


def write_snapshot(snapshot, port):
    with pymysql.connect(
        host="127.0.0.1", port=port, user=os.getenv("DB_USER", "root"),
        password=os.environ["DB_PASSWORD"], charset="utf8mb4", connect_timeout=5,
    ) as connection:
        with connection.cursor() as cursor:
            cursor.execute(f"CREATE DATABASE {DATABASE} CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci")
            connection.select_db(DATABASE)
            apply_module(cursor, "product_catalog.sql")
            cursor.execute("""CREATE TABLE product_stock (
                product_id BIGINT UNSIGNED PRIMARY KEY, quantity INT UNSIGNED NOT NULL,
                updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
            ) ENGINE=InnoDB""")
            apply_module(cursor, "warehouse.sql")
            apply_module(cursor, "users.sql", tables={"users", "user_sessions"})
            # The search query only needs actual product-level counts, so omit member and review data.
            for table in ("reviews", "wishlists"):
                cursor.execute(f"CREATE TABLE {table} (product_id BIGINT UNSIGNED NOT NULL, INDEX (product_id)) ENGINE=InnoDB")
            for table, (columns, rows) in snapshot.items():
                if rows:
                    placeholders = ", ".join(["%s"] * len(columns))
                    cursor.executemany(f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})", rows)
        connection.commit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-env", type=Path, required=True, help="Dotenv file for the source MariaDB")
    parser.add_argument("--port", type=int, required=True, help="Port of a disposable local MariaDB instance")
    args = parser.parse_args()
    if not args.source_env.is_file():
        parser.error("--source-env must point to an existing file")
    snapshot = read_snapshot(dotenv_values(args.source_env))
    write_snapshot(snapshot, args.port)
    print(f"Created {DATABASE} on 127.0.0.1:{args.port}")
    for table, (_, rows) in snapshot.items():
        print(f"{table}: {len(rows):,}")


if __name__ == "__main__":
    main()
