"""Append the original LOT stock CDC records from Kafka to MinIO Bronze with Structured Streaming."""

import argparse
import os

from pyspark.sql import SparkSession, functions as F
from pyspark.sql.streaming import StreamingQueryListener

from inventory_medallion import MOVEMENT_TOPIC, STOCK_TOPIC, configure_s3


TOPICS = (STOCK_TOPIC, MOVEMENT_TOPIC)
QUERY_NAME = "spark_lot_inventory_bronze"


class ProgressLog(StreamingQueryListener):
    """Print stored row counts only, never the message contents."""

    def onQueryStarted(self, event):
        print(f"stream started: {event.runId}", flush=True)

    def onQueryProgress(self, event):
        progress = event.progress
        if progress.numInputRows:
            print(f"batch {progress.batchId}: {progress.numInputRows} rows stored", flush=True)

    def onQueryIdle(self, event):
        pass

    def onQueryTerminated(self, event):
        print(f"stream terminated: {'failed' if event.exception else 'stopped'}", flush=True)


def kafka_records(spark, servers, max_offsets):
    return (spark.readStream.format("kafka")
            .option("kafka.bootstrap.servers", servers)
            .option("subscribe", ",".join(TOPICS))
            .option("groupIdPrefix", QUERY_NAME)
            # Only the first run uses this. Later runs continue from the checkpoint.
            .option("startingOffsets", "earliest")
            .option("failOnDataLoss", "true")
            .option("maxOffsetsPerTrigger", max_offsets)
            .option("includeHeaders", "true")
            .load())


def bronze_rows(records):
    return records.select("key", "value", "offset", "timestamp", "headers", "topic", "partition")


def write_bronze(records, output, checkpoint, *, available_now=False, trigger="30 seconds"):
    writer = (bronze_rows(records).writeStream.format("parquet")
              .queryName(QUERY_NAME).outputMode("append")
              .partitionBy("topic", "partition")
              .option("compression", "zstd")
              .option("checkpointLocation", checkpoint))
    writer = writer.trigger(availableNow=True) if available_now else writer.trigger(processingTime=trigger)
    return writer.start(output)


def check_bronze(rows):
    """Return the stored offset range of every topic partition and the problems found in them."""
    ranges = (rows.groupBy("topic", "partition")
              .agg(F.count("*").alias("rows"), F.count_distinct("offset").alias("offsets"),
                   F.min("offset").alias("first"), F.max("offset").alias("last"))
              .orderBy("topic", "partition").collect())
    problems = [f"{topic} has no stored rows" for topic in TOPICS if topic not in {row.topic for row in ranges}]
    for row in ranges:
        name = f"{row.topic}/{row.partition}"
        if row.rows != row.offsets:
            problems.append(f"{name} has {row.rows - row.offsets} duplicated rows")
        if row.last - row.first + 1 != row.offsets:
            problems.append(f"{name} has {row.last - row.first + 1 - row.offsets} missing offsets")
    return ranges, problems


def recent_changes(rows, topic, limit):
    """Show the newest live changes, excluding Debezium snapshot rows."""
    value = F.col("value").cast("string")

    def field(path):
        return F.get_json_object(value, f"$.payload.{path}")

    columns = {
        STOCK_TOPIC: [
            field("after.warehouse_id").alias("warehouse_id"), field("after.product_id").alias("product_id"),
            field("after.lot_id").alias("lot_id"), field("before.quantity").alias("before"),
            field("after.quantity").alias("after"),
        ],
        MOVEMENT_TOPIC: [
            field("after.movement_id").alias("movement_id"), field("after.order_id").alias("order_id"),
            field("after.warehouse_id").alias("warehouse_id"), field("after.lot_id").alias("lot_id"),
            field("after.quantity").alias("quantity"), field("after.reason").alias("reason"),
        ],
    }[topic]
    return (rows.where(F.col("topic") == topic).where(field("op").isin("c", "u", "d"))
            .orderBy(F.desc("timestamp"), F.desc("offset")).limit(limit)
            .select("timestamp", "partition", "offset", field("op").alias("op"), *columns))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--available-now", action="store_true", help="store what Kafka holds now, then exit")
    mode.add_argument("--check", action="store_true", help="read Bronze only and report duplicated or missing offsets")
    args = parser.parse_args()

    output = os.environ["LOT_BRONZE_STREAM_PATH"]
    spark = (SparkSession.builder.appName("OMNI LOT bronze check" if args.check else "OMNI LOT bronze stream")
             .config("spark.sql.session.timeZone", "Asia/Seoul")
             .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS").getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    try:
        configure_s3(spark)
        if args.check:
            rows = spark.read.parquet(output)
            ranges, problems = check_bronze(rows)
            for row in ranges:
                print(f"{row.topic}/{row.partition}: rows={row.rows} offsets={row.first}..{row.last}", flush=True)
            for topic in TOPICS:
                print(f"recent changes in {topic}", flush=True)
                recent_changes(rows, topic, 10).show(truncate=False)
            if problems:
                raise SystemExit("Bronze check failed: " + "; ".join(problems))
            print("Bronze check passed: no duplicated or missing offsets", flush=True)
            return
        spark.streams.addListener(ProgressLog())
        records = kafka_records(spark, os.environ["LOT_KAFKA_BOOTSTRAP_SERVERS"],
                                os.getenv("LOT_BRONZE_STREAM_MAX_OFFSETS", "150000"))
        write_bronze(records, output, os.environ["LOT_BRONZE_STREAM_CHECKPOINT"],
                     available_now=args.available_now,
                     trigger=os.getenv("LOT_BRONZE_STREAM_TRIGGER", "30 seconds")).awaitTermination()
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
