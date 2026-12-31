"""Submit the inventory batch from verified Bronze through Silver, Gold and MongoDB."""

import json
import os
import sys
from datetime import date, datetime, time, timedelta, timezone
from hashlib import sha256
from uuid import uuid4
from zoneinfo import ZoneInfo

from pyspark.sql import SparkSession, Window, functions as F


SEOUL = ZoneInfo("Asia/Seoul")


def business_window(day):
    start = datetime.combine(day, time.min, SEOUL)
    end = datetime.combine(day + timedelta(days=1), time.min, SEOUL)
    return start.astimezone(timezone.utc), end.astimezone(timezone.utc)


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


# Bronze CDC and inventory calculations
STOCK_TOPIC = "cdc_logistics_warehouse_lot_stock"
LOT_TOPIC = "cdc_logistics_inventory_lot"
MOVEMENT_TOPIC = "cdc_logistics_stock_lot_movement"
CDC_SCHEMAS = {
    STOCK_TOPIC: (
        {"warehouse_id": "STRING", "product_id": "BIGINT", "lot_id": "BIGINT"},
        {"quantity": "BIGINT", "reserved_quantity": "BIGINT"},
    ),
    LOT_TOPIC: (
        {"lot_id": "BIGINT"},
        {"product_id": "BIGINT", "lot_code": "STRING", "date_status": "STRING", "expires_on": "STRING"},
    ),
    MOVEMENT_TOPIC: (
        {"movement_id": "BIGINT", "lot_id": "BIGINT"},
        {"product_id": "BIGINT", "quantity": "BIGINT"},
    ),
}


def struct(fields):
    return "STRUCT<" + ", ".join(f"{name}: {kind}" for name, kind in fields.items()) + ">"


def normalize_cdc(spark, topic, files):
    keys, fields = CDC_SCHEMAS[topic]
    shape = struct({**keys, **fields})
    source = "STRUCT<file: STRING, pos: BIGINT, row: BIGINT, ts_ms: BIGINT>"
    payload = f"STRUCT<op: STRING, ts_ms: BIGINT, source: {source}, before: {shape}, after: {shape}>"
    records = spark.read.parquet(*files)
    raw = records.select(
        F.col("key").cast("string").alias("raw_key"),
        F.col("value").cast("string").alias("raw_value"),
        F.col("offset").cast("long").alias("offset"),
        (F.col("timestamp").cast("string") if "timestamp" in records.columns else F.lit(None).cast("string")).alias("kafka_timestamp"),
        F.input_file_name().alias("file"),
    ).withColumn("topic", F.lit(topic))
    parsed = raw.withColumn("key", F.from_json("raw_key", f"STRUCT<payload: {struct(keys)}>").payload)
    parsed = parsed.withColumn("payload", F.from_json("raw_value", f"STRUCT<payload: {payload}>").payload)
    dates = F.col("payload.after.expires_on") if topic == LOT_TOPIC else F.lit(None).cast("string")
    # Debezium may encode DATE as epoch days or an ISO calendar date.
    expiry = F.when(dates.rlike(r"^-?\d+$"), F.date_from_unix_date(dates.try_cast("int"))).otherwise(dates.try_cast("date"))
    columns = [
        F.col(f"key.{name}").alias(name) for name in keys
    ] + [
        F.when(F.col("payload.op") == "d", F.col(f"payload.before.{name}"))
        .otherwise(F.col(f"payload.after.{name}")).alias(name)
        for name in fields if name not in keys and name != "expires_on"
    ]
    frame = parsed.select(
        "topic", "file", "offset", "kafka_timestamp", "raw_key", "raw_value",
        F.regexp_extract("file", r"/partition=(\d+)/", 1).alias("partition"),
        F.to_json(F.struct(*(F.col(f"key.{name}").alias(name) for name in keys))).alias("row_key"),
        F.when(F.col("raw_value").isNull(), F.lit("t")).otherwise(F.col("payload.op")).alias("op"),
        F.when(F.col("payload.op") == "r", F.col("payload.ts_ms")).otherwise(F.col("payload.source.ts_ms")).alias("event_ms"),
        F.col("payload.source.file").alias("source_file"),
        F.col("payload.source.pos").alias("source_pos"),
        F.coalesce(F.col("payload.source.row"), F.lit(0)).alias("source_row"),
        dates.alias("expiry_input"), expiry.alias("expires_on"), *columns,
    )
    frame = frame.withColumn("file_number", F.regexp_extract("source_file", r"(\d+)$", 1).try_cast("long"))
    valid_key = F.lit(True)
    for key, kind in keys.items():
        value = F.col(key)
        valid_key = valid_key & (value > 0 if kind == "BIGINT" else value.rlike("^[A-Za-z0-9-]{1,32}$"))
    active = F.col("op").isin("c", "u", "r")
    if topic == STOCK_TOPIC:
        frame = frame.withColumn("reserved_quantity", F.coalesce(F.col("reserved_quantity"), F.lit(0)))
        quantity = F.col("quantity")
        valid_value = (quantity >= 0) & F.col("reserved_quantity").between(0, quantity)
    elif topic == LOT_TOPIC:
        valid_value = (F.col("product_id") > 0) & (F.length("lot_code") > 0) & F.col("date_status").isin("UNKNOWN", "GENERATED", "VERIFIED")
        valid_value = valid_value & (F.col("expiry_input").isNull() | F.col("expires_on").isNotNull())
    else:
        valid_value = (F.col("product_id") > 0) & F.col("quantity").isNotNull() & (F.col("quantity") != 0)
    frame = frame.withColumn("error_reason",
        F.when(~F.coalesce(valid_key, F.lit(False)), "invalid_key")
        .when((F.col("partition") == "") | F.col("offset").isNull() | (F.col("offset") < 0), "invalid_kafka_position")
        .when(F.col("op") == "t", F.lit(None).cast("string"))
        .when(~F.coalesce(F.col("op").isin("r", "c", "u", "d"), F.lit(False)), "invalid_operation")
        .when(~F.coalesce((F.col("event_ms") > 0) & F.col("file_number").isNotNull() & (F.col("source_pos") >= 0), F.lit(False)),
              "invalid_source_position")
        .when(active & ~F.coalesce(valid_value, F.lit(False)), "invalid_value")
    ).drop("expiry_input")
    columns = {"warehouse_id": "string", "product_id": "long", "lot_id": "long", "movement_id": "long",
               "quantity": "long", "reserved_quantity": "long", "lot_code": "string", "date_status": "string"}
    return frame.withColumns({name: F.lit(None).cast(kind) for name, kind in columns.items() if name not in frame.columns})


