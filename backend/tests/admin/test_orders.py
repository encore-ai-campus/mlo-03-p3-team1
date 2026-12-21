# 전체 주문 조회 및 상태 관리 API를 검증합니다.
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from app.api.admin.orders import get_order_service
from app.core.config import get_settings
from app.main import app
from app.repositories import order_repository as repository
from app.services.admin.order_service import AdminOrderService

BASE_URL = "/api/v1/admin/orders"
TOKEN = "test-admin-token"
HEADERS = {"X-Admin-Token": TOKEN}

ORDER_ROW = {
    "order_id": 7, "user_id": 3, "email": "a@example.com", "created_at": datetime(2026, 12, 21, 10),
    "stage": 1, "amount": 33000, "recipient": "홍길동", "item_count": 2, "claim_type": None,
}


@pytest.fixture
def admin_env(monkeypatch, fake_engine):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    monkeypatch.setenv("ORDER_STAGE_INTERVAL_SECONDS", "600")
    get_settings.cache_clear()
    app.dependency_overrides[get_order_service] = lambda: AdminOrderService(fake_engine)
    progressed = []
    monkeypatch.setattr(repository, "progress_by_elapsed_time",
                        lambda conn, interval, user_id=None: progressed.append(interval))
    yield progressed
    get_settings.cache_clear()


def fake_state(monkeypatch, state, advanced=1):
    calls = []
    monkeypatch.setattr(repository, "find_order_state", lambda conn, oid: state)
    monkeypatch.setattr(repository, "advance_one_stage",
                        lambda conn, oid, expected: calls.append((oid, expected)) or advanced)
    return calls


def test_rejects_when_token_not_configured(client, monkeypatch):
    monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
    get_settings.cache_clear()
    try:
        response = client.get(BASE_URL, headers=HEADERS)
    finally:
        get_settings.cache_clear()
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ADMIN_AUTH_DISABLED"


def test_rejects_wrong_or_missing_token(client, admin_env):
    assert client.get(BASE_URL).status_code == 401
    response = client.post(f"{BASE_URL}/7/stage", headers={"X-Admin-Token": "wrong"},
                           json={"expected_stage": 0})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"


def test_list_orders_applies_elapsed_progress_first(client, admin_env, monkeypatch):
    received = {}
    monkeypatch.setattr(repository, "find_orders",
                        lambda conn, **kwargs: received.update(kwargs) or [ORDER_ROW])
    response = client.get(BASE_URL, params={"stage": 1, "limit": 20}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["data"][0]["order_id"] == 7
    assert received == {"stage": 1, "limit": 20, "offset": 0}
    assert admin_env == [600]


def test_advance_stage_moves_one_step(client, admin_env, monkeypatch):
    calls = fake_state(monkeypatch, {"stage": 1, "claimed": 0})
    response = client.post(f"{BASE_URL}/7/stage", headers=HEADERS, json={"expected_stage": 1})
    assert response.status_code == 200
    assert response.json()["data"] == {"order_id": 7, "stage": 2}
    assert calls == [(7, 1)]


@pytest.mark.parametrize("state,expected,code", [
    (None, 0, "ORDER_NOT_FOUND"),
    ({"stage": 0, "claimed": 1}, 0, "ORDER_CLAIMED"),
    ({"stage": 3, "claimed": 0}, 2, "ORDER_COMPLETED"),
    ({"stage": 2, "claimed": 0}, 1, "STAGE_CHANGED"),
])
def test_advance_stage_rejects_invalid_state(client, admin_env, monkeypatch, state, expected, code):
    calls = fake_state(monkeypatch, state)
    response = client.post(f"{BASE_URL}/7/stage", headers=HEADERS, json={"expected_stage": expected})
    assert response.json()["error"]["code"] == code
    assert response.status_code == (404 if code == "ORDER_NOT_FOUND" else 409)
    assert calls == []


def test_advance_stage_conflict_when_update_misses(client, admin_env, monkeypatch):
    fake_state(monkeypatch, {"stage": 1, "claimed": 0}, advanced=0)
    response = client.post(f"{BASE_URL}/7/stage", headers=HEADERS, json={"expected_stage": 1})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "STAGE_CHANGED"


def test_cannot_request_beyond_final_stage(client, admin_env):
    response = client.post(f"{BASE_URL}/7/stage", headers=HEADERS, json={"expected_stage": 3})
    assert response.status_code == 422


def test_elapsed_progress_sql_only_moves_forward_without_claims():
    db = MagicMock()
    repository.progress_by_elapsed_time(db, 600, user_id=3)
    sql, params = str(db.execute.call_args.args[0]), db.execute.call_args.args[1]
    assert "LEAST(3" in sql and "o.stage<LEAST" in sql
    assert "NOT EXISTS (SELECT 1 FROM order_claims" in sql
    assert "o.user_id=:uid" in sql
    assert params == {"interval": 600, "uid": 3}


def test_elapsed_progress_disabled_when_interval_zero():
    db = MagicMock()
    assert repository.progress_by_elapsed_time(db, 0) == 0
    db.execute.assert_not_called()
