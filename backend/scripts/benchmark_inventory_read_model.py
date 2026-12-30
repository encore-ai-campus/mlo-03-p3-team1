"""Compare nationwide product stock reads in isolated local MariaDB and MongoDB."""

import argparse
import json
import math
import os
import random
import statistics
from concurrent.futures import ThreadPoolExecutor
from itertools import groupby
from time import perf_counter
from uuid import uuid4

from bson import BSON
from pymongo import MongoClient
from sqlalchemy import URL, create_engine, text

from services.inventory.repositories.integrated_stock_repository import product_stock


DDL = (
    """CREATE TABLE products (
        product_id BIGINT UNSIGNED PRIMARY KEY, product_name VARCHAR(120) NOT NULL
    ) ENGINE=InnoDB""",
    """CREATE TABLE warehouse (
        warehouse_id VARCHAR(32) PRIMARY KEY, name VARCHAR(160) NOT NULL,
        facility_type VARCHAR(32) NOT NULL, longitude DECIMAL(10,7), latitude DECIMAL(10,7)
    ) ENGINE=InnoDB""",
    """CREATE TABLE warehouse_lot_stock (
        warehouse_id VARCHAR(32) NOT NULL, product_id BIGINT UNSIGNED NOT NULL,
        lot_id BIGINT UNSIGNED NOT NULL, quantity INT UNSIGNED NOT NULL,
        PRIMARY KEY (warehouse_id, product_id, lot_id),
        KEY ix_warehouse_lot_stock_lot (lot_id, warehouse_id),
        KEY ix_product_lot (product_id, lot_id)
    ) ENGINE=InnoDB""",
    """CREATE TABLE warehouse_stock (
        warehouse_id VARCHAR(32) NOT NULL, product_id BIGINT UNSIGNED NOT NULL, quantity INT UNSIGNED NOT NULL,
        PRIMARY KEY (warehouse_id, product_id), KEY ix_ws_product (product_id, quantity)
    ) ENGINE=InnoDB""",
)
ROLLUP_ROWS = """
    SELECT p.product_id, p.product_name, w.warehouse_id, w.name, w.facility_type AS type,
           w.latitude AS lat, w.longitude AS lon, s.quantity
    FROM products p
    LEFT JOIN warehouse_stock s ON s.product_id = p.product_id
    LEFT JOIN warehouse w ON w.warehouse_id = s.warehouse_id
"""


def seed(engine, product_count):
    rng = random.Random(20261230)
    locations = [
        {"id": f"ST-{n:04d}", "kind": "오프라인 매장", "lon": 126 + n % 187 / 100, "lat": 34 + n % 147 / 100}
        for n in range(1, 1516)
    ]
    lot_insert = text("""
        INSERT INTO warehouse_lot_stock (warehouse_id, product_id, lot_id, quantity)
        VALUES (:warehouse_id, :product_id, :lot_id, :quantity)
    """)
    with engine.begin() as conn:
        for statement in DDL:
            conn.execute(text(statement))
        conn.execute(text("INSERT INTO warehouse VALUES (:id,:id,:kind,:lon,:lat)"), locations)
        conn.execute(text("INSERT INTO products VALUES (:id,:name)"),
                     [{"id": n, "name": f"상품 {n:05d}"} for n in range(1, product_count + 1)])
        for product_id in range(1, product_count + 1):
            percentile = (product_id - 1) / (product_count - 1)
            if percentile <= 0.5:
                locations_per_product = round(80 + 128 * percentile)
            elif percentile <= 0.95:
                locations_per_product = round(144 + 83 * (percentile - 0.5) / 0.45)
            else:
                locations_per_product = round(227 + 10 * (percentile - 0.95) / 0.05)
            conn.execute(lot_insert, [
                {"warehouse_id": location["id"], "product_id": product_id, "lot_id": lot_id,
                 "quantity": rng.randrange(16)}
                for location in rng.sample(locations, locations_per_product) for lot_id in (1, 2)
            ])
        conn.execute(text("""
            INSERT INTO warehouse_stock (warehouse_id, product_id, quantity)
            SELECT warehouse_id, product_id, SUM(quantity) FROM warehouse_lot_stock
            GROUP BY warehouse_id, product_id
        """))


