"""Build daily LOT inventory Parquet datasets from Kafka Connect Bronze files."""

import argparse
import os
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from pyspark.sql import SparkSession, functions as F

STOCK_TOPIC = "cdc_logistics_warehouse_lot_stock"
LOT_TOPIC = "cdc_logistics_inventory_lot"
MOVEMENT_TOPIC = "cdc_logistics_stock_lot_movement"
STOCK_KEYS = {"warehouse_id": "STRING", "product_id": "BIGINT", "lot_id": "BIGINT"}
LOT_KEYS = {"lot_id": "BIGINT"}
MOVEMENT_KEYS = {"movement_id": "BIGINT", "lot_id": "BIGINT"}
SEOUL = ZoneInfo("Asia/Seoul")


def business_window(day):
    start = datetime.combine(day, time.min, SEOUL)
    end = datetime.combine(day + timedelta(days=1), time.min, SEOUL)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


def ddl(fields):
    return ", ".join(f"{name}: {data_type}" for name, data_type in fields.items())


def read_events(spark, bronze, topic, keys, fields, required_fields=None):
    after_schema = ddl(fields)
    value_schema = (
        "payload STRUCT<op: STRING, ts_ms: BIGINT, source: STRUCT<ts_ms: BIGINT>, "
        f"after: STRUCT<{after_schema}>>"
    )
    records = (spark.read.option("recursiveFileLookup", "true").option("pathGlobFilter", "*.parquet")
               .parquet(f"{bronze}/topic={topic}")
               .select("key", "value", "offset", F.input_file_name().alias("file")))
    events = records.select(
        F.col("value").isNull().alias("is_tombstone"),
        F.from_json(F.col("key").cast("string"), f"payload STRUCT<{ddl(keys)}>").alias("key"),
        F.from_json(F.col("value").cast("string"), value_schema).alias("value"),
        F.regexp_extract("file", r"/partition=([0-9]+)/", 1).alias("partition"),
        F.col("offset").cast("long").alias("offset"),
    ).select(
        *(F.col(f"key.payload.{key}").alias(key) for key in keys),
        *(F.col(f"value.payload.after.{field}").alias(field) for field in fields),
        F.col("value.payload.op").alias("op"),
        F.when(F.col("value.payload.op") == "r", F.col("value.payload.ts_ms"))
        .otherwise(F.col("value.payload.source.ts_ms")).alias("event_ms"),
        "partition", "offset", "is_tombstone",
    )
    valid = (F.col("op").isin("c", "u", "d", "r") & (F.col("event_ms") > 0)
             & (F.col("partition") != "") & (F.col("offset") >= 0))
    for key in keys:
        valid = valid & F.col(key).isNotNull()
    for field in (fields if required_fields is None else required_fields):
        valid = valid & ((F.col("op") == "d") | F.col(field).isNotNull())
    offset = F.coalesce(F.col("offset").cast("string"), F.lit("unknown"))
    error = F.concat(F.lit(f"Invalid Bronze event in {topic} at offset "), offset)
    event_ms = (F.when(F.col("is_tombstone"), F.lit(None).cast("long"))
                .when(valid, F.col("event_ms")).otherwise(F.raise_error(error)))
    return events.withColumn("event_ms", event_ms).drop("is_tombstone")


def latest_rows(events, keys, fields, cutoff=None):
    # Evaluation of event_ms validates Debezium messages before they can contribute to a result.
    events = events.where(F.col("event_ms") > 0)
    if cutoff is not None:
        events = events.where(F.col("event_ms") < int(cutoff.timestamp() * 1000))
    grouped = events.groupBy(*keys).agg(
        F.max_by(F.struct("op", *fields), "offset").alias("event"),
        F.min("partition").alias("first_partition"),
        F.max("partition").alias("last_partition"),
    )
    active = (F.when(F.col("first_partition") == F.col("last_partition"), F.col("event.op") != "d")
              .otherwise(F.raise_error(F.lit("A LOT key occurred in multiple Kafka partitions"))))
    return grouped.where(active).select(*keys, "event.*").drop("op")