def latest_cdc_rows(events, cutoff_ms=None):
    active = events.where(F.col("error_reason").isNull() & (F.col("op") != "t"))
    if cutoff_ms is not None:
        active = active.where(F.col("event_ms") < cutoff_ms)
    version = Window.partitionBy("topic", "row_key").orderBy(
        F.desc("file_number"), F.desc("source_pos"), F.desc("source_row"),
        F.when(F.col("op") == "r", 0).otherwise(1).desc(), F.desc("offset"),
    )
    return active.withColumn("rank", F.row_number().over(version)).where("rank = 1").drop("rank")


def inventory_rows(states, products, locations, policies, day, threshold):
    keys = ["warehouse_id", "product_id"]
    stocks = states.where((F.col("topic") == STOCK_TOPIC) & (F.col("op") != "d")).select(
        *keys, "lot_id", "quantity", "reserved_quantity", "event_ms"
    )
    lots = states.where((F.col("topic") == LOT_TOPIC) & (F.col("op") != "d")).select(
        "lot_id", "product_id", "lot_code", "date_status", "expires_on", F.col("event_ms").alias("lot_event_ms")
    )
    joined = (stocks.join(lots, ["lot_id", "product_id"], "left")
              .join(products.select("product_id", F.lit(True).alias("known_product")), "product_id", "left")
              .join(locations.select("warehouse_id", F.lit(True).alias("known_location")), "warehouse_id", "left"))
    invalid = joined.where("lot_code IS NULL OR known_product IS NULL OR known_location IS NULL").withColumn(
        "error_reason", F.when(F.col("lot_code").isNull(), "unknown_lot")
        .when(F.col("known_product").isNull(), "unknown_product").otherwise("unknown_location")
    )
    sellable = F.col("date_status").isin("GENERATED", "VERIFIED") & (
        F.col("expires_on").isNull() | (F.col("expires_on") >= F.lit(day))
    )
    valid = joined.join(invalid.select("product_id").distinct(), "product_id", "left_anti")
    inventory = valid.groupBy(*keys).agg(
        F.sum("quantity").alias("on_hand_quantity"),
        F.sum("reserved_quantity").alias("reserved_quantity"),
        F.sum(F.when(~sellable, F.col("quantity")).otherwise(0)).alias("restricted_quantity"),
        F.sum(F.when(sellable, F.col("quantity") - F.col("reserved_quantity")).otherwise(0)).alias("available_quantity"),
        F.max(F.greatest("event_ms", "lot_event_ms")).alias("source_event_ms"),
    )
    policy = policies.where(F.col("effective_from") <= F.lit(day)).groupBy(*keys).agg(
        F.max_by("safety_stock", "effective_from").alias("safety_stock")
    )
    return (inventory.join(policy, keys, "left").fillna({"safety_stock": threshold})
            .withColumn("status", F.when(F.col("available_quantity") == 0, "out")
                        .when(F.col("available_quantity") <= F.col("safety_stock"), "low").otherwise("normal"))), invalid


