import json
import sys
from pathlib import Path

import pytest
from pyspark.sql import SparkSession, functions as F

sys.path.insert(0, str(Path(__file__).parents[3] / "spark"))
import inventory_medallion as medallion
import lot_bronze_stream as job


KAFKA = ("key BINARY, value BINARY, topic STRING, partition INT, offset BIGINT, timestamp TIMESTAMP, "
         "timestampType INT, headers ARRAY<STRUCT<key: STRING, value: BINARY>>")


@pytest.fixture(scope="module")
def spark():
    session = (SparkSession.builder.master("local[2]").appName("LOT bronze stream test")
               .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "2")
               .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    yield session
    session.stop()


def message(topic, offset, keys, before, after, op="u", partition=0):
    value = None if op is None else json.dumps({"payload": {
        "op": op, "ts_ms": 1798706888297, "before": before, "after": after,
        "source": {"file": "mariadb-bin.000014", "pos": 656572056 + offset, "row": 0, "ts_ms": 1798706887000},
    }}, ensure_ascii=False)
    return json.dumps({"payload": keys}), value, topic, partition, offset


def kafka(spark, messages):
    rows = json.dumps([dict(zip(("k", "v", "topic", "partition", "offset"), item)) for item in messages])
    shape = "ARRAY<STRUCT<k: STRING, v: STRING, topic: STRING, partition: INT, offset: BIGINT>>"
    return spark.range(1).select(F.inline(F.from_json(F.lit(rows), shape))).selectExpr(
        "CAST(k AS BINARY) AS key", "CAST(v AS BINARY) AS value", "topic", "partition", "offset",
        "timestamp_millis(1798706889163 + offset) AS timestamp", "0 AS timestampType",
        "array(named_struct('key', '__debezium.context.taskId', 'value', CAST('0' AS BINARY))) AS headers")


STOCK_KEY = {"warehouse_id": "MFC-102", "product_id": 1496, "lot_id": 5982}


def shipped(offset=0):
    return [
        message(job.STOCK_TOPIC, offset, STOCK_KEY, {**STOCK_KEY, "quantity": 7}, {**STOCK_KEY, "quantity": 6}),
        message(job.MOVEMENT_TOPIC, offset, {"movement_id": 10 + offset, "lot_id": 5982}, None,
                {"movement_id": 10 + offset, "lot_id": 5982, "product_id": 1496, "quantity": -1,
                 "warehouse_id": "MFC-102", "order_id": 2256326, "reason": "주문 출고"}, op="c", partition=2),
    ]


def store(spark, folder):
    incoming = spark.readStream.schema(KAFKA).parquet((folder / "kafka").as_uri())
    query = job.write_bronze(incoming, (folder / "bronze").as_uri(), (folder / "checkpoint").as_uri(), available_now=True)
    assert query.awaitTermination(60)
    return spark.read.parquet((folder / "bronze").as_uri())


def test_restart_appends_only_new_records_and_keeps_originals(spark, tmp_path):
    first = kafka(spark, shipped())
    first.write.parquet((tmp_path / "kafka").as_uri())
    assert store(spark, tmp_path).count() == 2
    assert store(spark, tmp_path).count() == 2

    tombstone = message(job.STOCK_TOPIC, 2, STOCK_KEY, None, None, op=None)
    kafka(spark, [*shipped(1), tombstone]).write.mode("append").parquet((tmp_path / "kafka").as_uri())
    saved = store(spark, tmp_path)
    assert saved.count() == 5
    ranges, problems = job.check_bronze(saved)
    assert not problems
    assert {(row.topic, row.partition, row.first, row.last) for row in ranges} == {
        (job.STOCK_TOPIC, 0, 0, 2), (job.MOVEMENT_TOPIC, 2, 0, 1)}

    source = spark.read.parquet((tmp_path / "kafka").as_uri())
    columns = ["topic", "partition", "offset", "key", "value", "timestamp", "headers"]
    assert saved.select(columns).exceptAll(source.select(columns)).isEmpty()
    assert saved.where(F.col("value").isNull()).count() == 1


def test_output_layout_is_readable_by_the_inventory_batch(spark, tmp_path):
    kafka(spark, shipped()).write.parquet((tmp_path / "kafka").as_uri())
    store(spark, tmp_path)
    files = list(medallion.Lake(spark).files(f"{(tmp_path / 'bronze').as_uri()}/topic={job.STOCK_TOPIC}"))
    row = medallion.normalize_cdc(spark, job.STOCK_TOPIC, files).first()
    assert (row.error_reason, row.partition, row.warehouse_id, row.quantity) == (None, "0", "MFC-102", 6)


def test_check_reports_duplicates_gaps_and_missing_topics(spark):
    stock = [shipped(offset)[0] for offset in (0, 0, 2)]
    _, problems = job.check_bronze(kafka(spark, stock))
    assert problems == [f"{job.MOVEMENT_TOPIC} has no stored rows", f"{job.STOCK_TOPIC}/0 has 1 duplicated rows",
                        f"{job.STOCK_TOPIC}/0 has 1 missing offsets"]


def test_recent_changes_skip_snapshot_rows(spark):
    snapshot = message(job.STOCK_TOPIC, 5, STOCK_KEY, None, {**STOCK_KEY, "quantity": 7}, op="r")
    rows = kafka(spark, [*shipped(), snapshot])
    stock = job.recent_changes(rows, job.STOCK_TOPIC, 10).collect()
    assert [(row.before, row.after) for row in stock] == [("7", "6")]
    moved = job.recent_changes(rows, job.MOVEMENT_TOPIC, 10).first()
    assert (moved.order_id, moved.lot_id, moved.quantity, moved.reason) == ("2256326", "5982", "-1", "주문 출고")
