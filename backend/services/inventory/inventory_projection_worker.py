"""Maintain the product inventory read model from the warehouse LOT CDC topic."""

import argparse
import json
import logging
import os
import socket
import signal
from collections import defaultdict
from datetime import datetime, timezone
from threading import Event

from dotenv import load_dotenv
from kafka import KafkaConsumer, TopicPartition
from pymongo import ReplaceOne, ReturnDocument
from sqlalchemy import text

from common.core.config import get_settings
from common.database.connection import get_engine

from .repositories import integrated_stock_repository as repository
from .repositories.mongo_inventory_repository import (
    PRODUCT_COLLECTION, STATE_COLLECTION, STATE_ID, WAREHOUSE_COLLECTION, WAREHOUSE_DATABASE, connect_read_model,
)
from .services.integrated_stock_service import stock_document

logger = logging.getLogger(__name__)
TOPIC = "cdc_logistics_warehouse_lot_stock"
BATCH_SIZE = 200


def changed_products(records):
    product_ids = set()
    for record in records:
        if record.value is None:
            continue
        try:
            key = json.loads(record.key)["payload"]
            product_id = key["product_id"]
            if type(product_id) is not int or not 0 < product_id < 2**63:
                raise ValueError("Invalid product ID")
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f"Invalid LOT CDC key at {record.topic}[{record.partition}] offset {record.offset}") from exc
        product_ids.add(product_id)
    return sorted(product_ids)


def resume_offsets(state, beginning, end, rebuild):
    offsets = state.get("offsets", {})
    expected = {str(partition.partition) for partition in end}
    if rebuild or not state.get("baseline_complete") or expected != set(offsets):
        return None
    saved = {partition: offsets[str(partition.partition)] for partition in end}
    if not all(beginning[partition] <= offset <= end[partition] for partition, offset in saved.items()):
        return None
    return saved


def encode_offsets(offsets):
    return {str(partition.partition): offset for partition, offset in offsets.items()}


def check_lock(conn, lock_name):
    owned = conn.scalar(text("SELECT IS_USED_LOCK(:name) = CONNECTION_ID()"), {"name": lock_name})
    if owned != 1:
        raise RuntimeError("The inventory projection worker lost its MariaDB lock")


def refresh_products(conn, collection, warehouse_collection, product_ids, generation, epoch, lock_name):
    with conn.begin():
        check_lock(conn, lock_name)
        as_of = datetime.now(timezone.utc)
        grouped = defaultdict(list)
        for row in repository.product_stocks(conn, product_ids):
            grouped[row["product_id"]].append(row)

    requests = []
    warehouse_requests = []
    for product_id in product_ids:
        rows = grouped[product_id]
        snapshot = stock_document(rows, as_of) if rows else {"deleted": True}
        document = {"_id": product_id, "generation": generation, "writer_epoch": epoch, **snapshot}
        # A worker whose DB session failed must not overwrite a newer worker's snapshot.
        selector = {"_id": product_id, "writer_epoch": {"$lte": epoch}}
        requests.append(ReplaceOne(selector, document, upsert=True))
        brand_name = rows[0].get("brand_name") if rows else None
        warehouse_requests.append(ReplaceOne(selector, {**document, "brand_name": brand_name}, upsert=True))
    collection.bulk_write(requests, ordered=False)
    warehouse_collection.bulk_write(warehouse_requests, ordered=False)


def publish_state(conn, states, epoch, lock_name, **fields):
    with conn.begin():
        check_lock(conn, lock_name)
    result = states.update_one({"_id": STATE_ID, "writer_epoch": epoch},
                               {"$set": {**fields, "heartbeat_at": datetime.now(timezone.utc)}})
    if result.matched_count != 1:
        raise RuntimeError("The inventory projection worker was replaced")


def build_projection(conn, collection, warehouse_collection, generation, epoch, lock_name, stop):
    after = 0
    while not stop.is_set():
        with conn.begin():
            product_ids = repository.next_product_ids(conn, after, BATCH_SIZE)
        if not product_ids:
            return True
        refresh_products(conn, collection, warehouse_collection, product_ids, generation, epoch, lock_name)
        after = product_ids[-1]
    return False


