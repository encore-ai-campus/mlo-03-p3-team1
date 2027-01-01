"""Build LOT aging, expiry and unsold-product datasets for one closed Korean business day."""

import argparse
import json
import os
from datetime import date, datetime, timedelta, timezone

from pyspark.sql import SparkSession, functions as F

import inventory_medallion as medallion
from inventory_medallion import LOT_TOPIC, MOVEMENT_TOPIC, SEOUL, STOCK_TOPIC, business_window


UNSOLD_PERIODS = (30, 60, 90)
EXPIRY_RISK_DAYS = 30

# Silver uses the candidate column names in umni_컬럼다운로드_20261231111726.xlsx.
# Derived columns that the workbook does not define keep their English names.
STOCK_COLUMNS = {
    "warehouse_id": "LGST_CNTR_NO", "product_id": "GDS_NO", "lot_id": "INVT_BNDL_NO", "quantity": "INVT_CNT",
    "lot_code": "GDS_PRDCTN_UNIT_CD", "supplier_lot_code": "SPLY_PLC_PRDCTN_UNIT_CD",
    "source_receipt_id": "ORGNL_WRHS_UNQ_NO", "received_on": "WRHS_YMD", "manufactured_on": "MNFTR_YMD",
    "expires_on": "RTL_TERM_EXPRY_YMD", "date_status": "YMD_TRST_STTS_CD",
    "receipt_unit_cost": "WRHS_UNIT_KCUR_AMT",
}
MOVEMENT_COLUMNS = {
    "movement_id": "INVT_MVMN_SN", "product_id": "GDS_NO", "lot_id": "INVT_BNDL_NO", "quantity": "INVT_CNT",
    "warehouse_id": "LGST_CNTR_NO", "reason": "CHG_RSN_CN", "order_id": "ORDR_NO",
    "transfer_id": "INVT_TRNSF_NO", "occurred_at": "REG_DT",
}
VERSION = ["topic", "row_key", "op", "event_ms", "error_reason", "file_number", "source_pos", "source_row", "offset"]
SALES_COLUMNS = {"order_id": "ORDR_NO", "product_id": "GDS_NO", "quantity": "INVT_CNT", "sold_at": "REG_DT"}


def read_files(spark, topic, files, positions=None):
    """Parse Bronze files and return their events with the next Kafka offset of each partition."""
    positions = check_offsets(spark, topic, files, positions or {})
    events = EVENT_COLUMNS[topic](medallion.normalize_cdc(spark, topic, files)).persist()
    invalid = events.where(F.col("error_reason").isNotNull()).select("row_key", "offset", "error_reason").take(1)
    if invalid:
        raise ValueError(f"Invalid Bronze event in {topic}: {invalid[0]}")
    return events, positions


def check_offsets(spark, topic, files, positions):
    offsets = spark.read.parquet(*files).select(
        F.regexp_extract(F.input_file_name(), r"/partition=(\d+)/", 1).alias("partition"),
        F.col("offset").cast("long").alias("offset"),
    )
    following = dict(positions)
    for row in offsets.groupBy("partition").agg(F.min("offset").alias("first"), F.max("offset").alias("last"),
                                                F.count_distinct("offset").alias("records")).collect():
        expected = positions.get(row.partition, row.first)
        if row.last - row.first + 1 != row.records or row.first > expected:
            raise ValueError(f"Missing Kafka offsets in Bronze {topic}: {row}, expected to continue at {expected}")
        following[row.partition] = max(row.last + 1, expected)
    return following


def after(field):
    return F.get_json_object("raw_value", f"$.payload.after.{field}")


def after_date(field):
    # Debezium encodes DATE as epoch days; an ISO date is accepted as well.
    value = after(field)
    return F.when(value.rlike(r"^-?\d+$"), F.date_from_unix_date(value.try_cast("int"))).otherwise(value.try_cast("date"))


def after_cost(field):
    # DECIMAL(13,2) arrives as a base64 big-endian unscaled integer, or as text with a decimal point.
    value = after(field)
    unscaled = F.conv(F.hex(F.unbase64(F.when(~value.contains("."), value))), 16, 10).try_cast("decimal(15,0)")
    return (F.when(value.contains("."), value.try_cast("decimal(13,2)"))
            .otherwise((unscaled / F.lit(100)).cast("decimal(13,2)")))


