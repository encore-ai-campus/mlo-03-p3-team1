"""Backfill missing search documents or consume product CDC into the search index."""

import argparse
import json
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from kafka import KafkaConsumer
from kafka.errors import KafkaError
from sqlalchemy.exc import SQLAlchemyError

from common.database.connection import get_engine
from scripts.build_product_search_documents import PRODUCT_IDS
from scripts.index_product_search_documents import index_documents
from services.search.elasticsearch import es_request
from services.search.repositories.product_search_document_repository import read_documents

BATCH_SIZE = 200
PRODUCT_CDC_TOPIC = "cdc_shop_product"


def search_endpoint(send, index):
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]*", index):
        raise ValueError("Set ELASTICSEARCH_PRODUCT_INDEX to one search index or alias.")
    endpoint = f"/{index}"
    indexes = send("GET", f"{endpoint}/_mapping")
    if len(indexes) != 1:
        raise ValueError(f"Search target {index} must resolve to a single index.")
    properties = next(iter(indexes.values()))["mappings"].get("properties", {})
    if not {"product_id", "product_name", "search_name", "search_all", "category_ids", "source_review_count"} <= properties.keys():
        raise ValueError(f"Search target {index} does not have the product search mapping.")
    return endpoint


def missing_ids(send, endpoint, product_ids):
    ids = [str(product_id) for product_id in product_ids]
    rows = send("POST", f"{endpoint}/_mget?_source=false", {"ids": ids})["docs"]
    if [row["_id"] for row in rows] != ids or any("found" not in row or "error" in row for row in rows):
        raise ValueError("Elasticsearch returned incomplete _mget results.")
    return [int(row["_id"]) for row in rows if not row["found"]]


def write_documents(send, endpoint, action, documents):
    ndjson = []
    for document in documents:
        ndjson.append({action: {"_id": str(document["product_id"])}})
        if action != "delete":
            ndjson.append(document)
    body = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in ndjson).encode("utf-8")
    items = send("POST", f"{endpoint}/_bulk", body)["items"]
    if len(items) != len(documents):
        raise ValueError("Elasticsearch returned incomplete Bulk results.")
    written = 0
    failures = []
    for document, item in zip(documents, items):
        result = item.get(action, {})
        status = result.get("status", 0)
        if result.get("_id") != str(document["product_id"]):
            raise ValueError("Elasticsearch returned an unexpected document ID.")
        if 200 <= status < 300:
            written += 1
        elif action == "create" and status == 409 and result.get("error", {}).get("type") == "version_conflict_engine_exception":
            continue
        elif action == "delete" and status == 404 and result.get("result") == "not_found":
            continue
        else:
            failures.append((document["product_id"], status))
    if failures:
        raise ValueError(f"Elasticsearch {action} failed (product_id, HTTP status): {failures[:10]}")
    return written


