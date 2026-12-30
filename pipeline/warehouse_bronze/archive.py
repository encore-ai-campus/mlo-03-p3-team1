"""Archive the original warehouse CDC records in partitioned Parquet files."""

import argparse
import os
from urllib.parse import urlsplit

from pyspark.sql import SparkSession, functions as F

TOPICS = ("cdc_logistics_warehouse_stock", "cdc_logistics_stock_movement")
QUERY_NAME = "spark_logistics_bronze"
OUTPUT = "s3a://omni-lake/bronze/logistics/warehouse_cdc"
CHECKPOINT = "s3a://omni-lake/checkpoints/spark_logistics_bronze"
FILE_MANAGER = "org.apache.spark.internal.io.cloud.AbortableStreamBasedCheckpointFileManager"


def kafka_records(spark, bootstrap_servers):
    return (
        spark.readStream.format("kafka")
        .option("kafka.bootstrap.servers", bootstrap_servers)
        .option("subscribe", ",".join(TOPICS))
        .option("groupIdPrefix", QUERY_NAME)
        .option("startingOffsets", "earliest")
        .option("failOnDataLoss", "true")
        .option("maxOffsetsPerTrigger", "250000")
        .option("kafka.isolation.level", "read_committed")
        .option("includeHeaders", "true")
        .load()
    )


def bronze_columns(records):
    return records.select(
        "topic", "partition", "offset", "timestamp", "timestampType", "key", "value", "headers",
        F.to_date("timestamp").alias("kafka_date"),
    )


def write_bronze(records, output, checkpoint, *, available_now=False):
    writer = (
        bronze_columns(records).repartition(8, "topic", "kafka_date")
        .writeStream.format("parquet")
        .queryName(QUERY_NAME)
        .outputMode("append")
        .partitionBy("topic", "kafka_date")
        .option("compression", "snappy")
        .option("maxRecordsPerFile", 100000)
        .option("checkpointLocation", checkpoint)
    )
    if available_now:
        writer = writer.trigger(availableNow=True)
    else:
        writer = writer.trigger(processingTime="60 seconds")
    return writer.start(output)


def audit_bronze(spark, output):
    records = spark.read.parquet(output).where(F.col("topic").isin(*TOPICS))
    payload = F.col("value").cast("string")
    operation = F.coalesce(F.get_json_object(payload, "$.payload.op"), F.get_json_object(payload, "$.op"))
    counts = records.groupBy("topic").agg(
        F.count("*").alias("rows"),
        F.count_distinct("partition", "offset").alias("distinct_offsets"),
        F.count_if(operation == "r").alias("snapshot_rows"),
        F.count_distinct(F.when(operation == "r", F.col("key"))).alias("snapshot_keys"),
    )
    summary = counts.orderBy("topic").collect()
    for row in summary:
        print(row.asDict(), flush=True)
    records.groupBy("topic", "partition").agg(
        F.min("offset").alias("first_offset"), F.max("offset").alias("last_offset"),
    ).orderBy("topic", "partition").show(truncate=False)
    if {row.topic for row in summary} != set(TOPICS):
        raise RuntimeError("Bronze output is missing a warehouse CDC topic")
    if any(row.rows != row.distinct_offsets for row in summary):
        raise RuntimeError("Bronze output contains duplicate Kafka coordinates")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--available-now", action="store_true")
    mode.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    endpoint = urlsplit(os.environ["MINIO_ENDPOINT_URL"])
    if (
        endpoint.scheme not in {"https", "http"} or not endpoint.hostname
        or endpoint.username is not None or endpoint.path not in {"", "/"}
        or endpoint.query or endpoint.fragment
    ):
        raise ValueError("MINIO_ENDPOINT_URL must be an HTTP(S) endpoint without credentials")
    spark = (
        SparkSession.builder.appName(QUERY_NAME)
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.hadoop.fs.s3a.endpoint", endpoint.netloc)
        .config("spark.hadoop.fs.s3a.path.style.access", "true")
        .config("spark.hadoop.fs.s3a.connection.ssl.enabled", str(endpoint.scheme == "https").lower())
        .config("spark.sql.streaming.checkpointFileManagerClass", FILE_MANAGER)
        .getOrCreate()
    )
    try:
        output = os.environ.get("BRONZE_OUTPUT", OUTPUT)
        if args.audit:
            audit_bronze(spark, output)
            return
        query = write_bronze(
            kafka_records(spark, os.environ["KAFKA_BOOTSTRAP_SERVERS"]),
            output,
            os.environ.get("BRONZE_CHECKPOINT", CHECKPOINT),
            available_now=args.available_now,
        )
        query.awaitTermination()
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