def movement_facts(states, headers, day):
    expected = ["movement_id", "product_id"]
    actual = (states.where((F.col("topic") == MOVEMENT_TOPIC) & (F.col("op") != "d"))
              .groupBy(*expected).agg(F.sum("quantity").alias("observed_quantity")))
    joined = headers.join(actual, expected, "left")
    invalid = joined.where(~F.col("quantity").eqNullSafe(F.col("observed_quantity"))).withColumn(
        "error_reason", F.lit("movement_quantity_mismatch")
    )
    facts = joined.where(F.col("quantity") == F.col("observed_quantity")).withColumn(
        "movement_type", F.when((F.col("reason") == "이동") & (F.col("quantity") < 0), "transfer_out")
        .when(F.col("reason") == "이동", "transfer_in")
        .when(F.col("reason") == "입고", "receipt")
        .when(F.col("reason") == "출고", "issue")
        .when(F.col("reason").isin("매장 판매", "주문 출고"), "sale")
        .when(F.col("reason") == "반품 복구", "return")
        .when(F.col("reason") == "취소 복구", "cancellation")
        .when(F.col("reason") == "조정", "adjustment")
    ).withColumn("business_date", F.to_date(F.from_utc_timestamp("created_at", "Asia/Seoul")))
    invalid_type = facts.where(F.col("movement_type").isNull() | (
        F.col("movement_type").isin("transfer_out", "transfer_in") & F.col("transfer_id").isNull()
    )).withColumn("error_reason", F.lit("invalid_movement_type_or_transfer_id"))
    return (facts.join(invalid_type.select(*expected), expected, "left_anti")
            .where(F.col("business_date") == F.lit(day)).drop("observed_quantity")), invalid.unionByName(
        invalid_type, allowMissingColumns=True
    )


def in_transit(headers):
    return (headers.where(F.col("transfer_id").isNotNull() & (F.col("reason") == "이동"))
            .groupBy("transfer_id", "product_id").agg((-F.sum("quantity")).alias("in_transit_quantity"))
            .where(F.col("in_transit_quantity") > 0))


# Silver column names from the UMNI workbook
WORKBOOK = "umni_컬럼다운로드_20261231112404.xlsx"

LOCATION_COLUMNS = {"warehouse_id": "LGST_CNTR_NO"}
PRODUCT_COLUMNS = {"product_id": "GDS_NO"}
LOT_COLUMNS = {"lot_id": "INVT_BNDL_NO", "lot_code": "GDS_PRDCTN_UNIT_CD",
       "expires_on": "RTL_TERM_EXPRY_YMD", "date_status": "YMD_TRST_STTS_CD"}
MOVEMENT_COLUMNS = {"movement_id": "INVT_MVMN_SN", "transfer_id": "INVT_TRNSF_NO",
            "created_at": "REG_DT", "reason": "CHG_RSN_CN"}