def stock_events(events):
    return events.select(*VERSION, "warehouse_id", "product_id", "lot_id", "quantity")


def lot_events(events):
    return events.select(
        *VERSION, "lot_id", "product_id", "lot_code", after("supplier_lot_code").alias("supplier_lot_code"),
        after("source_receipt_id").alias("source_receipt_id"), after_date("received_on").alias("received_on"),
        after_date("manufactured_on").alias("manufactured_on"), "expires_on", "date_status",
        after_cost("receipt_unit_cost").alias("receipt_unit_cost"),
    )


def movement_events(events):
    # Newer LOT rows carry their own warehouse, reason and time. DATETIME(6) arrives as epoch microseconds in UTC.
    return events.select(
        *VERSION, "movement_id", "product_id", "lot_id", "quantity", after("warehouse_id").alias("lot_warehouse_id"),
        after("reason").alias("lot_reason"), after("order_id").try_cast("long").alias("lot_order_id"),
        after("transfer_id").alias("lot_transfer_id"),
        F.timestamp_micros(after("occurred_at").try_cast("long")).alias("lot_occurred_at"),
    )


EVENT_COLUMNS = {STOCK_TOPIC: stock_events, LOT_TOPIC: lot_events, MOVEMENT_TOPIC: movement_events}


def active_rows(states):
    return states.where("op != 'd'").drop(*VERSION)


def previous_state(lake, root, day):
    """Return the newest completed state before the day, so repeating a day also picks up late files."""
    filesystem, path = lake.location(root)
    if not filesystem.exists(path):
        return None
    names = [item.getPath().getName() for item in filesystem.listStatus(path)]
    for name in sorted((name for name in names if name.startswith("date=") and name < f"date={day}"), reverse=True):
        manifest = f"{root}/{name}/manifest.json"
        if filesystem.exists(lake.location(manifest)[1]):
            return lake.read_manifest(manifest)
    return None


def advance_state(spark, bronze, root, day):
    """Apply only new Bronze files to the previous state. Files are read in full only when no state exists.

    Events after the close stay in pending and are applied by a later day.
    """
    lake = medallion.Lake(spark)
    previous = previous_state(lake, root, day)
    known = previous["files"] if previous else {}
    selected, signatures = medallion.discover(lake, bronze, {"batches": [{"files": known}]})
    folder = f"{root}/date={day}"
    filesystem, manifest = lake.location(f"{folder}/manifest.json")
    if filesystem.exists(manifest) and not filesystem.delete(manifest, False):
        raise OSError(f"Cannot clear the previous state of {day}")
    positions, states = {}, {}
    for topic, files in selected.items():
        # Movements are selected by business time, because a backfill can deliver them after the close.
        cutoff = None if topic == MOVEMENT_TOPIC else int(business_window(day)[1].timestamp() * 1000)
        positions[topic] = previous["positions"][topic] if previous else {}
        parts, fresh = [], None
        if previous:
            parts += [spark.read.parquet(f"{previous['folder']}/{topic}/{part}") for part in ("latest", "pending")]
        if files:
            fresh, positions[topic] = read_files(spark, topic, files, positions[topic])
            parts.append(fresh.where("op != 't'"))
        events = parts[0]
        for part in parts[1:]:
            events = events.unionByName(part)
        medallion.latest_cdc_rows(events, cutoff).write.mode("overwrite").parquet(f"{folder}/{topic}/latest")
        pending = events.where(F.lit(False) if cutoff is None else F.col("event_ms") >= cutoff)
        pending.write.mode("overwrite").parquet(f"{folder}/{topic}/pending")
        if fresh is not None:
            fresh.unpersist()
        states[topic] = spark.read.parquet(f"{folder}/{topic}/latest")
    return states, {
        "date": str(day), "previous": previous["date"] if previous else None, "folder": folder,
        "new_files": len(signatures), "files": {**known, **signatures}, "positions": positions,
    }


