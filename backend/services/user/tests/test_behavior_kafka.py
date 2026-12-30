from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from kafka.errors import KafkaTimeoutError

from services.user.api import behavior
from services.user.main import app
from services.user.schemas.behavior import BehaviorEvent
from services.user.services import behavior_service as service


def event(**changes):
    return BehaviorEvent(event_id=uuid4(), event_time=datetime.now(timezone.utc), anonymous_id=uuid4(),
        session_id=uuid4(), event_type="PRODUCT_VIEWED", entry_source="direct", product_id=522, **changes)


def test_topic_separation_utf8_key_and_ack_metadata(monkeypatch):
    sent = []
    class Producer:
        def send(self, topic, *, key, value):
            sent.append((topic, key, value))
            return SimpleNamespace(get=lambda timeout: SimpleNamespace(topic=topic, partition=2, offset=42))
    monkeypatch.setattr(service, "get_producer", lambda: Producer())
    real = event()
    simulated = event(data_source="simulation", simulation_run_id=uuid4(), region_id=2,
                      region_source="generated", region_is_generated=True)
    records = service.publish_events([real, simulated])
    assert [r[0] for r in sent] == [service.BEHAVIOR_TOPIC, service.SIMULATION_TOPIC]
    assert sent[0][1] == str(real.session_id)
    assert sent[1][2]["region_is_generated"] is True
    assert "received_at" in sent[0][2]
    assert records[0] == {"event_id": str(real.event_id), "topic": service.BEHAVIOR_TOPIC,
                          "key": str(real.session_id), "partition": 2, "offset": 42}


def test_broker_timeout_returns_503_instead_of_success(monkeypatch, capsys):
    class Producer:
        def send(self, *args, **kwargs):
            def timeout(**kwargs):
                raise KafkaTimeoutError()
            return SimpleNamespace(get=timeout)
    monkeypatch.setattr(service, "get_producer", lambda: Producer())
    response = TestClient(app).post("/api/v1/user/auth/behavior", json={"events": [event().model_dump(mode="json")]},
                                    headers={"X-Omni-Request": "1"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "BEHAVIOR_KAFKA_UNAVAILABLE"
    assert "accepted_event_ids" not in response.text
    assert not capsys.readouterr().out


def test_producer_is_idempotent_and_does_not_auto_create_topics(monkeypatch):
    service.get_producer.cache_clear()
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", "broker:9092")
    config = {}
    def build(**kwargs):
        config.update(kwargs)
        return object()
    monkeypatch.setattr(service, "KafkaProducer", build)
    try:
        assert service.get_producer() is service.get_producer()
        assert config["acks"] == "all" and config["enable_idempotence"] is True
        assert config["allow_auto_create_topics"] is False
        assert config["max_in_flight_requests_per_connection"] == 1
        assert config["key_serializer"]("세션") == "세션".encode("utf-8")
    finally:
        service.get_producer.cache_clear()


def test_missing_bootstrap_is_explicit_failure(monkeypatch):
    service.get_producer.cache_clear()
    monkeypatch.delenv("KAFKA_BOOTSTRAP_SERVERS", raising=False)
    with pytest.raises(service.BehaviorUnavailable):
        service.get_producer()