SILVER_COLUMNS = {
    "cdc": {**LOCATION_COLUMNS, **PRODUCT_COLUMNS, **LOT_COLUMNS, **MOVEMENT_COLUMNS, "quantity": "INVT_CNT"},
    "current": {**LOCATION_COLUMNS, **PRODUCT_COLUMNS, "on_hand_quantity": "INVT_CNT"},
    "movement": {**LOCATION_COLUMNS, **PRODUCT_COLUMNS, **MOVEMENT_COLUMNS, "quantity": "INVT_CNT"},
    "transit": {**PRODUCT_COLUMNS, "transfer_id": "INVT_TRNSF_NO"},
    "dim_product": {**PRODUCT_COLUMNS, "product_name": "GDS_NM", "brand_name": "BRND_NM", "category_id": "CLSF_NO"},
    "dim_location": {**LOCATION_COLUMNS, "name": "MNGR_NM", "type": "FCLT_TYPE_CD", "region_id": "SAREA_NO",
                     "lat": "LAT", "lon": "LOT"},
    "safety_stock": {**LOCATION_COLUMNS, **PRODUCT_COLUMNS},
}


def rename_columns(rows, mapping):
    return rows.select(*(F.col(name).alias(mapping[name]) if name in mapping else F.col(name) for name in rows.columns))


def to_silver(rows, kind):
    return rename_columns(rows, SILVER_COLUMNS[kind])


def from_silver(rows, kind):
    return rename_columns(rows, {candidate: column for column, candidate in SILVER_COLUMNS[kind].items()})


# Incremental Silver and daily Gold batch
MOVEMENT_TYPES = [
    ("receipt", "입고"), ("issue", "출고"), ("sale", "판매"), ("return", "반품"),
    ("transfer_out", "이동 출고"), ("transfer_in", "이동 입고"), ("adjustment", "조정"), ("cancellation", "취소 복구"),
]


class Lake:
    def __init__(self, spark):
        self.jvm = spark._jvm
        self.config = spark._jsc.hadoopConfiguration()

    def location(self, uri):
        path = self.jvm.org.apache.hadoop.fs.Path(uri)
        return path.getFileSystem(self.config), path

    def files(self, uri):
        filesystem, path = self.location(uri)
        if not filesystem.exists(path):
            return {}
        found = {}
        for partition in filesystem.listStatus(path):
            if not partition.isDirectory() or not partition.getPath().getName().startswith("partition="):
                continue
            for item in filesystem.listStatus(partition.getPath()):
                name = item.getPath().toString()
                if item.isFile() and name.endswith(".parquet"):
                    found[name] = [item.getLen(), item.getModificationTime()]
        return found

    def read_manifest(self, uri):
        filesystem, path = self.location(uri)
        if not filesystem.exists(path):
            return {"batches": [], "days": {}}
        scanner = self.jvm.java.util.Scanner(filesystem.open(path), "UTF-8").useDelimiter(r"\A")
        try:
            return json.loads(scanner.next())
        finally:
            scanner.close()

    def commit(self, uri, manifest):
        filesystem, path = self.location(uri)
        filesystem.mkdirs(path.getParent())
        output = filesystem.create(path, True)
        try:
            output.write(bytearray(json.dumps(manifest, ensure_ascii=False, sort_keys=True).encode("utf-8")))
        finally:
            output.close()


def write(rows, path):
    rows.write.mode("error").parquet(path)
    return path


def write_silver(rows, path, kind):
    return write(to_silver(rows, kind), path)


def read_silver(spark, kind, *paths):
    return from_silver(spark.read.parquet(*paths), kind)


def literal_rows(spark, columns, rows):
    records = F.array(*(F.struct(*(F.lit(value).alias(name) for name, value in zip(columns, row))) for row in rows))
    return spark.range(1).select(F.explode(records).alias("record")).select("record.*")


def discover(lake, bronze, state):
    old = {path: signature for step in state["batches"] for path, signature in step["files"].items()}
    available, selected = {}, {}
    for topic in CDC_SCHEMAS:
        paths = lake.files(f"{bronze}/topic={topic}")
        if not paths:
            raise ValueError(f"No Bronze Parquet for {topic}")
        selected[topic] = sorted(paths.keys() - old.keys())
        available.update(paths)
    revised = [path for path in old.keys() & available.keys() if old[path] != available[path]]
    if revised:
        raise ValueError(f"An already accepted Bronze file changed: {revised[0]}")
    return selected, {path: available[path] for files in selected.values() for path in files}


def load_reference(spark, reference):
    return [read_silver(spark, kind, f"{reference}/{dataset}") for dataset, kind in (
        ("dim_product", "dim_product"), ("dim_location", "dim_location"),
        ("safety_stock", "safety_stock"), ("movement_headers", "movement"),
    )]


