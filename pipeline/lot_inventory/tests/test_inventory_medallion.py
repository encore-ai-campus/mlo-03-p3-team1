import json
import os
from datetime import date, datetime, timedelta, timezone

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from pyspark.sql import SparkSession

from spark import inventory_medallion as job


DAY = date(2026, 1, 2)
START, END = job.business_window(DAY)
CLOSE = int(END.timestamp() * 1000)


@pytest.fixture(scope="module")
def spark():
    session = (SparkSession.builder.master("local[2]").appName("Inventory medallion test")
               .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "2")
               .config("spark.sql.session.timeZone", "UTC").getOrCreate())
    yield session
    session.stop()


def event(offset, keys, values, position, relative=-1000, op="u"):
    stamp = CLOSE + relative
    return {
        "key": json.dumps({"payload": keys}).encode(),
        "value": None if op == "t" else json.dumps({"payload": {
            "op": op, "ts_ms": stamp,
            "source": {"file": "mariadb-bin.000002", "pos": position, "row": 0, "ts_ms": stamp},
            "before": None, "after": values,
        }}).encode(),
        "offset": offset,
        "timestamp": stamp,
    }


def put(root, topic, events, name="0"):
    folder = root / f"topic={topic}" / "partition=0"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.parquet"
    pq.write_table(pa.Table.from_pylist(events), path)
    return path.as_uri()


def keys(location):
    return {"warehouse_id": location, "lot_id": 1, "product_id": 1}


def references(spark, path):
    for name, query in {
        "dim_product": "SELECT CAST(1 AS BIGINT) AS product_id, 'Pilot SKU' AS product_name, 'Test' AS brand_name, 1 AS category_id",
        "dim_location": """SELECT * FROM VALUES
            ('DC-01','Center','센터',1,37.1,127.0),('ST-A','A','오프라인 매장',1,37.4,127.0),
            ('ST-B','B','오프라인 매장',1,37.5,127.0),('ST-C','C','오프라인 매장',1,37.6,127.0)
            AS location(warehouse_id,name,type,region_id,lat,lon)""",
        "safety_stock": """SELECT 'ST-B' AS warehouse_id, CAST(1 AS BIGINT) AS product_id,
                             DATE '2026-01-01' AS effective_from, 2 AS safety_stock""",
        "movement_headers": """SELECT cast(id AS BIGINT) AS movement_id, CAST(1 AS BIGINT) AS product_id,
                              warehouse_id, reason, transfer_id, quantity, created_at
            FROM VALUES (10,'ST-A','매장 판매',NULL,-1,TIMESTAMP '2026-01-02 14:59:57'),
              (11,'DC-01','이동','move-1',-2,TIMESTAMP '2026-01-02 14:59:57'),
              (12,'ST-B','이동','move-1',2,TIMESTAMP '2026-01-02 15:00:01')
            AS header(id,warehouse_id,reason,transfer_id,quantity,created_at)""",
    }.items():
        kind = "movement" if name == "movement_headers" else name
        job.write_silver(spark.sql(query), f"{path}/{name}", kind)


def test_only_unpublished_dates_through_the_verified_kst_midnight_are_requested():
    next_day = DAY + timedelta(days=1)
    two_days_later = DAY + timedelta(days=2)
    assert job.unpublished_dates({}, DAY, END - timedelta(seconds=1)) == set()
    assert job.unpublished_dates({}, DAY, END) == {DAY}
    assert job.unpublished_dates({next_day.isoformat(): {}}, DAY, END + timedelta(days=2)) == {
        DAY, two_days_later,
    }


def test_reference_export_accepts_a_database_without_safety_stock_settings(spark, monkeypatch):
    queries = []
    schemas = {}

    def query(session, sql):
        queries.append(sql)
        return session.range(0)

    monkeypatch.setattr(job, "jdbc_reference", query)
    monkeypatch.setattr(job, "write_silver", lambda rows, path, kind: schemas.update({kind: rows.schema.simpleString()}))
    job.export_reference(spark, "/reference", DAY, END)
    assert any("information_schema.tables" in query for query in queries)
    assert not any("FROM inventory_safety_stock" in query for query in queries)
    assert schemas["safety_stock"] == "struct<warehouse_id:string,product_id:bigint,effective_from:date,safety_stock:int>"


