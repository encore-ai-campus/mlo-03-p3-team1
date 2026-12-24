# 문의 조회와 답변 등록·수정 API를 검증합니다.
from datetime import datetime
from unittest.mock import MagicMock

import pytest

from services.product.api.inquiries import get_inquiry_service
from common.core.config import get_settings
from app.main import app
from services.product.repositories import inquiry_repository as repository
from services.product.services.inquiry_service import AdminInquiryService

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
    assert received == {"answered": False, "limit": 20, "offset": 0, "before_id": None}
    client.get(BASE_URL, params={"before_id": 30}, headers=HEADERS)
    assert received["answered"] is None and received["before_id"] == 30
    assert client.get(BASE_URL, params={"before_id": 0}, headers=HEADERS).status_code == 422


def test_get_inquiry_returns_latest_or_404(client, admin_env, monkeypatch):
    monkeypatch.setattr(repository, "find_inquiry", lambda conn, iid: {**ROW, "answer": "최신"} if iid == 4 else None)
    assert client.get(f"{BASE_URL}/4", headers=HEADERS).json()["data"]["answer"] == "최신"
    response = client.get(f"{BASE_URL}/5", headers=HEADERS)
    assert response.status_code == 404 and response.json()["error"]["code"] == "INQUIRY_NOT_FOUND"
    assert client.get(f"{BASE_URL}/4").status_code == 401


def test_answer_saves_trimmed_text_with_expected_previous(client, admin_env, monkeypatch):
    calls = []
    monkeypatch.setattr(repository, "save_answer", lambda conn, iid, answer, expected: calls.append((iid, answer, expected)) or 1)
    monkeypatch.setattr(repository, "find_inquiry", lambda conn, iid: {**ROW, "answered_at": datetime(2026, 12, 21, 11)})
    response = client.post(f"{BASE_URL}/4/answer", headers=HEADERS, json={"answer": "  내일 도착합니다.  "})
    assert response.status_code == 200
    # 저장한 답변 시각을 함께 돌려준다.
    assert response.json()["data"] == {"inquiry_id": 4, "answer": "내일 도착합니다.", "answered_at": "2026-12-21T11:00:00"}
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
    # 대소문자·끝 공백만 바뀐 답변도 다른 값으로 보도록 바이트 단위로 비교한다.
    assert "BINARY answer <=> BINARY :expected" in sql
    # 등록·수정할 때마다 마지막 답변 시각을 남긴다.
    assert "answered_at = CURRENT_TIMESTAMP" in sql
    assert params == {"iid": 4, "answer": "답변", "expected": None}


@pytest.mark.parametrize("answered, before_id, condition", [
    (True, None, "WHERE q.answer IS NOT NULL"),
    (False, None, "WHERE q.answer IS NULL"),
    (False, 30, "WHERE q.answer IS NULL AND q.inquiry_id < :before_id"),
    (None, 30, "WHERE q.inquiry_id < :before_id"),
    (None, None, None),
])
def test_find_inquiries_filter_sql(answered, before_id, condition):
    db = MagicMock()
    repository.find_inquiries(db, answered=answered, before_id=before_id)
    sql, params = str(db.execute.call_args.args[0]), db.execute.call_args.args[1]
    if condition:
        assert condition in sql
    else:
        assert "WHERE" not in sql
    assert params["before_id"] == before_id
    # 답변 여부와 관계없이 문의번호 순서라, 답변해도 다음 페이지 기준이 바뀌지 않는다.
    assert "ORDER BY q.inquiry_id DESC" in sql


def test_admin_inquiries_include_public_flag(client, admin_env, monkeypatch):
    # 담당자가 답변이 상품 상세에 공개되는지 알 수 있도록 공개 여부를 함께 보낸다.
    monkeypatch.setattr(repository, "find_inquiries", lambda conn, **kw: [{**ROW, "is_public": 1}, ROW])
    data = client.get(BASE_URL, headers=HEADERS).json()["data"]
    assert [item["is_public"] for item in data] == [True, False]
    assert "q.is_public" in repository._SELECT
