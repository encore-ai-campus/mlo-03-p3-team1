"""Request a Debezium incremental snapshot of the product disclosures table."""

import argparse
import json

from kafka import KafkaProducer


def request_snapshot(bootstrap_servers, topic, source_prefix):
    producer = KafkaProducer(
        bootstrap_servers=bootstrap_servers,
        acks="all",
        request_timeout_ms=10000,
        max_block_ms=10000,
    )
    try:
        signal = {"type": "execute-snapshot", "data": {
            "data-collections": ["umni.product_disclosures"],
            "type": "INCREMENTAL",
        }}
        return producer.send(
            topic,
            key=source_prefix.encode("utf-8"),
            value=json.dumps(signal).encode("utf-8"),
        ).get(timeout=15)
    finally:
        producer.close(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap-servers", required=True)
    parser.add_argument("--signal-topic", default="shop-signal")
    parser.add_argument("--source-prefix", default="shop")
    args = parser.parse_args()
    record = request_snapshot(args.bootstrap_servers.split(","), args.signal_topic, args.source_prefix)
    print(f"Snapshot signal acknowledged: {record.topic}[{record.partition}] offset {record.offset}")


if __name__ == "__main__":
    main()