def stock_at(spark, bronze, end):
    stock_fields = {"quantity": "BIGINT"}
    lot_fields = {
        "product_id": "BIGINT", "lot_code": "STRING", "date_status": "STRING",
        "received_on": "INT", "manufactured_on": "INT", "expires_on": "INT",
        "receipt_unit_cost": "STRING",
    }
    stock = latest_rows(read_events(spark, bronze, STOCK_TOPIC, STOCK_KEYS, stock_fields),
                        STOCK_KEYS, stock_fields, end)
    lots = latest_rows(read_events(spark, bronze, LOT_TOPIC, LOT_KEYS, lot_fields,
                                   required_fields=("product_id", "lot_code", "date_status")),
                       LOT_KEYS, lot_fields, end)
    for field in ("received_on", "manufactured_on", "expires_on"):
        lots = lots.withColumn(field, F.date_add(F.lit("1970-01-01").cast("date"), F.col(field)))
    # Debezium's precise decimal is a base64-encoded, big-endian unscaled integer.
    # receipt_unit_cost is DECIMAL(13,2) in MariaDB and cannot be negative.
    lots = lots.withColumn(
        "receipt_unit_cost",
        (F.conv(F.hex(F.unbase64("receipt_unit_cost")), 16, 10).cast("decimal(15,0)") / F.lit(100))
        .cast("decimal(13,2)"),
    )
    return stock.join(lots, ["lot_id", "product_id"], "left").withColumn("as_of", F.lit(end))


def lot_inventory_daily(stock, day):
    verified = F.col("date_status") == "VERIFIED"
    age = F.datediff(F.lit(day), F.col("received_on"))
    remaining = F.datediff(F.col("expires_on"), F.lit(day))
    return (stock.withColumn("as_of_date", F.lit(day))
            .withColumn("days_in_stock", F.when(verified, age))
            .withColumn("days_until_expiry", F.when(verified, remaining))
            .withColumn("inventory_cost", (F.col("quantity") * F.col("receipt_unit_cost"))
                        .cast("decimal(28,2)")))


def inventory_aging_summary(daily):
    age = F.col("days_in_stock")
    bucket = (F.when(age.isNull(), "unverified")
              .when(F.col("days_until_expiry") < 0, "expired")
              .when(age < 0, "invalid")
              .when(age < 30, "under_30")
              .when(age < 60, "30_to_59")
              .when(age < 90, "60_to_89")
              .otherwise("90_plus"))
    return (daily.where(F.col("quantity") > 0).withColumn("aging_bucket", bucket)
            .groupBy("as_of_date", "warehouse_id", "product_id", "aging_bucket")
            .agg(F.sum("quantity").alias("quantity"),
                 F.sum("inventory_cost").cast("decimal(28,2)").alias("inventory_cost")))


def expiry_risk_current(daily):
    return daily.where((F.col("quantity") > 0) & F.col("days_until_expiry").between(0, 30)).select(
        "as_of_date", "warehouse_id", "product_id", "lot_id", "lot_code", "quantity",
        "expires_on", "days_until_expiry", "inventory_cost",
    )


def check_lot_quality(stock, day):
    invalid = stock.where(
        (F.col("quantity") < 0)
        | ((F.col("date_status") == "VERIFIED") &
           (F.col("received_on").isNull() | F.col("expires_on").isNull()
            | (F.col("received_on") > F.lit(day))))
        | ((F.col("manufactured_on").isNotNull()) & (F.col("expires_on").isNotNull())
           & (F.col("manufactured_on") > F.col("expires_on")))
        | (F.col("receipt_unit_cost") < 0)
    ).select("warehouse_id", "product_id", "lot_id").take(1)
    if invalid:
        raise ValueError(f"Invalid LOT data in Bronze: {invalid[0]}")


def stock_summary(stock, threshold):
    totals = stock.groupBy("warehouse_id", "product_id", "as_of").agg(F.sum("quantity").alias("quantity"))
    return totals.withColumn("status", F.when(F.col("quantity") == 0, "out")
                             .when(F.col("quantity") <= threshold, "low").otherwise("normal"))


def movement_headers(spark, start, end):
    # The LOT child topic holds signed quantities. The parent holds business metadata and expected totals.
    start_utc, end_utc = (value.strftime("%Y-%m-%d %H:%M:%S") for value in (start, end))
    query = f"""
        SELECT m.movement_id, m.product_id, m.warehouse_id, m.reason, m.transfer_id,
               m.quantity AS expected_quantity, UNIX_TIMESTAMP(m.created_at) AS created_epoch
        FROM stock_movements m
        WHERE m.created_at >= '{start_utc}' AND m.created_at < '{end_utc}'
          AND EXISTS (SELECT 1 FROM stock_lot_movements l WHERE l.movement_id = m.movement_id)
    """
    return (spark.read.format("jdbc").option("url", os.environ["LOT_JDBC_URL"])
            .option("driver", "org.mariadb.jdbc.Driver").option("query", query)
            .option("user", os.environ["LOT_JDBC_USER"]).option("password", os.environ["LOT_JDBC_PASSWORD"])
            .option("sessionInitStatement", "SET time_zone = '+00:00'").option("fetchsize", "1000").load()
            .withColumn("movement_id", F.col("movement_id").cast("long"))
            .withColumn("product_id", F.col("product_id").cast("long"))
            .withColumn("created_at", F.timestamp_seconds("created_epoch")).drop("created_epoch"))


