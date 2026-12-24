"""Backfill MariaDB products through the real add_product Kafka topic.

The existing consumer assigns genuine topic/partition/offset IDs in MongoDB.
No MongoDB collection is created or written directly by this script.
"""

import argparse
import json
import os
import time
from pathlib import Path

from dotenv import load_dotenv
from kafka import KafkaProducer
from pymongo import MongoClient
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from services.product.repositories.catalog_repository import DISCLOSURE_FIELDS

TOPIC = "add_product"
PRODUCT_FIELDS = (
    "product_id", "source", "source_goods_no", "brand_name", "product_name",
    "category_id", "list_price", "sale_price", "image_url", "flags",
)
SQL = text(f"""
    SELECT {', '.join('p.' + field for field in PRODUCT_FIELDS)},
           d.product_id AS disclosure_id,
           {', '.join('d.' + field for field in DISCLOSURE_FIELDS)}
    FROM products p
    LEFT JOIN product_disclosures d ON d.product_id = p.product_id
    ORDER BY p.product_id
""")


def event_value(row):
    row = dict(row)
    disclosure_id = row.pop("disclosure_id")
    disclosure = {field: row.pop(field) for field in DISCLOSURE_FIELDS}
    value = {field: row[field] for field in PRODUCT_FIELDS}
    value["disclosure"] = disclosure if disclosure_id is not None else None
    return value


def latest_events(collection):
    """Return the newest event per product from the existing Kafka message store."""
    latest = {}
    for document in collection.find({"topic": TOPIC, "value.product_id": {"$exists": True}},
                                    {"value": 1, "partition": 1, "offset": 1}):
        value = document.get("value")
        if not isinstance(value, dict):
            continue
        product_id = value.get("product_id")
        if not isinstance(product_id, int):
            continue
        previous = latest.get(product_id)
        if previous is None or (document["partition"], document["offset"]) > previous[0]:
            latest[product_id] = ((document["partition"], document["offset"]), value)
    return {product_id: entry[1] for product_id, entry in latest.items()}


def plans(source_rows, current):
    values = [event_value(row) for row in source_rows]
    changed = [value for value in values if current.get(value["product_id"]) != value]
    return values, changed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Actually publish missing/changed products")
    parser.add_argument("--wait-seconds", type=int, default=180)
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    database_url = URL.create(
        "mysql+pymysql", username=os.environ["DB_USER"], password=os.environ["DB_PASSWORD"],
        host=os.environ["DB_HOST"], port=int(os.getenv("DB_PORT", "3306")),
        database=os.environ["DB_NAME"], query={"charset": "utf8mb4"},
    )
    engine = create_engine(database_url, pool_pre_ping=True)
    mongo = MongoClient(
        os.environ["MONGO_HOST"], int(os.getenv("MONGO_PORT", "27017")),
        username=os.environ["MONGO_USER"], password=os.environ["MONGO_PASSWORD"],
        authSource=os.getenv("MONGO_AUTH_SOURCE", "admin"), serverSelectionTimeoutMS=5000,
    )
    try:
        collection = mongo[os.environ["MONGO_DB"]][os.environ["MONGO_COLLECTION"]]
        mongo.admin.command("ping")
        with engine.connect() as connection:
            source_rows = connection.execute(SQL).mappings().all()
        values, changed = plans(source_rows, latest_events(collection))
        print(f"MariaDB products={len(values)}, publish required={len(changed)}", flush=True)
        if not args.publish:
            print("Dry run only. Pass --publish to send through Kafka.", flush=True)
            return
        if not os.getenv("KAFKA_BOOTSTRAP_SERVERS"):
            raise RuntimeError("KAFKA_BOOTSTRAP_SERVERS is required")
        producer = KafkaProducer(
            bootstrap_servers=os.environ["KAFKA_BOOTSTRAP_SERVERS"].split(","),
            acks="all", max_block_ms=5000, request_timeout_ms=10000, retries=1,
        )
        try:
            for index, value in enumerate(changed, 1):
                producer.send(TOPIC, key=str(value["product_id"]).encode("utf-8"),
                              value=json.dumps(value, ensure_ascii=False).encode("utf-8")).get(timeout=15)
                if index % 200 == 0:
                    print(f"Published {index}/{len(changed)}", flush=True)
        finally:
            producer.flush(timeout=30)
            producer.close()
        deadline = time.monotonic() + args.wait_seconds
        while True:
            current = latest_events(collection)
            missing = [value["product_id"] for value in values if current.get(value["product_id"]) != value]
            if not missing:
                print(f"Verified all {len(values)} products in MongoDB; image_url values match MariaDB", flush=True)
                break
            if time.monotonic() >= deadline:
                raise RuntimeError(f"Consumer did not save {len(missing)} products; first IDs: {missing[:20]}")
            print(f"Waiting for consumer: {len(missing)} products", flush=True)
            time.sleep(5)
    finally:
        mongo.close()
        engine.dispose()


if __name__ == "__main__":
    main()
