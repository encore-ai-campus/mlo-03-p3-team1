# 로그인 쿠키와 저장된 세션 해시가 맞는지, 로그아웃과 비밀번호 변경이 알맞은 세션만 끝내는지 검사합니다.
from hashlib import sha256

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

from common.core.config import get_settings
from common.database.dependencies import get_db_engine
from services.user.main import app
from services.user.services.auth_service import hasher

AUTH = "/api/v1/user/auth/"
EMAIL, PASSWORD = "tester@example.com", "current password 1234"
TABLES = """
    users(user_id INTEGER PRIMARY KEY, email, password_hash, nickname, revision, age, gender, preferred_store_id)
    user_sessions(user_id, token_hash, expires_at)
    user_privacy_events(event_id INTEGER PRIMARY KEY, user_id, event_name, created_at)
    orders(user_id, order_id, created_at, stage, amount)
    order_claims(user_id, order_id, claim_type, status)
    order_items(user_id, order_id, product_id, quantity, unit_price)
    inquiries(inquiry_id, user_id, created_at, category, title, body, answer, answered_at, product_id, is_public)
    reviews(user_id, order_id, product_id, stars, body, created_at)
    cart_items(user_id, product_id, quantity)
    wishlists(user_id, product_id)
    user_favorite_stores(user_id, store_id)
    restock_alerts(user_id, product_id, store_id)
    user_addresses(user_id, seq, recipient, postcode, street, detail)
"""


@pytest.fixture
def engine(monkeypatch):
    # 주문 단계 자동 진행 SQL은 MariaDB 전용이라 끈다. 세션 처리와는 관계가 없다.
    monkeypatch.setenv("ORDER_STAGE_INTERVAL_SECONDS", "0")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def add_mariadb_functions(dbapi_connection, _):
        dbapi_connection.create_function("UNIX_TIMESTAMP", 0, lambda: 1_000_000)

    with engine.begin() as conn:
        for table in TABLES.strip().splitlines():
            conn.execute(text("CREATE TABLE " + table.strip()))
        conn.execute(text("INSERT INTO users(user_id, email, password_hash, nickname, revision) VALUES (5, :email, :hash, '', 0)"),
                     {"email": EMAIL, "hash": hasher.hash(PASSWORD)})
    app.dependency_overrides[get_db_engine] = lambda: engine
    yield engine
    app.dependency_overrides.clear()
    engine.dispose()
    get_settings.cache_clear()


def login():
    client = TestClient(app, base_url="https://testserver", headers={"X-Omni-Request": "1"})
    assert client.post(AUTH + "login", json={"email": EMAIL, "password": PASSWORD}).status_code == 200
    return client


def cookie_hash(client):
    return sha256(client.cookies["omni_session"].encode()).hexdigest()


def stored_hashes(engine):
    with engine.connect() as conn:
        return set(conn.execute(text("SELECT token_hash FROM user_sessions")).scalars())


def is_logged_in(client):
    data = client.get(AUTH + "session").json()["data"]
    return data is not None and data["user_id"] == 5


def test_login_stores_only_the_hash_of_the_cookie(engine):
    client = login()
    # 실패해도 토큰이 출력되지 않도록 비교 결과만 확인한다.
    matched = stored_hashes(engine) == {cookie_hash(client)}
    assert matched, "저장된 세션이 로그인 쿠키의 SHA-256과 다릅니다."
    assert is_logged_in(client)


def test_logout_ends_only_that_session(engine):
    first, second = login(), login()
    remaining = cookie_hash(second)
    token = first.cookies["omni_session"]
    assert first.post(AUTH + "logout").status_code == 200
    # 브라우저가 지운 쿠키를 다시 보내도 로그인되지 않아야 한다.
    first.cookies.set("omni_session", token)
    assert not is_logged_in(first) and is_logged_in(second)
    matched = stored_hashes(engine) == {remaining}
    assert matched, "로그아웃하지 않은 세션만 남아야 합니다."


def test_password_change_ends_every_session(engine):
    first, second = login(), login()
    token = first.cookies["omni_session"]
    response = first.post(AUTH + "password", json={
        "user_id": 5, "revision": 0, "current": PASSWORD, "new_password": "brand new password 5678"})
    assert response.status_code == 200
    first.cookies.set("omni_session", token)
    assert not is_logged_in(first) and not is_logged_in(second)
    assert not stored_hashes(engine)