def jdbc_reference(spark, query):
    return (spark.read.format("jdbc").option("url", os.environ["LOT_JDBC_URL"])
            .option("driver", "org.mariadb.jdbc.Driver").option("query", query)
            .option("user", os.environ["LOT_JDBC_USER"]).option("password", os.environ["LOT_JDBC_PASSWORD"])
            .option("sessionInitStatement", "SET time_zone = '+00:00'").option("fetchsize", 1000).load())


def export_reference(spark, reference, baseline, through):
    start, _ = business_window(baseline)
    from_sql, until_sql = (value.strftime("%Y-%m-%d %H:%M:%S.%f") for value in (start, through))
    sources = {
        "dim_product": "SELECT product_id,product_name,brand_name,category_id FROM products",
        "dim_location": """SELECT warehouse_id,name,facility_type AS type,region_id,
                           latitude AS lat,longitude AS lon FROM warehouse""",
        "movement_headers": f"""
            SELECT movement_id,product_id,warehouse_id,reason,transfer_id,quantity,created_at
            FROM stock_movements WHERE created_at >= '{from_sql}' AND created_at < '{until_sql}'
        """,
    }
    for name, query in sources.items():
        frame = jdbc_reference(spark, query)
        for key in ("product_id", "movement_id"):
            if key in frame.columns:
                frame = frame.withColumn(key, F.col(key).cast("long"))
        write_silver(frame, f"{reference}/{name}", "movement" if name == "movement_headers" else name)

    policy_table = jdbc_reference(spark, """
        SELECT 1 AS present FROM information_schema.tables
        WHERE table_schema = DATABASE() AND table_name = 'inventory_safety_stock'
    """)
    if policy_table.take(1):
        policies = jdbc_reference(spark, """
            SELECT warehouse_id,product_id,effective_from,safety_stock FROM inventory_safety_stock
        """).withColumn("product_id", F.col("product_id").cast("long"))
    else:
        policies = spark.createDataFrame([], "warehouse_id STRING, product_id LONG, effective_from DATE, safety_stock INT")
    write_silver(policies, f"{reference}/safety_stock", "safety_stock")


def affected_dates(state, requested, changes, headers, baseline):
    dates = set(requested)
    if changes is None:
        return dates
    event = changes.where(F.col("topic") != MOVEMENT_TOPIC).agg(F.min("event_ms")).first()[0]
    movement = (changes.where(F.col("topic") == MOVEMENT_TOPIC).select("movement_id").distinct()
                .join(headers, "movement_id").agg(F.min("created_at")).first()[0])
    candidates = []
    if event is not None:
        candidates.append(datetime.fromtimestamp(event / 1000, timezone.utc).astimezone(SEOUL).date())
    if movement is not None:
        candidates.append(movement.replace(tzinfo=timezone.utc).astimezone(SEOUL).date())
    if candidates:
        earliest = max(baseline, min(candidates))
        dates.update(date.fromisoformat(day) for day in state["days"] if date.fromisoformat(day) >= earliest)
    return dates


def unpublished_dates(published, baseline, through):
    end = through.astimezone(SEOUL).date()
    days = (baseline + timedelta(days=offset) for offset in range((end - baseline).days))
    return {day for day in days if day.isoformat() not in published}


def current_candidates(spark, state, newest, cutoff):
    if "latest_events" not in state:
        return newest
    previous = read_silver(spark, "cdc", state["latest_events"])
    lower = state["through_ms"]
    deferred_paths = [step["events"] for step in state["batches"]
                      if step["max_ms"] is not None and step["max_ms"] >= lower and step["min_ms"] < cutoff]
    if deferred_paths:
        previous = previous.unionByName(read_silver(spark, "cdc", *deferred_paths).where(F.col("event_ms") >= lower),
                                        allowMissingColumns=True)
    return previous if newest is None else previous.unionByName(newest, allowMissingColumns=True)