def test_incremental_snapshot_and_late_event_rebuild(spark, tmp_path, monkeypatch):
    root = tmp_path / "bronze"
    lot = {"lot_id": 1}
    put(root, job.LOT_TOPIC, [event(0, lot, {
        "product_id": 1, "lot_code": "verified", "date_status": "VERIFIED", "expires_on": "2099-01-01",
    }, 1, relative=-10000, op="r")])
    duplicate = event(4, keys("ST-A"), {"quantity": 0}, 50)
    put(root, job.STOCK_TOPIC, [
        event(0, keys("ST-A"), {"quantity": 1}, 10, op="r"),
        event(1, keys("ST-B"), {"quantity": 5, "reserved_quantity": 2}, 20, op="r"),
        event(2, keys("DC-01"), {"quantity": 10}, 30, op="r"),
        event(3, keys("ST-C"), {"quantity": 4}, 40, op="c"),
        duplicate, duplicate,
        event(5, keys("ST-C"), None, 60, op="d"),
        event(6, keys("ST-C"), None, 60, op="t"),
        event(7, keys("DC-01"), {"quantity": 8}, 70),
        event(8, keys("ST-B"), {"quantity": 7, "reserved_quantity": 2}, 100, relative=1000),
        event(9, keys("ST-A"), {"quantity": 1}, 45),  # Late delivery of an older source position.
    ])
    put(root, job.MOVEMENT_TOPIC, [
        event(0, {"movement_id": 10, **lot}, {"product_id": 1, "quantity": -1}, 55),
        event(1, {"movement_id": 11, **lot}, {"product_id": 1, "quantity": -2}, 75),
        event(2, {"movement_id": 12, **lot}, {"product_id": 1, "quantity": 2}, 110, relative=1000),
    ])
    output = (tmp_path / "lake").as_uri()
    through = END + timedelta(minutes=1)
    monkeypatch.setattr(job, "export_reference", lambda session, path, baseline, through: references(session, path))
    first = job.run(spark, root.as_uri(), output, None, DAY, through)
    reference = first["reference"]
    assert reference.startswith(f"{output}/silver/inventory/source_references/")
    assert {"LGST_CNTR_NO", "LAT", "LOT"}.issubset(spark.read.parquet(f"{reference}/dim_location").columns)
    partition = first["days"][str(DAY)]
    history = {row.warehouse_id: row for row in spark.read.parquet(partition["snapshot"]).collect()}
    assert {key: row.available_quantity for key, row in history.items()} == {"DC-01": 8, "ST-A": 0, "ST-B": 3}
    assert history["ST-A"].status == "out"
    assert history["ST-B"].reserved_quantity == 2 and history["ST-B"].status == "normal"
    assert {row.movement_type for row in spark.read.parquet(partition["movement"]).collect()} == {"sale", "transfer_out"}
    silver = spark.read.parquet(first["inventory_current"])
    assert {"LGST_CNTR_NO", "GDS_NO", "INVT_CNT", "available_quantity"}.issubset(silver.columns)
    assert "warehouse_id" not in silver.columns and "on_hand_quantity" not in silver.columns
    changes = spark.read.parquet(first["batches"][0]["events"])
    assert {"LGST_CNTR_NO", "GDS_NO", "INVT_BNDL_NO", "INVT_MVMN_SN", "INVT_CNT"}.issubset(changes.columns)
    assert first["silver_column_source"] == "umni_컬럼다운로드_20261231112404.xlsx"
    current = job.read_silver(spark, "current", first["inventory_current"])
    assert current.where("warehouse_id = 'ST-B'").first().available_quantity == 5
    through_dispatch = job.read_silver(spark, "movement", f"{reference}/movement_headers").where("movement_id <= 11")
    assert job.in_transit(through_dispatch).first().in_transit_quantity == 2
    assert spark.read.parquet(first["inventory_in_transit"]).count() == 0
    mongo_uri = os.getenv("LOT_TEST_MONGO_URI")
    if mongo_uri:
        from pymongo import MongoClient

        monkeypatch.setenv("LOT_MONGO_URI", mongo_uri)
        job.publish(spark, first)
        mongo = MongoClient(mongo_uri, timeoutMS=5000)[os.environ["LOT_MONGO_DB"]]
        published_first = mongo.inventory_silver_publications.find_one({"_id": "current"})

    put(root, job.STOCK_TOPIC, [event(10, keys("ST-B"), {"quantity": 4, "reserved_quantity": 2}, 90, relative=-500)], "10")
    second = job.run(spark, root.as_uri(), output, reference, DAY, through, [])
    assert len(second["batches"]) == 2
    assert len(second["batches"][-1]["files"]) == 1
    revised = spark.read.parquet(second["days"][str(DAY)]["snapshot"]).where("warehouse_id='ST-B'").first()
    assert revised.available_quantity == 2 and revised.status == "low"
    assert job.read_silver(spark, "current", second["inventory_current"]).where("warehouse_id='ST-B'").first().available_quantity == 5
    if mongo_uri:
        job.publish(spark, second)
        published_second = mongo.inventory_silver_publications.find_one({"_id": "current"})
        assert published_first["products"]["1"] == published_second["products"]["1"]
        daily_id = f"{DAY}:{second['days'][str(DAY)]['generation']}:1"
        assert mongo.inventory_gold_daily_products.find_one({"_id": daily_id})["total_quantity"] == 10
        mongo.client.close()


def test_quarantine_contains_invalid_quantity_and_original_envelope(spark, tmp_path):
    put(tmp_path, job.STOCK_TOPIC, [event(1, keys("ST-B"), {"quantity": 1, "reserved_quantity": 2}, 5)])
    files = job.Lake(spark).files(tmp_path.as_uri() + "/topic=" + job.STOCK_TOPIC)
    record = job.normalize_cdc(spark, job.STOCK_TOPIC, sorted(files)).first()
    assert record.error_reason == "invalid_value"
    assert record.offset == 1 and record.partition == "0" and record.source_pos == 5
    assert json.loads(record.raw_value)["payload"]["after"]["reserved_quantity"] == 2


def test_business_window_uses_korean_midnight():
    assert START == datetime(2026, 1, 1, 15, tzinfo=timezone.utc)
    assert END == datetime(2026, 1, 2, 15, tzinfo=timezone.utc)


def test_movement_total_must_match_the_ledger(spark):
    states = spark.sql("""
        SELECT 'cdc_logistics_stock_lot_movement' AS topic, 'r' AS op,
               1L AS movement_id, 2L AS product_id, -3L AS quantity
    """)
    headers = spark.sql("""
        SELECT 1L AS movement_id, 2L AS product_id, 'ST-A' AS warehouse_id, '이동' AS reason,
               'move-1' AS transfer_id, -4L AS quantity, TIMESTAMP '2026-01-02 03:00:00' AS created_at
    """)
    facts, invalid = job.movement_facts(states, headers, DAY)
    assert facts.count() == 0
    assert invalid.first().error_reason == "movement_quantity_mismatch"