def project(conn, mongo_db, consumer, lock_name, stop, rebuild=False):
    states = mongo_db[STATE_COLLECTION]
    collection = mongo_db[PRODUCT_COLLECTION]
    warehouse_collection = mongo_db.client[WAREHOUSE_DATABASE][WAREHOUSE_COLLECTION]
    warehouse_collection.create_index([("locations.warehouse_id", 1), ("generation", 1)])
    state = states.find_one_and_update({"_id": STATE_ID}, {
        "$inc": {"writer_epoch": 1},
        "$set": {"ready": False},
    }, upsert=True, return_document=ReturnDocument.AFTER)
    epoch = state["writer_epoch"]
    try:
        partition_ids = consumer.partitions_for_topic(TOPIC)
        if not partition_ids:
            raise RuntimeError(f"No partitions found for {TOPIC}")
        partitions = [TopicPartition(TOPIC, number) for number in sorted(partition_ids)]
        beginning = consumer.beginning_offsets(partitions)
        end = consumer.end_offsets(partitions)
        offsets = resume_offsets(state, beginning, end, rebuild or not state.get("warehouse_projection"))
        generation = state.get("generation", 0)
        if offsets is None:
            generation += 1
            # Capture the tail before reading MariaDB. Changes during the baseline are replayed.
            offsets = end
            publish_state(conn, states, epoch, lock_name, generation=generation, baseline_complete=False,
                          offsets=encode_offsets(offsets), ready=False)
            logger.info("Building inventory projection generation %s", generation)
            if not build_projection(conn, collection, warehouse_collection, generation, epoch, lock_name, stop):
                return
        consumer.assign(partitions)
        for partition, offset in offsets.items():
            consumer.seek(partition, offset)

        ready_notified = False
        while not stop.is_set():
            records = consumer.poll(timeout_ms=1000, max_records=BATCH_SIZE)
            product_ids = changed_products(record for batch in records.values() for record in batch)
            if product_ids:
                refresh_products(conn, collection, warehouse_collection, product_ids, generation, epoch, lock_name)
            if consumer.partitions_for_topic(TOPIC) != partition_ids:
                raise RuntimeError(f"The partitions of {TOPIC} changed")
            offsets = {partition: consumer.position(partition) for partition in partitions}
            end = consumer.end_offsets(partitions)
            lag = sum(max(0, end[partition] - offsets[partition]) for partition in partitions)
            # The checkpoint advances only after all the documents in the Kafka batch were written.
            publish_state(conn, states, epoch, lock_name, generation=generation, baseline_complete=True,
                          offsets=encode_offsets(offsets), lag_records=lag, ready=lag == 0, warehouse_projection=True)
            if lag == 0 and not ready_notified:
                if address := os.getenv("NOTIFY_SOCKET"):
                    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notifier:
                        notifier.sendto(b"READY=1", "\0" + address[1:] if address.startswith("@") else address)
                ready_notified = True
    finally:
        states.update_one({"_id": STATE_ID, "writer_epoch": epoch}, {"$set": {"ready": False}})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rebuild", action="store_true", help="Recreate the baseline from MariaDB before consuming")
    args = parser.parse_args()
    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    settings = get_settings()
    if not settings.kafka_bootstrap_servers:
        parser.error("KAFKA_BOOTSTRAP_SERVERS is required")
    stop = Event()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, lambda *_: stop.set())

    mongo_db = connect_read_model(5000)
    lock_name = f"{settings.db_name}:inventory_product_projection"
    try:
        with get_engine().connect() as conn:
            with conn.begin():
                acquired = conn.scalar(text("SELECT GET_LOCK(:name, 0)"), {"name": lock_name})
                if acquired != 1:
                    raise RuntimeError("An inventory projection worker already holds the lock")
            try:
                consumer = KafkaConsumer(
                    bootstrap_servers=settings.kafka_bootstrap_servers.split(","), group_id=None,
                    enable_auto_commit=False, auto_offset_reset="none", allow_auto_create_topics=False,
                    api_version_auto_timeout_ms=5000, metadata_max_age_ms=30000,
                    request_timeout_ms=6000, session_timeout_ms=4000,
                )
                try:
                    project(conn, mongo_db, consumer, lock_name, stop, args.rebuild)
                finally:
                    consumer.close()
            finally:
                with conn.begin():
                    conn.execute(text("SELECT RELEASE_LOCK(:name)"), {"name": lock_name})
    finally:
        mongo_db.client.close()


if __name__ == "__main__":
    main()
