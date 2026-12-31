import base64
import json
from datetime import date, datetime, timedelta, timezone

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession
from pyspark.sql import functions as F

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
    unknown_lot = {"lot_id": 16}
    unknown_stock = {"warehouse_id": "ST-Z", "product_id": 4, **unknown_lot}
    received_on = (DAY - timedelta(days=95) - date(1970, 1, 1)).days
    expires_on = (DAY + timedelta(days=15) - date(1970, 1, 1)).days
    unit_cost = base64.b64encode((1200).to_bytes(2, "big")).decode()
    archive(path, batch.LOT_TOPIC, [
        record(0, lot, {**product, "lot_code": "L15", "date_status": "VERIFIED",
                        "received_on": received_on, "manufactured_on": received_on - 1,
                        "expires_on": expires_on, "receipt_unit_cost": unit_cost}, "r"),
        record(1, unknown_lot, {"product_id": 4, "lot_code": "L16", "date_status": "GENERATED",
                                 "received_on": received_on - 15, "expires_on": expires_on}, "r"),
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
        record(9, unknown_stock, {"quantity": 20}),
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
        ("ST-Z", 20, "normal"),
    ]
    assert dataset("gold/logistics/stock_status_by_location").count() == 2
    assert dataset("silver/logistics/warehouse_lot_stock").select("lot_code").distinct().first()[0] == "L15"
    transfers = dataset("silver/logistics/stock_lot_movements").orderBy("movement_id", "lot_id").collect()
    assert [(row.transfer_id, row.quantity) for row in transfers] == [
        ("transfer-101", -3), ("transfer-101", -1), ("transfer-101", 4),
    ]
    daily = dataset("gold/logistics/inventory_movement_daily").orderBy("warehouse_id").collect()
    assert [(row.quantity, row.movement_count) for row in daily] == [(-4, 1), (4, 1)]

    lot_daily = dataset("gold/logistics/lot_inventory_daily").orderBy("warehouse_id").collect()
    assert [(row.warehouse_id, row.days_in_stock, row.days_until_expiry,
             str(row.receipt_unit_cost) if row.receipt_unit_cost is not None else None,
             str(row.inventory_cost) if row.inventory_cost is not None else None)
            for row in lot_daily] == [
        ("ST-A", 95, 15, "12.00", "120.00"),
        ("ST-B", 95, 15, "12.00", "0.00"),
        ("ST-D", 95, 15, "12.00", "132.00"),
        ("ST-Z", None, None, None, None),
    ]
    aging = dataset("gold/logistics/inventory_aging_summary").orderBy("warehouse_id").collect()
    assert [(row.warehouse_id, row.aging_bucket, row.quantity) for row in aging] == [
        ("ST-A", "90_plus", 10), ("ST-D", "90_plus", 11), ("ST-Z", "unverified", 20),
    ]
    expiry = dataset("gold/logistics/expiry_risk_current").orderBy("warehouse_id").collect()
    assert [(row.warehouse_id, row.quantity, row.days_until_expiry) for row in expiry] == [
        ("ST-A", 10, 15), ("ST-D", 11, 15),
    ]


def test_rejects_incomplete_movement(spark_session, bronze):
    fields = {"product_id": "BIGINT", "quantity": "BIGINT"}
    events = batch.read_events(spark_session, bronze, batch.MOVEMENT_TOPIC, batch.MOVEMENT_KEYS, fields)
    lots = batch.latest_rows(events, batch.MOVEMENT_KEYS, fields)
    with pytest.raises(ValueError, match="do not match the MariaDB ledger"):
        batch.checked_movements(lots, headers_for(spark_session, second_quantity=5))


def test_rejects_invalid_lot_chronology(spark_session, bronze):
    stock = batch.stock_at(spark_session, bronze, batch.business_window(DAY)[1])
    invalid = (stock.withColumn("manufactured_on", F.lit(DAY))
               .withColumn("expires_on", F.date_sub(F.lit(DAY), 1)))
    with pytest.raises(ValueError, match="Invalid LOT data"):
        batch.check_lot_quality(invalid, DAY)


def test_aging_and_expiry_boundaries(spark_session):
    daily = spark_session.sql("""
        SELECT DATE '2026-01-02' AS as_of_date, 'ST-A' AS warehouse_id,
               3 AS product_id, id AS lot_id, CONCAT('L', id) AS lot_code,
               1 AS quantity, CAST(1 AS DECIMAL(28,2)) AS inventory_cost,
               days_in_stock, days_until_expiry,
               DATE '2026-01-02' AS expires_on
        FROM VALUES (1, 29, 0), (2, 30, 30), (3, 59, 31),
                    (4, 60, -1), (5, 89, NULL), (6, 90, NULL)
        AS rows(id, days_in_stock, days_until_expiry)
    """)
    aging = batch.inventory_aging_summary(daily).collect()
    assert {row.aging_bucket: row.quantity for row in aging} == {
        "under_30": 1, "30_to_59": 2, "60_to_89": 1, "90_plus": 1, "expired": 1,
    }
    expiry = batch.expiry_risk_current(daily).select("lot_id").collect()
    assert {row.lot_id for row in expiry} == {1, 2}
