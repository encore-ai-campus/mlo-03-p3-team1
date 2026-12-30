import json
from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.main import app as combined_app
from services.user.main import app as user_app
from services.user.api import behavior

PATH = "/api/v1/user/auth/behavior"
HEADERS = {"X-Omni-Request": "1"}


def event(**changes):
    return {"event_id": str(uuid4()), "event_time": datetime.now(timezone.utc).isoformat(),
            "anonymous_id": str(uuid4()), "session_id": str(uuid4()), "event_type": "PRODUCT_VIEWED",
            "entry_source": "direct", "product_id": 1, **changes}


@pytest.mark.parametrize("app", [user_app, combined_app])
def test_anonymous_collection_needs_no_database_and_is_not_kafka_ack(app, capsys):
    payload = event()
    response = TestClient(app).post(PATH, json={"events": [payload, payload]}, headers=HEADERS)
    assert response.status_code == 202
    assert response.json()["data"] == {"accepted_event_ids": [payload["event_id"]],
        "stage": "application_log", "kafka_published": False}
    record = json.loads(capsys.readouterr().out)
    assert record["event"]["event_id"] == payload["event_id"]
    assert record["kind"] == "customer_behavior"
    assert "lot_id" not in record["event"]


@pytest.mark.parametrize("changes", [
    {"email": "private@example.test"}, {"lot_id": 2}, {"scenario_id": "heatwave"},
    {"query": "private text"}, {"event_time": "2026-01-01T00:00:00"}, {"product_id": -1},
    {"data_source": "simulation"}, {"banner_id": "heatwave_care", "banner_name": "wrong"},
    {"region_id": 1},
    {"region_id": 1, "region_source": "generated", "region_is_generated": False},
    {"region_id": 1, "region_source": "generated", "region_is_generated": True},
])
def test_invalid_or_private_fields_are_rejected_without_echo_or_log(changes, capsys):
    response = TestClient(user_app).post(PATH, json={"events": [event(**changes)]}, headers=HEADERS)
    assert response.status_code == 422
    assert "private" not in response.text
    assert not capsys.readouterr().out


def test_banner_identity_and_organic_category(capsys):
    base = event()
    base.pop("product_id")
    records = [
        {**base, "event_type": "BANNER_CLICKED", "entry_source": "banner",
         "banner_id": "moisture_care", "banner_name": "깊은 수분감"},
        {**base, "event_id": str(uuid4()), "event_type": "CATEGORY_VIEWED", "entry_source": "category",
         "category_id": 101, "result_count": 10},
    ]
    response = TestClient(user_app).post(PATH, json={"events": records}, headers=HEADERS)
    assert response.status_code == 202
    logs = [json.loads(line)["event"] for line in capsys.readouterr().out.splitlines()]
    assert logs[0]["banner_name"] == "깊은 수분감"
    assert "banner_id" not in logs[1]


def test_log_failure_is_not_accepted(monkeypatch):
    def unavailable(events):
        raise OSError("disk unavailable")
    monkeypatch.setattr(behavior, "write_events", unavailable)
    response = TestClient(user_app).post(PATH, json={"events": [event()]}, headers=HEADERS)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "BEHAVIOR_LOG_UNAVAILABLE"


def test_request_marker_and_batch_limit():
    client = TestClient(user_app)
    assert client.post(PATH, json={"events": [event()]}).status_code == 400
    assert client.post(PATH, json={"events": []}, headers=HEADERS).status_code == 422
    assert client.post(PATH, json={"events": [event() for _ in range(21)]}, headers=HEADERS).status_code == 422


def test_generated_region_is_allowed_only_when_marked_and_simulated(capsys):
    payload = event(region_id=2, region_source="generated", region_is_generated=True,
                    data_source="simulation", simulation_run_id=str(uuid4()))
    response = TestClient(user_app).post(PATH, json={"events": [payload]}, headers=HEADERS)
    assert response.status_code == 202
    assert json.loads(capsys.readouterr().out)["event"]["region_is_generated"] is True
