# 회원 API와 관리자 토큰 검증의 바깥 동작을 고정합니다. 내부 함수를 교체하지 않고 SQL을 기록하는 가짜 DB만 씁니다.
from contextlib import contextmanager

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.main import app
from common.core.config import get_settings
from common.database.dependencies import get_db_engine

PASSWORD = "current password 1234"
PASSWORD_HASH = PasswordHasher().hash(PASSWORD)
OWNER = {"user_id": 5, "revision": 3}


class Row:
    user_id = 5
    password_hash = PASSWORD_HASH


class Result:
    def __init__(self, scalar=None, row=None, rowcount=1):
        self._scalar, self._row, self.rowcount = scalar, row, rowcount

    def scalar(self):
        return self._scalar

    def first(self):
        return self._row

    def one(self):
        return self._row

    def scalars(self):
        return self

    def mappings(self):
        return self

    def all(self):
        return []

    def __iter__(self):
        return iter(())


class Connection:
    # overrides의 키가 SQL에 들어 있으면 그 결과를 돌려주고, 값이 예외면 발생시킨다.
    def __init__(self, overrides):
        self.overrides, self.calls = overrides, []

    def execute(self, statement, params=None):
        sql = " ".join(str(statement).split())
        self.calls.append(sql)
        for part, result in self.overrides.items():
            if part in sql:
                if isinstance(result, Exception):
                    raise result
                return result
        if "SELECT user_id FROM user_sessions" in sql:
            return Result(scalar=5)
        if "password_hash FROM users" in sql:
            return Result(row=Row())
        if "SELECT nickname,preferred_store_id FROM users" in sql:
            return Result(row=("", None))
        return Result()

    def ran(self, part):
        return any(part in sql for sql in self.calls)


class Engine:
    def __init__(self, connection):
        self.connection = connection

    @contextmanager
    def begin(self):
        yield self.connection


def post(path, body=None, overrides=None):
    connection = Connection(overrides or {})
    app.dependency_overrides[get_db_engine] = lambda: Engine(connection)
    try:
        client = TestClient(app, base_url="https://testserver", cookies={"omni_session": "t"})
        response = client.post(f"/api/v1/user/auth/{path}", json=body, headers={"X-Omni-Request": "1"})
    finally:
        app.dependency_overrides.clear()
    return response, connection


def preferences(**overrides):
    return post("preferences", {**OWNER, "name": "", "cart": {}, "likes": [], "favorites": [],
                                "alerts": [], "addresses": []}, overrides)


def test_preferences_returns_only_next_revision():
    response, _ = preferences()
    assert response.status_code == 200
    assert response.json()["data"] == {"revision": 4}


def test_expired_session_cannot_change_anything():
    response, connection = preferences(**{"SELECT user_id FROM user_sessions": Result()})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
    assert len(connection.calls) == 1


def test_stale_revision_stops_before_saving():
    response, connection = preferences(**{"UPDATE users SET revision": Result(rowcount=0)})
    assert response.status_code == 409
    assert "UPDATE users SET revision" in connection.calls[-1]


def test_withdraw_does_not_need_revision():
    response, connection = post("withdraw", {"password": PASSWORD})
    assert response.status_code == 200 and response.json()["data"] is None
    assert connection.ran("DELETE FROM users") and not connection.ran("UPDATE users SET revision")
    assert "Max-Age=0" in response.headers["set-cookie"]


def test_withdraw_locks_member_before_checking_orders():
    # 결제는 회원 행을 먼저 잠근다. 같은 행을 잠근 뒤 주문을 최신 값으로 읽어야 동시에 들어온 주문이 지워지지 않는다.
    _, connection = post("withdraw", {"password": PASSWORD})
    member, order, delete = (next(i for i, sql in enumerate(connection.calls) if part(sql)) for part in (
        lambda sql: "FROM users" in sql and sql.endswith("FOR UPDATE"),
        lambda sql: "FROM orders o LEFT JOIN order_claims" in sql and sql.endswith("FOR UPDATE"),
        lambda sql: sql.startswith("DELETE FROM users")))
    assert member < order < delete


def test_wrong_password_keeps_account_and_cookie():
    response, connection = post("withdraw", {"password": "wrong password 1234"})
    assert response.status_code == 401
    assert not connection.ran("DELETE") and "set-cookie" not in response.headers


def test_password_change_ends_all_sessions():
    response, connection = post("password", {**OWNER, "current": PASSWORD, "new_password": "brand new password! 5678"})
    assert response.status_code == 200
    assert response.json()["data"] is None and response.json()["message"] == "다시 로그인해 주세요."
    assert connection.ran("DELETE FROM user_sessions WHERE user_id")


def test_logout_only_deletes_current_session():
    response, connection = post("logout")
    assert response.status_code == 200
    assert len(connection.calls) == 1 and connection.ran("DELETE FROM user_sessions WHERE token_hash")


def test_duplicate_cancel_is_conflict():
    response, connection = post("claim", {**OWNER, "order": 7, "action": "주문 취소"}, {
        "SELECT stage": Result(scalar=0),
        "INSERT INTO order_claims": IntegrityError("INSERT", {}, Exception("duplicate")),
    })
    assert response.status_code == 409
    # 클레임 저장이 실패하면 재고 복원과 환불까지 가지 않는다.
    assert "INSERT INTO order_claims" in connection.calls[-1]


@pytest.mark.parametrize("path", ["products/options", "orders", "inquiries", "inventory/movements"])
def test_admin_routes_stay_protected(client, monkeypatch, path):
    monkeypatch.setenv("ADMIN_API_TOKEN", "test-token")
    get_settings.cache_clear()
    try:
        assert client.get(f"/api/v1/admin/{path}").status_code == 401
    finally:
        get_settings.cache_clear()


def test_logout_database_conflict_is_409():
    response, _ = post("logout", overrides={
        "DELETE FROM user_sessions": IntegrityError("DELETE", {}, Exception("conflict"))})
    assert response.status_code == 409 and response.json()["error"]["code"] == "CONFLICT"
    assert "set-cookie" not in response.headers
