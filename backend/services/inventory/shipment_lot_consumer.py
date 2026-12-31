"""Consume completed shipment transitions and commit offsets after DB work."""

import json
from dataclasses import dataclass


TOPIC = "cdc_logistics_shipment"


@dataclass(frozen=True)
class CompletedShipment:
    shipment_id: int
    order_id: int
    warehouse_id: str


def completed_shipment(value):
    if value is None:
        return None
    payload = json.loads(value)["payload"]
    if payload["op"] != "u":
        return None
    before, after = payload["before"], payload["after"]
    if before["status"] != "PACKED" or after["status"] != "SHIPPED":
        return None
    shipment = CompletedShipment(after["shipment_id"], after["order_id"], after["warehouse_id"])
    if (
        type(shipment.shipment_id) is not int or shipment.shipment_id <= 0
        or type(shipment.order_id) is not int or shipment.order_id <= 0
        or not isinstance(shipment.warehouse_id, str) or not shipment.warehouse_id
    ):
        raise ValueError("Invalid identifiers in shipment CDC event")
    return shipment


def process_record(engine, record, finalize):
    """Persist the transition before the caller acknowledges its Kafka offset."""
    shipment = completed_shipment(record.value)
    if shipment is not None:
        with engine.begin() as connection:
            finalize(connection, shipment)


def main():
    import logging
    import os
    import socket

    from dotenv import load_dotenv
    from kafka import KafkaConsumer, TopicPartition
    from kafka.structs import OffsetAndMetadata

    from common.core.config import get_settings
    from common.database.connection import get_engine
    from common.stock.shipment_lots import finalize

    load_dotenv()
    logging.basicConfig(level=logging.INFO)
    logger = logging.getLogger(__name__)
    settings = get_settings()
    if not settings.kafka_bootstrap_servers:
        raise RuntimeError("KAFKA_BOOTSTRAP_SERVERS is required")
    consumer = KafkaConsumer(
        TOPIC, bootstrap_servers=settings.kafka_bootstrap_servers.split(","),
        group_id="shipment_lot_finalization_v1", enable_auto_commit=False,
        auto_offset_reset="earliest", allow_auto_create_topics=False,
        max_poll_records=20,
    )
    try:
        from sqlalchemy import text

        with get_engine().connect() as connection:
            connection.execute(text("SELECT state FROM shipment_lot_reservations LIMIT 1"))
        if TOPIC not in consumer.topics():
            raise RuntimeError(f"Shipment topic is unavailable: {TOPIC}")
        if address := os.getenv("NOTIFY_SOCKET"):
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as notifier:
                notifier.sendto(b"READY=1", "\0" + address[1:] if address.startswith("@") else address)
        for record in consumer:
            try:
                process_record(get_engine(), record, finalize)
                partition = TopicPartition(record.topic, record.partition)
                consumer.commit({partition: OffsetAndMetadata(record.offset + 1, "", -1)})
            except Exception:
                logger.exception("Shipment LOT processing failed at %s[%s] offset %s",
                                 record.topic, record.partition, record.offset)
                raise
    finally:
        consumer.close(autocommit=False)


if __name__ == "__main__":
    main()