def backfill(send, endpoint, engine, product_id, apply):
    scanned = missing = written = 0
    sample = []
    after_id = 0
    with engine.connect() as connection:
        connection.exec_driver_sql("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        while True:
            if product_id is None:
                product_ids = connection.execute(PRODUCT_IDS, {
                    "after_id": after_id, "batch_size": BATCH_SIZE,
                }).scalars().all()
                if not product_ids:
                    break
            else:
                product_ids = [document["product_id"] for document in read_documents(connection, [product_id])]
                if not product_ids:
                    raise ValueError(f"Product ID {product_id} does not exist in MariaDB.")
            absent = missing_ids(send, endpoint, product_ids)
            scanned += len(product_ids)
            missing += len(absent)
            sample.extend(absent[:max(0, 20 - len(sample))])
            if absent:
                documents = read_documents(connection, absent)
                if {document["product_id"] for document in documents} != set(absent):
                    raise ValueError("MariaDB search projection is missing one or more selected products.")
                if apply:
                    written += write_documents(send, endpoint, "create", documents)
            if product_id is not None:
                break
            after_id = product_ids[-1]
    return scanned, missing, written, sample


def source_batches(connection):
    after_id = 0
    while True:
        product_ids = connection.execute(PRODUCT_IDS, {
            "after_id": after_id, "batch_size": BATCH_SIZE,
        }).scalars().all()
        if not product_ids:
            return
        yield read_documents(connection, product_ids)
        after_id = product_ids[-1]


def changed_product_id(raw):
    if raw is None:  # Debezium sends a tombstone after a delete event.
        return None
    event = json.loads(raw)
    if not isinstance(event, dict):
        raise ValueError("Expected a Debezium event object.")
    payload = event.get("payload", event)
    if not isinstance(payload, dict) or payload.get("op") not in ("c", "u", "r", "d"):
        raise ValueError("Expected a Debezium create, update, snapshot, or delete event.")
    row = payload.get("before" if payload["op"] == "d" else "after")
    product_id = row.get("product_id") if isinstance(row, dict) else None
    if type(product_id) is not int or product_id < 1:
        raise ValueError("Debezium event is missing a positive product_id.")
    return product_id


def sync_changes(consumer, send, endpoint, engine):
    for message in consumer:
        try:
            product_id = changed_product_id(message.value)
            if product_id is not None:
                with engine.connect() as connection:
                    connection.exec_driver_sql("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
                    documents = read_documents(connection, [product_id])
                if documents:
                    write_documents(send, endpoint, "index", documents)
                else:
                    write_documents(send, endpoint, "delete", [{"product_id": product_id}])
            consumer.commit()
        except (ValueError, SQLAlchemyError, KafkaError) as error:
            raise ValueError(f"{message.topic}[{message.partition}] offset {message.offset}: {error}") from error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--all", action="store_true", help="Check all MariaDB products for missing ES documents")
    mode.add_argument("--product-id", type=int)
    mode.add_argument("--follow", action="store_true", help=f"Continuously sync {PRODUCT_CDC_TOPIC} changes")
    mode.add_argument("--rebuild", action="store_true", help="Build every product into a separate new index")
    parser.add_argument("--apply", action="store_true", help="Write documents to the configured Elasticsearch index")
    args = parser.parse_args()
    if args.product_id is not None and args.product_id < 1:
        parser.error("Use a positive product ID.")
    if args.follow and not args.apply:
        parser.error("--follow requires --apply.")
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    consumer = None
    try:
        engine = get_engine()
        if args.rebuild:
            with engine.connect() as connection:
                connection.exec_driver_sql("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
                batches = source_batches(connection)
                if args.apply:
                    new_index, total = index_documents(es_request(), batches)
                    print(f"New index: {new_index}, products: {total}")
                else:
                    print(f"Rebuild preview: {sum(map(len, batches))} products")
            return
        send = es_request()
        index = os.getenv("ELASTICSEARCH_PRODUCT_INDEX", "").strip()
        endpoint = search_endpoint(send, index)
        if args.follow:
            brokers = [broker.strip() for broker in os.getenv("KAFKA_BOOTSTRAP_SERVERS", "").split(",") if broker.strip()]
            if not brokers:
                raise ValueError("Set KAFKA_BOOTSTRAP_SERVERS.")
            consumer = KafkaConsumer(
                PRODUCT_CDC_TOPIC, bootstrap_servers=brokers, group_id=f"product-search-sync-{index}",
                auto_offset_reset="earliest", enable_auto_commit=False, max_poll_records=1,
            )
            print(f"Syncing {PRODUCT_CDC_TOPIC} to {index}", flush=True)
            sync_changes(consumer, send, endpoint, engine)
        else:
            scanned, missing, written, sample = backfill(send, endpoint, engine, args.product_id, args.apply)
            print(f"{index}: scanned={scanned}, missing={missing}, created={written}, missing_id_sample={sample}")
    except KeyboardInterrupt:
        pass
    except (KafkaError, ValueError, SQLAlchemyError, OSError) as error:
        parser.exit(1, f"{error}\n")
    finally:
        if consumer is not None:
            consumer.close()


if __name__ == "__main__":
    main()