def stock_document(product_id, rows):
    rows = list(rows)
    locations = [
        {"warehouse_id": row["warehouse_id"], "name": row["name"], "type": row["type"],
         "lat": float(row["lat"]), "lon": float(row["lon"]), "quantity": int(row["quantity"])}
        for row in rows if row["warehouse_id"] is not None
    ]
    return {"_id": product_id, "product_name": rows[0]["product_name"], "locations": locations,
            "total_quantity": sum(row["quantity"] for row in locations)}


def build_read_model(engine, collection):
    query = text(ROLLUP_ROWS + " ORDER BY p.product_id, w.warehouse_id")
    with engine.connect().execution_options(stream_results=True) as conn:
        rows = conn.execute(query).mappings()
        pending = []
        for product_id, allocations in groupby(rows, key=lambda row: row["product_id"]):
            pending.append(stock_document(product_id, allocations))
            if len(pending) == 200:
                collection.insert_many(pending)
                pending.clear()
        if pending:
            collection.insert_many(pending)


def product_readers(engine, collection):
    rollup_query = text(ROLLUP_ROWS + " WHERE p.product_id=:product_id ORDER BY w.warehouse_id")

    def read_lot(product_id):
        with engine.begin() as conn:
            return stock_document(product_id, product_stock(conn, product_id))

    def read_rollup(product_id):
        with engine.begin() as conn:
            rows = conn.execute(rollup_query, {"product_id": product_id}).mappings()
            return stock_document(product_id, rows)

    def read_mongo(product_id):
        return collection.find_one({"_id": product_id})

    return {"mariadb_lot": read_lot, "mariadb_rollup": read_rollup, "mongodb_document": read_mongo}


def verify_transfer(engine, collection, readers):
    before = readers["mongodb_document"](1)
    donor, recipient = [row for row in before["locations"] if row["quantity"] > 0][:2]
    with engine.begin() as conn:
        lot_id = conn.scalar(text("""
            SELECT lot_id FROM warehouse_lot_stock
            WHERE warehouse_id=:id AND product_id=1 AND quantity>0 ORDER BY lot_id LIMIT 1
        """), {"id": donor["warehouse_id"]})
        for location, delta in ((donor, -1), (recipient, 1)):
            params = {"id": location["warehouse_id"], "delta": delta, "lot_id": lot_id}
            conn.execute(text("""
                UPDATE warehouse_lot_stock SET quantity=quantity+:delta
                WHERE warehouse_id=:id AND product_id=1 AND lot_id=:lot_id
            """), params)
            conn.execute(text("""
                UPDATE warehouse_stock SET quantity=quantity+:delta WHERE warehouse_id=:id AND product_id=1
            """), params)

    if readers["mongodb_document"](1) != before:
        raise ValueError("The read model changed without a refresh")
    after = readers["mariadb_rollup"](1)
    collection.replace_one({"_id": 1}, after)
    if readers["mongodb_document"](1) != readers["mariadb_lot"](1):
        raise ValueError("The refreshed document does not match committed LOT stock")
    quantities = {row["warehouse_id"]: row["quantity"] for row in after["locations"]}
    expected = (donor["quantity"] - 1, recipient["quantity"] + 1, before["total_quantity"])
    actual = (quantities[donor["warehouse_id"]], quantities[recipient["warehouse_id"]], after["total_quantity"])
    if actual != expected:
        raise ValueError(f"The fixture transfer is inconsistent: expected {expected}, got {actual}")
    return {"from": [donor["quantity"], actual[0]], "to": [recipient["quantity"], actual[1]],
            "total": [before["total_quantity"], actual[2]]}


