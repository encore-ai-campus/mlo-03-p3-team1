# 문의 조회와 답변 등록·수정 API를 검증합니다.
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from app.api.admin.inquiries import get_inquiry_service
from app.core.config import get_settings
from app.main import app
from app.repositories import inquiry_repository as repository
from app.services.admin.inquiry_service import AdminInquiryService

BASE_URL = "/api/v1/admin/inquiries"
TOKEN = "test-admin-token"
HEADERS = {"X-Admin-Token": TOKEN}

ROW = {
    "inquiry_id": 4, "created_at": datetime(2026, 12, 21, 10), "user_id": 3, "email": "a@example.com",
    "category": "배송", "title": "언제 오나요", "body": "배송 문의드려요", "answer": None,
    "product_id": None, "product_name": None,
}


@pytest.fixture
def admin_env(monkeypatch, fake_engine):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    get_settings.cache_clear()
    app.dependency_overrides[get_inquiry_service] = lambda: AdminInquiryService(fake_engine)
    yield
    get_settings.cache_clear()


def test_requires_admin_token(client, admin_env):
    assert client.get(BASE_URL).status_code == 401
    response = client.post(f"{BASE_URL}/4/answer", headers={"X-Admin-Token": "wrong"}, json={"answer": "답변"})
    assert response.status_code == 401


def test_list_inquiries_passes_filter(client, admin_env, monkeypatch):
    received = {}
    monkeypatch.setattr(repository, "find_inquiries", lambda conn, **kw: received.update(kw) or [ROW])
    response = client.get(BASE_URL, params={"answered": "false", "limit": 20}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["data"][0]["title"] == "언제 오나요"
    assert received == {"answered": False, "limit": 20, "offset": 0}
    client.get(BASE_URL, headers=HEADERS)
    assert received["answered"] is None


def test_answer_saves_trimmed_text_with_expected_previous(client, admin_env, monkeypatch):
    calls = []
    monkeypatch.setattr(repository, "save_answer", lambda conn, iid, answer, expected: calls.append((iid, answer, expected)) or 1)
    response = client.post(f"{BASE_URL}/4/answer", headers=HEADERS, json={"answer": "  내일 도착합니다.  "})
    assert response.status_code == 200
    assert response.json()["data"] == {"inquiry_id": 4, "answer": "내일 도착합니다."}
    client.post(f"{BASE_URL}/4/answer", headers=HEADERS, json={"answer": "수정", "expected_answer": "내일 도착합니다."})
    assert calls == [(4, "내일 도착합니다.", None), (4, "수정", "내일 도착합니다.")]


@pytest.mark.parametrize("exists, status, code", [(False, 404, "INQUIRY_NOT_FOUND"), (True, 409, "ANSWER_CHANGED")])
def test_answer_rejects_missing_or_changed(client, admin_env, monkeypatch, exists, status, code):
    monkeypatch.setattr(repository, "save_answer", lambda conn, iid, answer, expected: 0)
    monkeypatch.setattr(repository, "inquiry_exists", lambda conn, iid: exists)
    response = client.post(f"{BASE_URL}/4/answer", headers=HEADERS, json={"answer": "답변"})
    assert response.status_code == status
    assert response.json()["error"]["code"] == code


@pytest.mark.parametrize("body", [{"answer": "   "}, {"answer": "가" * 2001}, {}])
def test_answer_validates_text(client, admin_env, body):
    assert client.post(f"{BASE_URL}/4/answer", headers=HEADERS, json=body).status_code == 422


def test_save_answer_sql_compares_previous_answer_null_safely():
    db = MagicMock()
    repository.save_answer(db, 4, "답변", None)
    sql, params = str(db.execute.call_args.args[0]), db.execute.call_args.args[1]
    assert "answer <=> :expected" in sql
    assert params == {"iid": 4, "answer": "답변", "expected": None}


@pytest.mark.parametrize("answered, condition", [(True, "WHERE q.answer IS NOT NULL"), (False, "WHERE q.answer IS NULL"), (None, None)])
def test_find_inquiries_filter_sql(answered, condition):
    db = MagicMock()
    repository.find_inquiries(db, answered=answered)
    sql = str(db.execute.call_args.args[0])
    if condition:
        assert condition in sql
    else:
        assert "WHERE" not in sql
    # 답변 대기 문의를 먼저 보여 준다.
    assert "ORDER BY q.answer IS NOT NULL, q.inquiry_id DESC" in sql