def join_lots(stock, lots, day):
    issue = (F.when(F.col("manufactured_on") > F.col("expires_on"), "manufactured_after_expiry")
             .when(F.col("received_on") > F.lit(day), "received_after_snapshot")
             .when((F.col("date_status") != "UNKNOWN") & F.col("received_on").isNull(), "missing_received_on"))
    return stock.join(lots, ["lot_id", "product_id"], "left").withColumn("quality_issue", issue)


def lot_inventory_daily(stock, day):
    # GENERATED dates are simulated. They are calculated, and date_status stays on every row to mark them.
    usable = F.col("date_status").isin("GENERATED", "VERIFIED") & F.col("quality_issue").isNull()
    return stock.select(
        F.lit(day).alias("as_of_date"), "warehouse_id", "product_id", "lot_id", "lot_code", "quantity",
        "received_on", "expires_on", "date_status", "quality_issue",
        F.when(usable, F.datediff(F.lit(day), "received_on")).alias("days_in_stock"),
        F.when(usable, F.datediff("expires_on", F.lit(day))).alias("days_until_expiry"),
        "receipt_unit_cost",
        (F.col("quantity") * F.col("receipt_unit_cost")).cast("decimal(28,2)").alias("inventory_cost"),
    )


def inventory_aging_summary(daily):
    age = F.col("days_in_stock")
    bucket = (F.when(F.col("quality_issue").isNotNull(), "invalid")
              .when(age.isNull(), "unverified")
              .when(F.col("days_until_expiry") < 0, "expired")
              .when(age < 30, "under_30").when(age < 60, "30_to_59").when(age < 90, "60_to_89")
              .otherwise("90_plus"))
    # Cost covers only LOTs that have a unit cost; uncosted_quantity shows how much is left out.
    return (daily.where("quantity > 0").withColumn("aging_bucket", bucket)
            .groupBy("as_of_date", "warehouse_id", "product_id", "date_status", "aging_bucket")
            .agg(F.sum("quantity").alias("quantity"),
                 F.sum("inventory_cost").cast("decimal(28,2)").alias("inventory_cost"),
                 F.sum(F.when(F.col("receipt_unit_cost").isNull(), F.col("quantity")).otherwise(0))
                 .alias("uncosted_quantity")))


def expiry_risk_current(daily):
    return daily.where((F.col("quantity") > 0) & F.col("days_until_expiry").between(0, EXPIRY_RISK_DAYS)).select(
        "as_of_date", "warehouse_id", "product_id", "lot_id", "lot_code", "quantity", "expires_on",
        "days_until_expiry", "date_status", "inventory_cost",
    )


def movements_until(lots, headers, day):
    """Join LOT quantities to the ledger rows that explain them."""
    end = business_window(day)[1]
    ledger = headers.select("movement_id", "product_id", F.col("quantity").alias("ledger_quantity"),
                            "warehouse_id", "reason", "order_id", "transfer_id", "occurred_at")
    joined = lots.join(ledger, ["movement_id", "product_id"], "left").select(
        "movement_id", "product_id", "lot_id", "quantity", "ledger_quantity",
        *(F.coalesce(name, f"lot_{name}").alias(name)
          for name in ("warehouse_id", "reason", "order_id", "transfer_id", "occurred_at")),
    )
    unmatched = joined.where("reason IS NULL OR warehouse_id IS NULL OR occurred_at IS NULL").take(1)
    if unmatched:
        raise ValueError(f"LOT movement has no ledger information: {unmatched[0]}")
    joined = joined.where(F.col("occurred_at") < F.lit(end))
    mismatch = (joined.where("ledger_quantity IS NOT NULL").groupBy("movement_id", "product_id", "ledger_quantity")
                .agg(F.sum("quantity").alias("lot_quantity")).where("lot_quantity != ledger_quantity").take(1))
    if mismatch:
        raise ValueError(f"LOT movements do not match the MariaDB ledger: {mismatch[0]}")
    return joined.drop("ledger_quantity")


