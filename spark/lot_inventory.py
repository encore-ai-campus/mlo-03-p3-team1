"""Consume the three LOT CDC topics and publish the integrated inventory read model."""

import argparse
import os
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from pymongo import ReplaceOne

from lot_cdc import row_from_event, stock_status
from lot_inventory_io import (BRONZE_SCHEMA, METADATA, MOVEMENTS, MOVEMENT_DAILY_SCHEMA, MOVEMENT_SCHEMA,
                              PRODUCTS, STOCK_SCHEMA, TOPICS, maria, mongo, movement_documents, product_ids,
                              replace_inventory, start_snapshot, stock_documents, storage, write_parquet)


def bootstrap():
    with mongo() as client, maria() as conn:
        db = client[os.environ["MONGO_DB"]]
        db[METADATA].update_one({"_id": "lot"}, {"$set": {"ready": False}}, upsert=True)
        db[PRODUCTS].create_index([("locations.warehouse_id", 1), ("locations.quantity", 1)])
        as_of = start_snapshot(conn)
        ids = product_ids(conn)
        if not ids:
            raise RuntimeError("MariaDB contains no inventory products")
        replace_inventory(db, conn, ids, as_of)
        db[PRODUCTS].delete_many({"as_of": {"$lt": as_of}})
        db[METADATA].update_one({"_id": "lot"}, {"$set": {"ready": True, "baseline_as_of": as_of}})
        print(f"LOT baseline published: {len(ids)} products at {as_of.isoformat()}", flush=True)


def archive_batch(batch, batch_id, archive):
    product_changes, movement_changes = set(), set()
    count = 0

    def records():
        nonlocal count
        for row in batch.toLocalIterator():
            record = row.asDict()
            count += 1
            try:
                op, source = row_from_event(record["value"], record["key"])
                if source and record["topic"] == TOPICS[2]:
                    movement_changes.add(int(source["movement_id"]))
                elif source and op != "r":
                    product_changes.add(int(source["product_id"]))
            except (ValueError, KeyError, TypeError) as exc:
                raise ValueError(f'Invalid LOT CDC at {row.topic}[{row.partition}] offset {row.offset}') from exc
            yield record

    write_parquet(archive, f"bronze/logistics/lot_inventory/spark/batch={batch_id:020}.parquet",
                  BRONZE_SCHEMA, records())
    return sorted(product_changes), sorted(movement_changes), count


def stream(spark):
    archive = storage()
    with mongo() as client:
        db = client[os.environ["MONGO_DB"]]
        if not db[METADATA].find_one({"_id": "lot", "ready": True}):
            raise RuntimeError("Publish the MariaDB baseline before starting the LOT stream")

        def publish(batch, batch_id):
            if batch.isEmpty():
                return
            ids, movement_ids, count = archive_batch(batch, batch_id, archive)
            with maria() as conn:
                as_of = start_snapshot(conn)
                replace_inventory(db, conn, ids, as_of)
                events = list(movement_documents(conn, movement_ids))
                if events:
                    db[MOVEMENTS].bulk_write([ReplaceOne({"_id": row["_id"]}, row, upsert=True)
                                              for row in events], ordered=False)
                    write_parquet(archive, f"silver/logistics/lot_movements/batch={batch_id:020}.parquet",
                                  MOVEMENT_SCHEMA,
                                  ({key: value for key, value in event.items() if key != "_id"} for event in events))
            db[METADATA].update_one({"_id": "lot"}, {"$set": {"last_batch": batch_id, "updated_at": as_of}})
            print(f"LOT CDC batch {batch_id}: {count} events, {len(ids)} products, {len(events)} movements", flush=True)

        source = (spark.readStream.format("kafka")
                  .option("kafka.bootstrap.servers", os.environ["LOT_KAFKA_BOOTSTRAP_SERVERS"])
                  .option("subscribe", ",".join(TOPICS)).option("startingOffsets", "earliest")
                  .option("maxOffsetsPerTrigger", os.getenv("LOT_MAX_OFFSETS", "25000")).load()
                  .selectExpr("topic", "partition", "offset", "unix_millis(timestamp) AS timestamp_ms", "key", "value"))
        query = (source.writeStream.foreachBatch(publish).queryName("lot_inventory")
                 .option("checkpointLocation", os.environ["LOT_CHECKPOINT"])
                 .trigger(processingTime="5 seconds").start())
        query.awaitTermination()


def daily():
    archive = storage()
    seoul = ZoneInfo("Asia/Seoul")
    today = datetime.now(seoul).date()
    previous = today - timedelta(days=1)
    start = datetime.combine(previous, time.min, seoul).astimezone(timezone.utc).replace(tzinfo=None)
    end = datetime.combine(today, time.min, seoul).astimezone(timezone.utc).replace(tzinfo=None)
    with maria() as conn:
        as_of = start_snapshot(conn)

        def stock_rows():
            for document in stock_documents(conn, product_ids(conn), as_of):
                for location in document["locations"]:
                    yield {"product_id": document["_id"], "product_name": document["product_name"],
                           "warehouse_id": location["warehouse_id"], "quantity": location["quantity"],
                           "status": stock_status(location["quantity"]), "as_of": as_of}

        write_parquet(archive, f"gold/logistics/inventory_snapshot_daily/date={today}/stock.parquet",
                      STOCK_SCHEMA, stock_rows())
        with conn.cursor() as cursor:
            cursor.execute("""
                SELECT m.product_id,m.warehouse_id,m.reason,SUM(l.quantity),COUNT(DISTINCT m.movement_id)
                FROM stock_movements m JOIN stock_lot_movements l USING(movement_id)
                WHERE m.created_at >= %s AND m.created_at < %s
                GROUP BY m.product_id,m.warehouse_id,m.reason
            """, (start, end))
            names = ("product_id", "warehouse_id", "reason", "quantity", "movement_count")
            movement_rows = (dict(zip(names, (*row[:3], int(row[3]), row[4]), strict=True)) for row in cursor)
            write_parquet(archive, f"gold/logistics/inventory_movement_daily/date={previous}/movements.parquet",
                          MOVEMENT_DAILY_SCHEMA, movement_rows)
    print(f"LOT daily archive saved for stock {today} and movements {previous}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("bootstrap", "stream", "daily"))
    mode = parser.parse_args().mode
    if mode == "bootstrap":
        bootstrap()
    elif mode == "daily":
        daily()
    else:
        from pyspark.sql import SparkSession

        spark = SparkSession.builder.appName("lot_inventory").config("spark.sql.session.timeZone", "UTC").getOrCreate()
        try:
            stream(spark)
        finally:
            spark.stop()


if __name__ == "__main__":
    main()
