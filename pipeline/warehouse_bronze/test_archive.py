from unittest.mock import Mock

import pytest

pytest.importorskip("pyspark")
from pyspark.sql import SparkSession

from pipeline.warehouse_bronze.archive import TOPICS, audit_bronze, bronze_columns, write_bronze


@pytest.fixture(scope="module")
def spark():
    spark = (
        SparkSession.builder.master("local[2]").appName("warehouse_bronze_test")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    yield spark
    spark.stop()


def records(spark):
    return spark.range(32).selectExpr(
        f"if(id < 16, '{TOPICS[0]}', '{TOPICS[1]}') AS topic",
        "0 AS partition", "id AS offset",
        "timestamp'2026-12-30 12:00:00' AS timestamp", "0 AS timestampType",
        "unhex('00FF') AS key",
        "if(id % 2 = 0, unhex('FF00'), cast(null AS binary)) AS value",
        "array(named_struct('key', 'source', 'value', unhex('AABB'))) AS headers",
    )


def test_preserves_raw_columns_and_tombstones(spark):
    sample = bronze_columns(records(spark)).where("offset = 1").first()
    assert sample.value is None
    assert sample.key == bytearray.fromhex("00FF")
    assert sample.headers[0].value == bytearray.fromhex("AABB")
    assert str(sample.kafka_date) == "2026-12-30"


def test_audit_counts_snapshot_keys_and_rejects_duplicate_offsets(spark, capsys):
    source = records(spark).selectExpr(
        "topic", "partition", "offset", "key",
        """cast('{"payload":{"op":"r"}}' as binary) AS value""",
    )
    reader = Mock()
    reader.read.parquet.return_value = source
    audit_bronze(reader, "unused")
    assert "'snapshot_rows': 16, 'snapshot_keys': 1" in capsys.readouterr().out

    reader.read.parquet.return_value = source.union(source)
    with pytest.raises(RuntimeError, match="duplicate Kafka coordinates"):
        audit_bronze(reader, "unused")


def test_restarts_without_duplicating_raw_records(spark, tmp_path):
    source = str(tmp_path / "source")
    output = str(tmp_path / "bronze")
    checkpoint = str(tmp_path / "checkpoint")
    events = records(spark)
    events.write.parquet(source)
    for _ in range(2):
        incoming = spark.readStream.schema(events.schema).parquet(source)
        query = write_bronze(incoming, output, checkpoint, available_now=True)
        assert query.awaitTermination(60)
    saved = spark.read.parquet(output)
    assert saved.count() == 32
    assert set(saved.inputFiles()) and len(saved.inputFiles()) < 32
    sample = saved.where("offset = 1").first()
    assert sample.value is None
    assert sample.key == bytearray.fromhex("00FF")
    assert sample.headers[0].value == bytearray.fromhex("AABB")
    assert str(sample.kafka_date) == "2026-12-30"