def product_sales(spark, day):
    """Sold order lines up to the close. A completed cancellation is not a sale; a return keeps its sale date.

    stock_movements starts in December 2026, so the order tables are the only source with a full sales history.
    """
    end = business_window(day)[1].strftime("%Y-%m-%d %H:%M:%S")
    frame = medallion.jdbc_reference(spark, f"""
        SELECT i.order_id, i.product_id, i.quantity, o.created_at AS sold_at
        FROM order_items i JOIN orders o ON o.order_id = i.order_id
        WHERE o.created_at < '{end}' AND NOT EXISTS (
            SELECT 1 FROM order_claims c WHERE c.order_id = i.order_id AND c.claim_type = '취소'
              AND c.status = '완료' AND COALESCE(c.processed_at, c.created_at) < '{end}')
    """)
    return frame.withColumns({name: F.col(name).cast("long") for name in ("order_id", "product_id", "quantity")})


def unsold_products(stock, sales, history_from, day):
    """Flag products on hand without a sale in 30, 60 or 90 days. A flag is null when the history is too short."""
    on_hand = stock.groupBy("product_id").agg(F.sum("quantity").alias("on_hand_quantity")).where("on_hand_quantity > 0")
    last = sales.groupBy("product_id").agg(
        F.to_date(F.from_utc_timestamp(F.max("sold_at"), "Asia/Seoul")).alias("last_sold_on"))
    rows = on_hand.join(last, "product_id", "left").select(
        F.lit(day).alias("as_of_date"), "product_id", "on_hand_quantity", "last_sold_on",
        F.datediff(F.lit(day), "last_sold_on").alias("days_since_last_sale"),
        F.lit(history_from).cast("date").alias("sales_history_from"),
    )
    for period in UNSOLD_PERIODS:
        covered = history_from is not None and history_from <= day - timedelta(days=period - 1)
        rows = rows.withColumn(f"unsold_{period}d", F.when(F.col("days_since_last_sale") < period, False)
                               .when(F.col("last_sold_on").isNotNull() | F.lit(covered), True))
    return rows.where(" OR ".join(f"unsold_{period}d IS NOT FALSE" for period in UNSOLD_PERIODS))


def ledger_headers(spark):
    frame = medallion.jdbc_reference(spark, """
        SELECT movement_id, product_id, warehouse_id, reason, order_id, transfer_id, quantity,
               created_at AS occurred_at
        FROM stock_movements m
        WHERE EXISTS (SELECT 1 FROM stock_lot_movements l WHERE l.movement_id = m.movement_id)
    """)
    return frame.withColumns({name: F.col(name).cast("long") for name in ("movement_id", "product_id", "order_id")})


def compare(bronze_rows, source, keys, settled):
    """Compare every row and value. settled selects source rows that Bronze must already contain."""
    values = [name for name in bronze_rows.columns if name not in keys]
    left = bronze_rows.select(*keys, F.struct(*values).alias("bronze"))
    right = source.select(*keys, F.struct(*(F.col(name).cast(bronze_rows.schema[name].dataType).alias(name)
                                            for name in values)).alias("mariadb"), settled.alias("settled"))
    rows = (left.join(right, keys, "full")
            .withColumn("problem", F.when(F.col("mariadb").isNull(), "only_in_bronze")
                        .when(~F.col("settled"), "changed_later")
                        .when(F.col("bronze").isNull(), "only_in_mariadb")
                        .when(~F.col("bronze").eqNullSafe(F.col("mariadb")), "different_value")
                        .otherwise("matched"))).persist()
    try:
        counts = {row.problem: row["count"] for row in rows.groupBy("problem").count().collect()}
        # Rows changed after the cutoff cannot be compared, so they are counted but are not errors.
        samples = [str(row) for row in rows.where("problem NOT IN ('matched', 'changed_later')").take(3)]
    finally:
        rows.unpersist()
    return {"counts": counts, "samples": samples}


def source_rows(spark, table, columns, changed_at, since=None):
    condition = f" WHERE {changed_at} >= '{since.strftime('%Y-%m-%d %H:%M:%S')}'" if since else ""
    frame = medallion.jdbc_reference(spark, f"SELECT {columns}, {changed_at} AS changed_at FROM {table}{condition}")
    return frame.withColumns({name: F.col(name).cast("long") for name in ("product_id", "lot_id", "movement_id")
                              if name in frame.columns})


