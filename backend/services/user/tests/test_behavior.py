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


@pytest.fixture(autouse=True)
def acknowledged_broker(monkeypatch):
    def publish(events):
        return [{"event_id": str(e.event_id), "topic": "event_shop_customer_behavior_sim" if e.data_source == "simulation" else "event_shop_customer_behavior",
                 "key": str(e.session_id), "partition": 0, "offset": index} for index, e in enumerate(events)]
    monkeypatch.setattr(behavior, "publish_events", publish)


def event(**changes):
    return {"event_id": str(uuid4()), "event_time": datetime.now(timezone.utc).isoformat(),
            "anonymous_id": str(uuid4()), "session_id": str(uuid4()), "event_type": "PRODUCT_VIEWED",
            "entry_source": "direct", "product_id": 1, **changes}


@pytest.mark.parametrize("app", [user_app, combined_app])
def test_anonymous_collection_returns_acknowledged_metadata(app, capsys):
    payload = event()
    response = TestClient(app).post(PATH, json={"events": [payload, payload]}, headers=HEADERS)
    assert response.status_code == 202
    data = response.json()["data"]
    assert data["accepted_event_ids"] == [payload["event_id"]]
    assert data["stage"] == "kafka" and data["kafka_published"] is True
    assert data["records"][0]["key"] == payload["session_id"]
    record = json.loads(capsys.readouterr().out)
    assert record["event"]["event_id"] == payload["event_id"]
    assert record["kind"] == "customer_behavior"
    assert "lot_id" not in record["event"]


@pytest.mark.parametrize("changes", [
    {"email": "private@example.test"}, {"lot_id": 2}, {"scenario_id": "heatwave"},
    {"query": "private text"}, {"event_time": "2026-01-01T00:00:00"}, {"product_id": -1},
    {"data_source": "simulation"}, {"banner_id": "heatwave_care", "banner_name": "wrong"},
    {"banner_id": "sns_beauty", "banner_name": "설날"}, {"banner_name": "설날"},
    {"region_id": 1},
    {"region_id": 1, "region_source": "generated", "region_is_generated": False},
    {"region_id": 1, "region_source": "generated", "region_is_generated": True},
])
def test_invalid_or_private_fields_are_rejected_without_echo_or_log(changes, capsys):
    response = TestClient(user_app).post(PATH, json={"events": [event(**changes)]}, headers=HEADERS)
    assert response.status_code == 422
    assert "private" not in response.text
    assert not capsys.readouterr().out


@pytest.mark.parametrize(("banner_id", "banner_name"), [
    ("holiday_gifts", "설날"), ("holiday_gifts", "명절 선물 고르기"),
    ("sns_beauty", "SNS 뷰티 아이템"), ("moisture_care", "깊은 수분감"), ("lip_makeup", "맑은 립 컬러"),
])
def test_banner_identity_and_organic_category(capsys, banner_id, banner_name):
    base = event()
    base.pop("product_id")
    records = [
        {**base, "event_type": "BANNER_CLICKED", "entry_source": "banner",
         "banner_id": banner_id, "banner_name": banner_name},
        {**base, "event_id": str(uuid4()), "event_type": "CATEGORY_VIEWED", "entry_source": "category",
         "category_id": 101, "result_count": 10},
    ]
    response = TestClient(user_app).post(PATH, json={"events": records}, headers=HEADERS)
    assert response.status_code == 202
    logs = [json.loads(line)["event"] for line in capsys.readouterr().out.splitlines()]
    assert (logs[0]["banner_id"], logs[0]["banner_name"]) == (banner_id, banner_name)
    assert "banner_id" not in logs[1]


def test_diagnostic_log_failure_does_not_revoke_broker_ack(monkeypatch):
    def unavailable(events):
        raise OSError("disk unavailable")
    monkeypatch.setattr(behavior, "write_events", unavailable)
    response = TestClient(user_app).post(PATH, json={"events": [event()]}, headers=HEADERS)
    assert response.status_code == 202
    assert response.json()["data"]["kafka_published"] is True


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