def run(spark, bronze, output, reference, baseline, through, requested=None, threshold=10, reviewed=()):
    lake = Lake(spark)
    checkpoint = f"{output}/silver/inventory/_state/manifest.json"
    state = lake.read_manifest(checkpoint)
    cutoff = int(through.timestamp() * 1000)
    if "baseline" in state and state["baseline"] != str(baseline):
        raise ValueError("The baseline date differs from the saved checkpoint")
    if cutoff < state.get("through_ms", cutoff):
        raise ValueError("The verified source position moved backwards")
    files, signatures = discover(lake, bronze, state)
    if reference is None:
        reference = f"{output}/silver/inventory/source_references/{uuid4().hex}"
        export_reference(spark, reference, baseline, through)
    if requested is None:
        requested = unpublished_dates(state["days"], baseline, through)
    products, locations, policies, headers = load_reference(spark, reference)
    generation = uuid4().hex
    silver = f"{output}/silver/inventory/generation={generation}"
    gold = f"{output}/gold/inventory/generation={generation}"
    newest = None
    lineage = state.get("source_lineage")
    steps = list(state["batches"])
    if signatures:
        for topic, paths in files.items():
            if not paths:
                continue
            part = normalize_cdc(spark, topic, paths)
            newest = part if newest is None else newest.unionByName(part, allowMissingColumns=True)
        newest = newest.dropDuplicates(["topic", "partition", "offset", "raw_key", "raw_value"]).persist()
        invalid = newest.where(F.col("error_reason").isNotNull())
        if invalid.take(1):
            write_silver(invalid, f"{silver}/quarantine/cdc", "cdc")
            if reviewed:
                verified = literal_rows(spark, ["topic", "partition", "offset"], reviewed)
                invalid = invalid.join(verified, ["topic", "partition", "offset"], "left_anti")
            if invalid.take(1):
                newest.unpersist()
                raise ValueError(f"Unreviewed CDC records preserved at {silver}/quarantine/cdc")
        valid = newest.where(F.col("error_reason").isNull() & (F.col("op") != "t"))
        duplicate_offsets = valid.groupBy("topic", "partition", "offset").count().where("count > 1")
        if duplicate_offsets.take(1):
            newest.unpersist()
            raise ValueError("Different Bronze records share a Kafka topic, partition, and offset")
        sources = valid.select(F.regexp_replace("source_file", r"\d+$", "").alias("lineage")).distinct().take(2)
        prefixes = {row.lineage for row in sources} | ({lineage} if lineage is not None else set())
        if len(prefixes) > 1:
            newest.unpersist()
            raise ValueError("Mixed binlog lineages require a separately verified baseline")
        if prefixes:
            lineage = next(iter(prefixes))
        minimum, maximum = newest.agg(F.min("event_ms"), F.max("event_ms")).first()
        path = write_silver(newest, f"{silver}/inventory_change", "cdc")
        steps.append({"files": signatures, "events": path, "min_ms": minimum, "max_ms": maximum})
    try:
        candidates = current_candidates(spark, state, newest, cutoff)
        latest = latest_cdc_rows(candidates, cutoff).persist()
        day = through.astimezone(SEOUL).date()
        try:
            current, invalid = inventory_rows(latest, products, locations, policies, day, threshold)
            write_silver(invalid, f"{silver}/quarantine/reference", "cdc")
            unresolved = bool(invalid.take(1))
            latest_path = write_silver(latest, f"{silver}/latest_events", "cdc")
            current_path = write_silver(current, f"{silver}/inventory_current", "current")
            transit_path = write_silver(in_transit(headers.where(F.col("created_at") < F.lit(through))),
                                        f"{silver}/inventory_in_transit", "transit")

            dates = dict(state["days"])
            days = affected_dates(state, requested, newest, headers, baseline)
            if any(d < baseline or business_window(d)[1] > through for d in days):
                raise ValueError("Daily snapshots require a complete verified date at or after baseline")
            if days:
                changes = read_silver(spark, "cdc", *(step["events"] for step in steps))
                for date_key in sorted(days):
                    start, end = business_window(date_key)
                    position = int(end.timestamp() * 1000)
                    stock, bad_stock = inventory_rows(latest_cdc_rows(changes, position), products, locations,
                                                          policies, date_key, threshold)
                    movements, invalid_moves = movement_facts(
                        latest, headers.where((F.col("created_at") >= F.lit(start)) & (F.col("created_at") < F.lit(end))),
                        date_key,
                    )
                    daily = f"{gold}/date={date_key}"
                    write_silver(bad_stock, f"{silver}/quarantine/date={date_key}/stock", "cdc")
                    write_silver(invalid_moves, f"{silver}/quarantine/date={date_key}/movements", "movement")
                    if bad_stock.take(1) or invalid_moves.take(1):
                        raise ValueError(f"Daily snapshot {date_key} has unmatched stock or movement data")
                    stock_path = write(stock.withColumn("business_date", F.lit(date_key)),
                                       f"{daily}/fact_inventory_snapshot_daily")
                    movement_path = write(movements, f"{daily}/fact_inventory_movement")
                    write_silver(movements, f"{silver}/inventory_movement/date={date_key}", "movement")
                    dates[str(date_key)] = {
                        "generation": generation, "snapshot": stock_path, "movement": movement_path, "dimensions": gold,
                    }
                dim_dates = literal_rows(spark, ["business_date"], [(date.fromisoformat(day),) for day in sorted(dates)])
                write(dim_dates.select("business_date", F.dayofweek("business_date").alias("day_of_week"),
                                       F.month("business_date").alias("month")), f"{gold}/dim_date")
                write(products, f"{gold}/dim_product")
                write(locations, f"{gold}/dim_location")
                write(literal_rows(spark, ["movement_type", "name"], MOVEMENT_TYPES), f"{gold}/dim_movement_type")

            manifest = {
                "generation": generation, "through_ms": cutoff, "baseline": str(baseline), "reference": reference,
                "latest_events": latest_path, "inventory_current": current_path, "inventory_in_transit": transit_path,
                "gold_dimensions": gold if days else state.get("gold_dimensions"), "batches": steps, "days": dates,
                "source_lineage": lineage, "unresolved_references": unresolved,
                "silver_column_source": WORKBOOK,
            }
            lake.commit(checkpoint, manifest)
            return manifest
        finally:
            latest.unpersist()
    finally:
        if newest is not None:
            newest.unpersist()


