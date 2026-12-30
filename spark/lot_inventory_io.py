"""MariaDB snapshots and the MinIO/MongoDB sinks for LOT inventory."""

import os
from collections import defaultdict
from datetime import datetime, timezone
from tempfile import TemporaryDirectory
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pymysql
from minio import Minio
from pymongo import DeleteOne, MongoClient, ReplaceOne

TOPICS = ("cdc_logistics_inventory_lot", "cdc_logistics_warehouse_lot_stock",
          "cdc_logistics_stock_lot_movement")
PRODUCTS = "inventory_by_product"
MOVEMENTS = "inventory_lot_movements"
METADATA = "inventory_projection"
BUCKET = "omni-lake"

BRONZE_SCHEMA = pa.schema([("topic", pa.string()), ("partition", pa.int32()), ("offset", pa.int64()),
                           ("timestamp_ms", pa.int64()), ("key", pa.binary()), ("value", pa.binary())])
STOCK_SCHEMA = pa.schema([("product_id", pa.int64()), ("product_name", pa.string()),
                          ("warehouse_id", pa.string()), ("quantity", pa.int64()),
                          ("status", pa.string()), ("as_of", pa.timestamp("us", tz="UTC"))])
MOVEMENT_SCHEMA = pa.schema([("movement_id", pa.int64()), ("lot_id", pa.int64()),
                             ("product_id", pa.int64()), ("warehouse_id", pa.string()),
                             ("transfer_id", pa.string()), ("reason", pa.string()),
                             ("quantity", pa.int64()), ("created_at", pa.timestamp("us", tz="UTC"))])
MOVEMENT_DAILY_SCHEMA = pa.schema([("product_id", pa.int64()), ("warehouse_id", pa.string()),
                                   ("reason", pa.string()), ("quantity", pa.int64()), ("movement_count", pa.int64())])


def maria():
    return pymysql.connect(host=os.environ["DB_HOST"], port=int(os.getenv("DB_PORT", "3306")),
                           user=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
                           database=os.environ["DB_NAME"], charset="utf8mb4", connect_timeout=8,
                           read_timeout=180, write_timeout=30, init_command="SET time_zone='+00:00'")


def mongo():
    return MongoClient(host=os.environ["MONGO_HOST"], port=int(os.getenv("MONGO_PORT", "27017")),
                       username=os.environ["MONGO_USER"], password=os.environ["MONGO_PASSWORD"],
                       authSource=os.getenv("MONGO_AUTH_SOURCE", "admin"), timeoutMS=30000, tz_aware=True)


def storage():
    return Minio(os.environ["LOT_S3_ENDPOINT"], access_key=os.environ["LOT_S3_ACCESS_KEY"],
                 secret_key=os.environ["LOT_S3_SECRET_KEY"], secure=os.getenv("LOT_S3_TLS", "true") == "true")


def chunks(items, size=200):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def utc(value):
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def start_snapshot(conn):
    with conn.cursor() as cursor:
        cursor.execute("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        cursor.execute("SELECT UTC_TIMESTAMP(6)")
        return utc(cursor.fetchone()[0])


def product_ids(conn):
    with conn.cursor() as cursor:
        cursor.execute("SELECT product_id FROM products ORDER BY product_id")
        return [row[0] for row in cursor]


def stock_documents(conn, ids, as_of):
    for batch in chunks(ids):
        params = ",".join(["%s"] * len(batch))
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(f"""
                SELECT product_id, product_name, brand_name FROM products WHERE product_id IN ({params})
            """, batch)
            names = cursor.fetchall()
            cursor.execute(f"""
                SELECT s.product_id, w.warehouse_id, w.name, w.facility_type AS type,
                       w.latitude AS lat, w.longitude AS lon, SUM(s.quantity) AS quantity
                FROM warehouse_lot_stock s JOIN warehouse w USING (warehouse_id)
                WHERE s.product_id IN ({params})
                GROUP BY s.product_id, w.warehouse_id, w.name, w.facility_type, w.latitude, w.longitude
                ORDER BY s.product_id, w.warehouse_id
            """, batch)
            locations = defaultdict(list)
            for row in cursor:
                locations[row.pop("product_id")].append({**row, "quantity": int(row["quantity"]),
                    "lat": float(row["lat"]) if row["lat"] is not None else None,
                    "lon": float(row["lon"]) if row["lon"] is not None else None})
        for product in names:
            pid = product.pop("product_id")
            held = locations[pid]
            yield {"_id": pid, **product, "locations": held,
                   "total_quantity": sum(item["quantity"] for item in held), "as_of": as_of}


def movement_documents(conn, ids):
    for batch in chunks(ids):
        params = ",".join(["%s"] * len(batch))
        with conn.cursor(pymysql.cursors.DictCursor) as cursor:
            cursor.execute(f"""
                SELECT l.movement_id,l.lot_id,l.product_id,l.quantity,m.warehouse_id,
                       m.reason,m.transfer_id,m.created_at
                FROM stock_lot_movements l JOIN stock_movements m USING (movement_id)
                WHERE l.movement_id IN ({params}) ORDER BY l.movement_id,l.lot_id
            """, batch)
            for row in cursor:
                yield {"_id": f'{row["movement_id"]}:{row["lot_id"]}', **row, "created_at": utc(row["created_at"])}


def replace_inventory(database, conn, ids, as_of):
    for batch in chunks(ids):
        operations = {doc["_id"]: ReplaceOne({"_id": doc["_id"]}, doc, upsert=True)
                      for doc in stock_documents(conn, batch, as_of)}
        database[PRODUCTS].bulk_write([operations.get(pid, DeleteOne({"_id": pid})) for pid in batch], ordered=False)


def write_parquet(minio, path, schema, records):
    with TemporaryDirectory(prefix="lot_inventory_") as directory:
        file = Path(directory) / "part.parquet"
        with pq.ParquetWriter(file, schema, compression="snappy") as writer:
            buffer = []
            for record in records:
                buffer.append(record)
                if len(buffer) == 5000:
                    writer.write_table(pa.Table.from_pylist(buffer, schema=schema))
                    buffer.clear()
            if buffer:
                writer.write_table(pa.Table.from_pylist(buffer, schema=schema))
        minio.fput_object(BUCKET, path, str(file), content_type="application/vnd.apache.parquet")
