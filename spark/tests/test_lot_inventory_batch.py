import json
from datetime import date, datetime, timezone

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession

from spark import lot_inventory_batch as batch

DAY = date(2026, 1, 2)
CUTOFF = int(batch.business_window(DAY)[1].timestamp() * 1000)


@pytest.fixture(scope="module")
def spark_session():
    session = (
        SparkSession.builder.master("local[2]").appName("LOT batch tests")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.shuffle.partitions", "2")
        .getOrCreate()
    )
    yield session
    session.stop()


def record(offset, keys, after, op="c", event_ms=CUTOFF - 1000):
    key = json.dumps({"schema": {}, "payload": keys}).encode()
    value = None if op is None else json.dumps({"schema": {}, "payload": {
        "op": op, "ts_ms": event_ms, "source": {"ts_ms": 0 if op == "r" else event_ms},
        "after": after,
    }}).encode()
    return {"key": key, "value": value, "offset": offset}


def archive(root, topic, records):
    path = root / f"topic={topic}" / "partition=0"
    path.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(records), path / "0.parquet")


@pytest.fixture
def bronze(tmp_path):
    path = tmp_path / "bronze"
    lot = {"lot_id": 15}
    product = {"product_id": 3}
    stock_a = {"warehouse_id": "ST-A", **product, **lot}
    stock_b = {"warehouse_id": "ST-B", **product, **lot}
    stock_c = {"warehouse_id": "ST-C", **product, **lot}
    stock_d = {"warehouse_id": "ST-D", **product, **lot}
    archive(path, batch.LOT_TOPIC, [
        record(0, lot, {**product, "lot_code": "L15", "date_status": "UNKNOWN"}, "r")
    ])
    archive(path, batch.STOCK_TOPIC, [
        record(2, stock_a, {"quantity": 10}, "u", CUTOFF - 2000),
        record(1, stock_a, {"quantity": 5}, "u"),
        record(2, stock_a, {"quantity": 10}, "u", CUTOFF - 2000),
        record(3, stock_a, {"quantity": 30}, "u", CUTOFF),
        record(4, stock_b, {"quantity": 0}, "r"),
        record(5, stock_c, {"quantity": 11}),
        record(6, stock_c, None, "d"),
        record(7, stock_c, None, None),
        record(8, stock_d, {"quantity": 11}),
    ])
    archive(path, batch.MOVEMENT_TOPIC, [
        record(0, {"movement_id": 101, **lot}, {**product, "quantity": -3}),
        record(1, {"movement_id": 102, **lot}, {**product, "quantity": 4}, "r", CUTOFF + 8000),
        record(2, {"movement_id": 101, "lot_id": 16}, {**product, "quantity": -1}),
    ])
    return path.as_uri()


def headers_for(spark, second_quantity=4):
    return spark.sql(f"""
        SELECT CAST(id AS BIGINT) AS movement_id, 3 AS product_id, warehouse_id, '이동' AS reason,
               'transfer-101' AS transfer_id, quantity AS expected_quantity,
               TIMESTAMP '2026-01-02 00:00:00' AS created_at
        FROM VALUES (101, 'ST-A', -4), (102, 'ST-B', {second_quantity})
        AS header(id, warehouse_id, quantity)
    """)


def test_business_window():
    start, end = batch.business_window(DAY)
    assert start == datetime(2026, 1, 1, 15, tzinfo=timezone.utc)
    assert end == datetime(2026, 1, 2, 15, tzinfo=timezone.utc)


def test_silver_gold_batch(spark_session, bronze, tmp_path, monkeypatch):
    monkeypatch.setattr(batch, "movement_headers", lambda spark, *_: headers_for(spark))
    output = (tmp_path / "output").as_uri()
    batch.run_batch(spark_session, bronze, output, DAY, threshold=10)
    assert (tmp_path / "output" / "gold/logistics/_lot_inventory_batches" / f"{DAY}.complete").is_file()

    def dataset(name):
        return spark_session.read.parquet(f"{output}/{name}/date={DAY}")

    stock = dataset("gold/logistics/inventory_snapshot_daily").orderBy("warehouse_id").collect()
    assert [(row.warehouse_id, row.quantity, row.status) for row in stock] == [
        ("ST-A", 10, "low"), ("ST-B", 0, "out"), ("ST-D", 11, "normal"),
    ]
    assert dataset("gold/logistics/stock_status_by_location").count() == 2
    assert dataset("silver/logistics/warehouse_lot_stock").select("lot_code").distinct().first()[0] == "L15"
    transfers = dataset("silver/logistics/stock_lot_movements").orderBy("movement_id", "lot_id").collect()
    assert [(row.transfer_id, row.quantity) for row in transfers] == [
        ("transfer-101", -3), ("transfer-101", -1), ("transfer-101", 4),
    ]
    daily = dataset("gold/logistics/inventory_movement_daily").orderBy("warehouse_id").collect()
    assert [(row.quantity, row.movement_count) for row in daily] == [(-4, 1), (4, 1)]


def test_rejects_incomplete_movement(spark_session, bronze):
    fields = {"product_id": "BIGINT", "quantity": "BIGINT"}
    events = batch.read_events(spark_session, bronze, batch.MOVEMENT_TOPIC, batch.MOVEMENT_KEYS, fields)
    lots = batch.latest_rows(events, batch.MOVEMENT_KEYS, fields)
    with pytest.raises(ValueError, match="do not match the MariaDB ledger"):
        batch.checked_movements(lots, headers_for(spark_session, second_quantity=5))
