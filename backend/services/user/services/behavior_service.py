"""Publish validated actions to the registered topics; never auto-create a topic."""
import json
import os
from datetime import datetime, timezone
from functools import lru_cache

from kafka import KafkaProducer
from kafka.errors import KafkaError

from common.core.exceptions import AppException

BEHAVIOR_TOPIC = "event_shop_customer_behavior"
SIMULATION_TOPIC = "event_shop_customer_behavior_sim"


class BehaviorUnavailable(AppException):
    status_code = 503
    code = "BEHAVIOR_KAFKA_UNAVAILABLE"


@lru_cache(maxsize=1)
def get_producer():
    bootstrap = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "").strip()
    if not bootstrap:
        raise BehaviorUnavailable("고객 행동 수집의 Kafka 연결 설정을 확인해 주세요.")
    return KafkaProducer(
        bootstrap_servers=[server.strip() for server in bootstrap.split(",") if server.strip()],
        client_id="shop_behavior_producer", acks="all", enable_idempotence=True,
        allow_auto_create_topics=False, retries=3, max_in_flight_requests_per_connection=5,
        api_version_auto_timeout_ms=2000, max_block_ms=2000,
        request_timeout_ms=4000, delivery_timeout_ms=10000,
        key_serializer=lambda value: value.encode("utf-8"),
        value_serializer=lambda value: json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
    )


def publish_events(events):
    try:
        producer = get_producer()
        received_at = datetime.now(timezone.utc).isoformat()
        pending = []
        for event in events:
            topic = SIMULATION_TOPIC if event.data_source == "simulation" else BEHAVIOR_TOPIC
            key = str(event.session_id)
            value = {**event.model_dump(mode="json", exclude_none=True), "received_at": received_at}
            pending.append((event, key, producer.send(topic, key=key, value=value)))
        records = []
        for event, key, future in pending:
            metadata = future.get(timeout=5)
            records.append({"event_id": str(event.event_id), "topic": metadata.topic, "key": key,
                            "partition": metadata.partition, "offset": metadata.offset})
        return records
    except (KafkaError, OSError, TimeoutError):
        # Some messages may already be accepted; callers retry with the same event_id.
        raise BehaviorUnavailable("행동 데이터를 전송하지 못했어요. 잠시 후 다시 시도해 주세요.") from None