def measure(reader, product_ids, clients):
    def lookup(product_id):
        start = perf_counter()
        reader(product_id)
        return (perf_counter() - start) * 1000

    with ThreadPoolExecutor(max_workers=clients) as pool:
        list(pool.map(lookup, product_ids[:clients * 4]))
        start = perf_counter()
        latencies = sorted(pool.map(lookup, product_ids))
        elapsed = perf_counter() - start
    return {"p50_ms": statistics.median(latencies),
            "p95_ms": latencies[math.ceil(len(latencies) * 0.95) - 1],
            "requests_per_second": len(latencies) / elapsed}


def benchmark(engine, mongo_db, args):
    seed(engine, args.products)
    collection = mongo_db.product_stock_read_model
    start = perf_counter()
    build_read_model(engine, collection)
    build_seconds = perf_counter() - start
    readers = product_readers(engine, collection)
    transfer = verify_transfer(engine, collection, readers)

    rng = random.Random(42)
    request_ids = [rng.randint(1, args.products) for _ in range(args.requests)]
    for product_id in sorted(set(request_ids)):
        expected = readers["mariadb_lot"](product_id)
        if any(reader(product_id) != expected for reader in readers.values()):
            raise ValueError(f"Read paths disagree for product {product_id}")

    measurements = {}
    names = list(readers)
    for clients in args.clients:
        results = {name: [] for name in names}
        for offset in range(args.repeats):
            order = offset % len(names)
            for name in names[order:] + names[:order]:
                results[name].append(measure(readers[name], request_ids, clients))
        measurements[clients] = {
            name: {key: round(statistics.median(r[key] for r in repeats), 3) for key in repeats[0]}
            for name, repeats in results.items()
        }

    with engine.connect() as conn:
        counts = {table: conn.scalar(text(f"SELECT COUNT(*) FROM {table}"))
                  for table in ("warehouse", "products", "warehouse_stock", "warehouse_lot_stock")}
        maria_version = conn.scalar(text("SELECT VERSION()"))
    return {"versions": {"MariaDB": maria_version, "MongoDB": mongo_db.client.server_info()["version"]},
            "rows": counts, "mongo_documents": collection.count_documents({}),
            "requests_per_trial": args.requests, "trials": args.repeats,
            "verified_products": len(set(request_ids)), "transfer": transfer,
            "sample_document_bytes": len(BSON.encode(collection.find_one({"_id": 1}))),
            "read_model_build_seconds": round(build_seconds, 3), "results": measurements}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maria-port", type=int, default=13307)
    parser.add_argument("--mongo-port", type=int, default=27027)
    parser.add_argument("--products", type=int, default=1200)
    parser.add_argument("--requests", type=int, default=900)
    parser.add_argument("--clients", type=int, nargs="+", default=[1, 8])
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.products < 2 or min(args.requests, args.repeats, *args.clients) < 1:
        parser.error("Use at least two products and positive request, client, and trial counts")

    schema = f"lot_benchmark_{uuid4().hex[:12]}"
    server = URL.create("mysql+pymysql", username=os.environ["LOT_BENCH_MARIA_USER"],
                        password=os.getenv("LOT_BENCH_MARIA_PASSWORD"),
                        host="127.0.0.1", port=args.maria_port, query={"charset": "utf8mb4"})
    admin = create_engine(server, isolation_level="AUTOCOMMIT")
    engine = create_engine(server.set(database=schema), pool_size=max(args.clients), max_overflow=0)
    mongo = MongoClient("127.0.0.1", args.mongo_port, serverSelectionTimeoutMS=5000, maxPoolSize=max(args.clients))
    schema_created = False
    try:
        mongo.admin.command("ping")
        with admin.connect() as conn:
            conn.execute(text(f"CREATE DATABASE `{schema}` CHARACTER SET utf8mb4"))
            schema_created = True
        print(json.dumps(benchmark(engine, mongo[schema], args), indent=2))
    finally:
        engine.dispose()
        try:
            if schema_created:
                with admin.connect() as conn:
                    conn.execute(text(f"DROP DATABASE `{schema}`"))
                mongo.drop_database(schema)
        finally:
            mongo.close()
            admin.dispose()


if __name__ == "__main__":
    main()