# MongoDB inventory publication
MONGO_PUBLICATIONS = "inventory_silver_publications"
MONGO_PRODUCTS = "inventory_silver_products"
MONGO_LOCATIONS = "inventory_silver_locations"
MONGO_DAILY = "inventory_gold_daily_products"


def bulk_replace(collection, documents):
    from pymongo import ReplaceOne

    batch = []
    for document in documents:
        batch.append(ReplaceOne({"_id": document["_id"]}, document, upsert=True))
        if len(batch) == 100:
            collection.bulk_write(batch, ordered=False)
            batch.clear()
    if batch:
        collection.bulk_write(batch, ordered=False)


def changed_documents(documents, previous, pointers):
    for document in documents:
        identifier = document["_id"]
        _, key = identifier.split(":", 1)
        payload = {field: value for field, value in document.items() if field != "_id"}
        digest = sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()
        prior = previous.get(key)
        if prior and prior[0] == digest:
            pointers[key] = prior
        else:
            pointers[key] = [digest, identifier]
            yield document


def product_rows(inventory, products, locations, transit=None):
    metadata = locations.select("warehouse_id", "name", "type", F.col("lat").cast("double").alias("lat"),
                                F.col("lon").cast("double").alias("lon"))
    by_product = (
        inventory.join(metadata, "warehouse_id")
        .groupBy("product_id")
        .agg(F.sum("available_quantity").alias("total_quantity"), F.collect_list(F.struct(
            "warehouse_id", "name", "type", "lat", "lon", F.col("available_quantity").alias("quantity"),
            "on_hand_quantity", "reserved_quantity", "restricted_quantity", "safety_stock", "status",
        )).alias("locations"))
        .join(products.select("product_id", "product_name"), "product_id")
    )
    if transit is not None:
        amounts = transit.groupBy("product_id").agg(F.sum("in_transit_quantity").alias("in_transit_quantity"))
        by_product = by_product.join(amounts, "product_id", "left").fillna({"in_transit_quantity": 0})
    return by_product


def product_documents(rows, generation, day=None):
    for row in rows.toLocalIterator():
        data = row.asDict(recursive=True)
        product = data.pop("product_id")
        data["locations"].sort(key=lambda location: location["warehouse_id"])
        prefix = f"{day}:" if day else ""
        yield {"_id": f"{prefix}{generation}:{product}", **data}


def location_documents(inventory, products, generation):
    fields = (
        "product_id", "product_name", "brand_name", F.col("available_quantity").alias("quantity"),
        "on_hand_quantity", "reserved_quantity", "restricted_quantity", "safety_stock", "status",
    )
    rows = inventory.join(products.select("product_id", "product_name", "brand_name"), "product_id").groupBy(
        "warehouse_id"
    ).agg(F.collect_list(F.struct(*fields)).alias("items"))
    for row in rows.toLocalIterator():
        items = [item.asDict() for item in row["items"]]
        items.sort(key=lambda item: item["product_id"])
        yield {"_id": f"{generation}:{row.warehouse_id}", "items": items}