def compare_stock(spark, rows, end, since=None):
    """Compare stock with MariaDB. With since, only rows changed after that time are compared."""
    source = source_rows(spark, "warehouse_lot_stock", "warehouse_id, product_id, lot_id, quantity", "updated_at", since)
    keys = ["warehouse_id", "product_id", "lot_id"]
    rows = rows.select(*keys, "quantity")
    if since is not None:
        rows = rows.join(source, keys, "left_semi")
    return compare(rows, source, keys, F.col("changed_at") < F.lit(end))


def check(spark, bronze, through):
    """Compare the three LOT tables with MariaDB as of the verified time. Nothing is written."""
    cutoff = int(through.timestamp() * 1000)
    def latest(topic):
        files = sorted(medallion.Lake(spark).files(f"{bronze}/topic={topic}"))
        if not files:
            raise ValueError(f"No Bronze Parquet for {topic}")
        return active_rows(medallion.latest_cdc_rows(read_files(spark, topic, files)[0], cutoff))

    lots = latest(LOT_TOPIC)
    moves = latest(MOVEMENT_TOPIC).select("movement_id", "lot_id", "product_id", "quantity")
    # LOT movements are never updated. Those outside stock_movements have no creation time in that table.
    source_moves = source_rows(
        spark, "stock_lot_movements l LEFT JOIN stock_movements m ON m.movement_id = l.movement_id",
        "l.movement_id, l.lot_id, l.product_id, l.quantity", "m.created_at")
    return {
        "inventory_lots": compare(lots, source_rows(spark, "inventory_lots", ", ".join(lots.columns), "created_at"),
                                  ["lot_id"], F.col("changed_at") < F.lit(through)),
        "warehouse_lot_stock": compare_stock(spark, latest(STOCK_TOPIC), through),
        "stock_lot_movements": compare(moves, source_moves, ["movement_id", "lot_id"],
                                       F.coalesce(F.col("changed_at") < F.lit(through), F.lit(False))),
    }


def problems(result):
    return {name: count for name, count in result["counts"].items() if name not in ("matched", "changed_later")}


def run(spark, bronze, output, day):
    start, _ = business_window(day)
    root = f"{output}/silver/logistics/_lot_aging_state"
    states, state = advance_state(spark, bronze, root, day)
    stock = join_lots(active_rows(states[STOCK_TOPIC]), active_rows(states[LOT_TOPIC]), day).persist()
    headers = ledger_headers(spark).persist()
    sales = product_sales(spark, day).persist()
    try:
        orphan = stock.where("lot_code IS NULL").select("warehouse_id", "product_id", "lot_id").take(1)
        if orphan or not stock.take(1):
            raise ValueError(f"Incomplete Bronze baseline for {day}: {orphan[0] if orphan else 'no stock rows'}")
        # Earlier rows were compared when the previous state was built.
        since = business_window(date.fromisoformat(state["previous"]))[1] if state["previous"] else None
        source = compare_stock(spark, stock, business_window(day)[1], since)
        # A row deleted after the close is only in Bronze, so that case is reported but does not stop the batch.
        if set(problems(source)) - {"only_in_bronze"}:
            raise ValueError(f"Bronze stock differs from MariaDB: {source}")
        movements = movements_until(active_rows(states[MOVEMENT_TOPIC]), headers, day)
        first = sales.agg(F.min("sold_at")).first()[0]
        history_from = first.replace(tzinfo=timezone.utc).astimezone(SEOUL).date() if first else None
        daily = lot_inventory_daily(stock, day)
        datasets = {
            "silver/logistics/lot_stock_daily": medallion.rename_columns(stock, STOCK_COLUMNS),
            "silver/logistics/lot_movement": medallion.rename_columns(
                movements.where(F.col("occurred_at") >= F.lit(start)), MOVEMENT_COLUMNS),
            "silver/logistics/product_sales": medallion.rename_columns(sales, SALES_COLUMNS),
            "gold/logistics/lot_inventory_daily": daily,
            "gold/logistics/inventory_aging_summary": inventory_aging_summary(daily),
            "gold/logistics/expiry_risk_current": expiry_risk_current(daily),
            "gold/logistics/unsold_products_daily": unsold_products(stock, sales, history_from, day),
        }
        filesystem, marker = medallion.Lake(spark).location(f"{output}/gold/logistics/_lot_aging_batches/{day}.complete")
        if filesystem.exists(marker) and not filesystem.delete(marker, False):
            raise OSError(f"Cannot clear the previous completion marker for {day}")
        for name, rows in datasets.items():
            rows.write.mode("overwrite").parquet(f"{output}/{name}/date={day}")
        report = {**summarize(spark, output, day), "source_comparison": source["counts"],
                  "previous_state": state["previous"], "new_bronze_files": state["new_files"]}
        # The state becomes usable for the next day only after every check has passed.
        medallion.Lake(spark).commit(f"{state['folder']}/manifest.json", state)
        filesystem.create(marker, True).close()
        return report
    finally:
        sales.unpersist()
        headers.unpersist()
        stock.unpersist()


