"""Request an incremental snapshot through the existing Debezium Kafka signal topic."""

import argparse
import json
import os

from kafka import KafkaProducer

TABLES = ("inventory_lots", "warehouse_lot_stock", "stock_lot_movements")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tables", nargs="+", choices=TABLES)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    prefix, database = os.getenv("LOT_SOURCE_PREFIX", "shop"), os.environ["DB_NAME"]
    signal = {"type": "execute-snapshot", "data": {
        "data-collections": [f"{database}.{table}" for table in dict.fromkeys(args.tables)], "type": "INCREMENTAL"}}
    print(json.dumps(signal), flush=True)
    if not args.apply:
        return
    producer = KafkaProducer(bootstrap_servers=os.environ["LOT_KAFKA_BOOTSTRAP_SERVERS"].split(","),
                             acks="all", request_timeout_ms=10000, max_block_ms=10000)
    try:
        destination = os.environ["LOT_SIGNAL_TOPIC"]
        record = producer.send(destination, key=prefix.encode(), value=json.dumps(signal).encode()).get(timeout=15)
        print(f"Snapshot acknowledged: {record.topic}[{record.partition}] offset {record.offset}")
    finally:
        producer.close(timeout=5)


if __name__ == "__main__":
    main()