def checked_movements(lots, headers):
    keys = ["movement_id", "product_id"]
    observed = lots.groupBy(*keys).agg(F.sum("quantity").alias("observed_quantity"))
    mismatches = (headers.join(observed, keys, "left")
                  .where(~F.col("expected_quantity").eqNullSafe(F.col("observed_quantity"))))
    invalid = mismatches.select("movement_id", "expected_quantity", "observed_quantity").take(1)
    if invalid:
        raise ValueError(f"Bronze LOT movements do not match the MariaDB ledger: {invalid[0]}")
    return lots.join(headers.drop("expected_quantity"), keys, "inner")


def movement_summary(movements):
    return movements.groupBy("warehouse_id", "product_id", "reason").agg(
        F.sum("quantity").alias("quantity"),
        F.count_distinct("movement_id").alias("movement_count"),
    )


def run_batch(spark, bronze, output, day, threshold):
    start, end = business_window(day)
    stock = stock_at(spark, bronze, end).persist()
    headers = movement_headers(spark, start, end).persist()
    movement_fields = {"product_id": "BIGINT", "quantity": "BIGINT"}
    lots = None
    summary = None
    try:
        if not stock.take(1) or stock.where(F.col("lot_code").isNull()).take(1):
            raise ValueError("Incomplete Bronze baseline: verify the LOT and warehouse LOT stock snapshots")
        check_lot_quality(stock, day)
        if headers.take(1):
            events = read_events(spark, bronze, MOVEMENT_TOPIC, MOVEMENT_KEYS, movement_fields).join(
                headers.select("movement_id"), "movement_id", "left_semi"
            )
            # A later Debezium backfill can carry a movement for the requested business date.
            lots = latest_rows(events, MOVEMENT_KEYS, movement_fields).persist()
        else:
            lots = spark.createDataFrame([], "movement_id LONG, lot_id LONG, product_id LONG, quantity LONG")
        movement = checked_movements(lots, headers)
        summary = stock_summary(stock, threshold).persist()
        daily = lot_inventory_daily(stock, day)
        datasets = {
            "silver/warehouse_lot_stock": stock,
            "silver/stock_lot_movements": movement,
            "gold/inventory_snapshot_daily": summary,
            "gold/stock_status_by_location": summary.where(F.col("status").isin("out", "low")),
            "gold/inventory_movement_daily": movement_summary(movement),
            "gold/lot_inventory_daily": daily,
            "gold/inventory_aging_summary": inventory_aging_summary(daily),
            "gold/expiry_risk_current": expiry_risk_current(daily),
        }
        marker = spark._jvm.org.apache.hadoop.fs.Path(
            f"{output}/gold/logistics/_lot_inventory_batches/{day}.complete"
        )
        filesystem = marker.getFileSystem(spark.sparkContext._jsc.hadoopConfiguration())
        if filesystem.exists(marker) and not filesystem.delete(marker, False):
            raise OSError(f"Cannot clear previous completion marker for {day}")
        for dataset, rows in datasets.items():
            layer, name = dataset.split("/")
            rows.write.mode("overwrite").parquet(f"{output}/{layer}/logistics/{name}/date={day}")
        filesystem.create(marker, False).close()
    finally:
        if summary is not None:
            summary.unpersist()
        if lots is not None:
            lots.unpersist()
        headers.unpersist()
        stock.unpersist()


def configure_s3(spark):
    hadoop = spark.sparkContext._jsc.hadoopConfiguration()
    for key, value in {
        "endpoint": os.environ["LOT_S3_ENDPOINT"],
        "endpoint.region": os.getenv("LOT_S3_REGION", "us-east-1"),
        "path.style.access": "true",
        "access.key": os.environ["LOT_S3_ACCESS_KEY"],
        "secret.key": os.environ["LOT_S3_SECRET_KEY"],
        "aws.credentials.provider": "org.apache.hadoop.fs.s3a.SimpleAWSCredentialsProvider",
    }.items():
        hadoop.set(f"fs.s3a.{key}", value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, default=datetime.now(SEOUL).date() - timedelta(days=1))
    parser.add_argument("--threshold", type=int, default=10)
    args = parser.parse_args()
    if args.date >= datetime.now(SEOUL).date() or args.threshold < 1:
        parser.error("Use a completed Asia/Seoul date and a positive stock threshold")

    bronze = os.environ["LOT_BRONZE_PATH"].rstrip("/")
    output = os.environ["LOT_OUTPUT_PATH"].rstrip("/")
    spark = (SparkSession.builder.appName("OMNI LOT inventory daily")
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS").getOrCreate())
    try:
        if bronze.startswith("s3a://") or output.startswith("s3a://"):
            configure_s3(spark)
        run_batch(spark, bronze, output, args.date, args.threshold)
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
