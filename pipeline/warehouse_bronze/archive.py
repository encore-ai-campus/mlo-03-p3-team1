"""Archive committed Kafka records to MinIO before committing consumer offsets."""

import base64
import json
import logging
import os

import boto3
from confluent_kafka import Consumer, KafkaException

TOPICS = ("cdc_logistics_warehouse_stock", "cdc_logistics_stock_movement")
LOGGER = logging.getLogger(__name__)


def encoded(value):
    return base64.b64encode(value).decode("ascii") if value is not None else None


def archive_record(client, bucket, message):
    topic = message.topic()
    partition = message.partition()
    offset = message.offset()
    timestamp_type, timestamp_ms = message.timestamp()
    key = f"raw_events/topic={topic}/partition={partition}/offset={offset:020d}.json"
    body = {
        "topic": topic,
        "partition": partition,
        "offset": offset,
        "timestamp_type": timestamp_type,
        "timestamp_ms": timestamp_ms,
        "key_base64": encoded(message.key()),
        "value_base64": encoded(message.value()),
        "headers_base64": [[name, encoded(value)] for name, value in message.headers() or []],
    }
    client.put_object(Bucket=bucket, Key=key, Body=json.dumps(body).encode("utf-8"),
                      ContentType="application/json")


def run(consumer, client, bucket):
    consumer.subscribe(list(TOPICS))
    while True:
        message = consumer.poll(1)
        if message is None:
            continue
        if message.error():
            raise KafkaException(message.error())
        archive_record(client, bucket, message)
        committed = consumer.commit(message=message, asynchronous=False)
        for partition in committed:
            if partition.error:
                raise KafkaException(partition.error)


def main():
    logging.basicConfig(level=logging.INFO)
    client = boto3.client("s3", endpoint_url=os.environ["MINIO_ENDPOINT_URL"])
    bucket = os.environ.get("BRONZE_BUCKET", "inventory-bronze")
    client.head_bucket(Bucket=bucket)
    consumer = Consumer({
        "bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"],
        "group.id": os.environ.get("KAFKA_CONSUMER_GROUP", "warehouse_bronze_archive"),
        "enable.auto.commit": False,
        "auto.offset.reset": "earliest",
        "isolation.level": "read_committed",
    })
    try:
        LOGGER.info("Archiving warehouse CDC to %s", bucket)
        run(consumer, client, bucket)
    except KeyboardInterrupt:
        LOGGER.info("Stopping warehouse Bronze consumer")
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