def summarize(spark, output, day):
    """Read the written files back and require the same total quantity in Silver and Gold."""
    def saved(name):
        return spark.read.parquet(f"{output}/{name}/date={day}")

    silver = saved("silver/logistics/lot_stock_daily").agg(F.sum("INVT_CNT")).first()[0]
    daily = saved("gold/logistics/lot_inventory_daily").agg(F.sum("quantity")).first()[0]
    buckets = {f"{row.date_status}/{row.aging_bucket}": row.total for row in
               saved("gold/logistics/inventory_aging_summary").groupBy("date_status", "aging_bucket")
               .agg(F.sum("quantity").alias("total")).collect()}
    if not silver == daily == sum(buckets.values()):
        raise ValueError(f"Silver and Gold totals differ: {silver}, {daily}, {sum(buckets.values())}")
    unsold = saved("gold/logistics/unsold_products_daily").agg(
        *(F.count_if(f"unsold_{period}d").alias(f"unsold_{period}d") for period in UNSOLD_PERIODS)).first().asDict()
    return {"date": str(day), "total_quantity": silver, "aging_quantity": buckets,
            "expiry_risk_lots": saved("gold/logistics/expiry_risk_current").count(), "unsold_products": unsold,
            "sales_lines": saved("silver/logistics/product_sales").count(),
            "lot_movements": saved("silver/logistics/lot_movement").count()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat,
                        help="closed Korean business day; defaults to the last day covered by verified Bronze")
    parser.add_argument("--check", action="store_true",
                        help="only compare Bronze with MariaDB up to the verified time; writes nothing")
    args = parser.parse_args()
    try:
        baseline = date.fromisoformat(os.environ["LOT_BASELINE_DATE"])
        through = medallion.utc(os.environ["LOT_BRONZE_VERIFIED_THROUGH"])
    except (KeyError, ValueError) as exc:
        parser.error(f"Check LOT_BASELINE_DATE and LOT_BRONZE_VERIFIED_THROUGH: {exc}")
    day = args.date or through.astimezone(SEOUL).date() - timedelta(days=1)
    if through > datetime.now(timezone.utc):
        parser.error("LOT_BRONZE_VERIFIED_THROUGH must not be in the future")
    if not args.check and (day < baseline or business_window(day)[1] > through):
        parser.error(f"{day} is outside the verified range: it must start at {baseline} or later "
                     f"and close by {through.astimezone(SEOUL).isoformat()}")

    bronze = os.environ["LOT_BRONZE_PATH"].rstrip("/")
    output = os.environ["LOT_OUTPUT_PATH"].rstrip("/")
    spark = (SparkSession.builder.appName("OMNI LOT aging daily")
             .config("spark.sql.session.timeZone", "UTC")
             .config("spark.sql.parquet.outputTimestampType", "TIMESTAMP_MICROS").getOrCreate())
    try:
        if bronze.startswith("s3a://") or output.startswith("s3a://"):
            medallion.configure_s3(spark)
        if args.check:
            result = check(spark, bronze, through)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            if any(problems(table) for table in result.values()):
                raise SystemExit("Bronze and MariaDB differ")
            return
        print(json.dumps(run(spark, bronze, output, day), ensure_ascii=False))
    finally:
        spark.stop()


if __name__ == "__main__":
    main()