def publish(spark, manifest):
    from pymongo import MongoClient

    if manifest.get("unresolved_references"):
        raise ValueError("Silver has unresolved references; inspect the quarantine before publishing")
    with MongoClient(os.environ["LOT_MONGO_URI"], tz_aware=True, timeoutMS=10000) as client:
        database = client[os.environ["LOT_MONGO_DB"]]
        versions = database[MONGO_PUBLICATIONS]
        active = versions.find_one({"_id": "current"})
        if active and active["through_ms"] > manifest["through_ms"]:
            raise ValueError("MongoDB already has a newer inventory snapshot")
        products = from_silver(spark.read.parquet(manifest["reference"] + "/dim_product"), "dim_product")
        locations = from_silver(spark.read.parquet(manifest["reference"] + "/dim_location"), "dim_location")
        published = datetime.now(timezone.utc)
        version = manifest["generation"]
        current = from_silver(spark.read.parquet(manifest["inventory_current"]), "current")
        transit = from_silver(spark.read.parquet(manifest["inventory_in_transit"]), "transit")
        product_pointers, location_pointers = {}, {}
        active = active or {}
        bulk_replace(database[MONGO_PRODUCTS], changed_documents(
            product_documents(product_rows(current, products, locations, transit), version),
            active.get("products", {}), product_pointers,
        ))
        bulk_replace(database[MONGO_LOCATIONS], changed_documents(
            location_documents(current, products, version), active.get("locations", {}), location_pointers,
        ))
        for day, entry in sorted(manifest["days"].items()):
            complete = versions.find_one({"_id": day}, {"generation": 1})
            if complete and complete["generation"] == entry["generation"]:
                continue
            gold = spark.read.parquet(entry["snapshot"])
            dated_products = spark.read.parquet(entry["dimensions"] + "/dim_product")
            dated_locations = spark.read.parquet(entry["dimensions"] + "/dim_location")
            bulk_replace(database[MONGO_DAILY], product_documents(product_rows(gold, dated_products, dated_locations),
                                                            entry["generation"], day))
            versions.replace_one({"_id": day}, {"_id": day, "generation": entry["generation"],
                                                "data_updated_at": published}, upsert=True)
        versions.replace_one({"_id": "current"}, {
            "_id": "current", "generation": version, "through_ms": manifest["through_ms"],
            "data_updated_at": published, "products": product_pointers, "locations": location_pointers,
        }, upsert=True)


def utc(value):
    instant = datetime.fromisoformat(value)
    if instant.tzinfo is None:
        raise ValueError("Include a UTC offset in the verified timestamp")
    return instant.astimezone(timezone.utc)


def main():
    if len(sys.argv) != 1:
        raise SystemExit("Run this batch without arguments. Use the private LOT inventory environment file.")
    try:
        baseline = date.fromisoformat(os.environ["LOT_BASELINE_DATE"])
        through = utc(os.environ["LOT_BRONZE_VERIFIED_THROUGH"])
    except (KeyError, ValueError) as exc:
        raise SystemExit(f"Check LOT_BASELINE_DATE and LOT_BRONZE_VERIFIED_THROUGH: {exc}") from exc
    if not business_window(baseline)[0] < through <= datetime.now(timezone.utc):
        raise SystemExit("The verified Bronze time must follow the baseline start and must not be in the future.")
    mongo_uri = os.getenv("LOT_MONGO_URI")
    mongo_db = os.getenv("LOT_MONGO_DB")
    if bool(mongo_uri) != bool(mongo_db):
        raise SystemExit("Set both LOT_MONGO_URI and LOT_MONGO_DB to publish to MongoDB.")
    bronze = os.environ["LOT_BRONZE_PATH"].rstrip("/")
    output = os.environ["LOT_OUTPUT_PATH"].rstrip("/")
    spark = (SparkSession.builder.appName("OMNI inventory medallion")
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS").getOrCreate())
    try:
        if bronze.startswith("s3a://") or output.startswith("s3a://"):
            configure_s3(spark)
        manifest = run(spark, bronze, output, None, baseline, through)
        if mongo_uri:
            publish(spark, manifest)
        print(json.dumps({"generation": manifest["generation"], "days": sorted(manifest["days"])}))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
