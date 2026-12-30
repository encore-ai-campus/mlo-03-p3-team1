# 로그인 쿠키와 저장된 세션 해시가 맞는지, 로그아웃과 비밀번호 변경이 알맞은 세션만 끝내는지,
# 로그인 응답과 세션 조회의 주문 단계가 같은지, 끝나지 않은 주문이 있으면 탈퇴를 거절하는지 검사합니다.
from datetime import datetime, timedelta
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
NOW = datetime(2026, 12, 24, 12, 0)
TABLES = """
    users(user_id INTEGER PRIMARY KEY, email, password_hash, nickname, revision, age, gender, preferred_store_id)
    user_sessions(user_id, token_hash, expires_at)
    user_privacy_events(event_id INTEGER PRIMARY KEY, user_id, event_name, created_at)
    orders(user_id, order_id, created_at, stage, amount)
    shipments(shipment_id INTEGER PRIMARY KEY, order_id, status)
    order_claims(user_id, order_id, claim_type, status)
    order_payments(user_id, order_id, method, approval_no, created_at, refunded_at)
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
    # 세션 검사에는 주문 단계 자동 진행이 필요 없어 끈다. 필요한 테스트에서만 켠다.
    monkeypatch.setenv("ORDER_STAGE_INTERVAL_SECONDS", "0")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def add_mariadb_functions(dbapi_connection, _):
        dbapi_connection.create_function("UNIX_TIMESTAMP", 0, lambda: 1_000_000)
        dbapi_connection.create_function("NOW", 0, lambda: NOW.isoformat(" "))
        dbapi_connection.create_function("LEAST", 2, min)
        dbapi_connection.create_function("FLOOR", 1, int)
        dbapi_connection.create_function("SECONDS_BETWEEN", 2, lambda start, end: (
            datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds())

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def translate_mariadb_syntax(conn, cursor, statement, parameters, context, executemany):
        return (statement.replace("UPDATE orders o SET o.stage", "UPDATE orders AS o SET stage")
                .replace("TIMESTAMPDIFF(SECOND, ", "SECONDS_BETWEEN(")
                .replace(" FOR UPDATE", ""), parameters)  # SQLite에는 행 잠금이 없다.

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
    rejected = first.post(AUTH + "password", json={
        "user_id": 5, "revision": 0, "current": PASSWORD, "new_password": "new password 5678"})
    assert rejected.status_code == 400
    assert is_logged_in(first) and is_logged_in(second)
    response = first.post(AUTH + "password", json={
        "user_id": 5, "revision": 0, "current": PASSWORD, "new_password": "brand new password! 5678"})
    assert response.status_code == 200
    first.cookies.set("omni_session", token)
    assert not is_logged_in(first) and not is_logged_in(second)
    assert not stored_hashes(engine)


TOO_SHORT = "비밀번호는 영문과 특수문자를 포함해 8자 이상으로 입력해 주세요."
TOO_LONG = "비밀번호는 128자 이하로 입력해 주세요."
MISSING = "비밀번호에 영문과 특수문자를 모두 포함해 주세요."


@pytest.mark.parametrize("password, message", [
    ("a!34567", TOO_SHORT),
    ("a!345678", None),
    ("a!" + "1" * 126, None),
    ("a!" + "1" * 127, TOO_LONG),
    ("abcdefgh", MISSING),
    ("1234567!", MISSING),
])
def test_signup_and_password_change_share_the_password_rule(engine, password, message):
    signup = TestClient(app).post(AUTH + "signup", json={"email": "new@example.com", "password": password})
    change = login().post(AUTH + "password", json={
        "user_id": 5, "revision": 0, "current": PASSWORD, "new_password": password})
    if message is None:
        assert (signup.status_code, change.status_code) == (201, 200)
        return
    for response in (signup, change):
        assert response.status_code == 400
        assert response.json()["error"] == {"code": "INVALID_REQUEST", "message": message}
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar() == 1
        assert hasher.verify(conn.execute(text("SELECT password_hash FROM users")).scalar(), PASSWORD)


# 배포 README의 최초 설치 점검표와 같은 요청이다.
@pytest.mark.parametrize("path, body", [
    ("password", {"user_id": 1, "revision": 0, "current": "x", "new_password": "a!345678"}),
    ("withdraw", {"password": "x"}),
    ("profile", {"user_id": 1, "revision": 0, "name": "x"}),
])
def test_member_api_tells_missing_login_from_bad_input(engine, path, body):
    client = TestClient(app)
    header = {"X-Omni-Request": "1"}
    no_cookie = client.post(AUTH + path, json=body, headers=header)
    assert (no_cookie.status_code, no_cookie.json()["error"]["code"]) == (401, "UNAUTHORIZED")
    bad_input = client.post(AUTH + path, json={}, headers=header)
    assert (bad_input.status_code, bad_input.json()["error"]["code"]) == (422, "INVALID_INPUT")
    no_header = client.post(AUTH + path, json=body)
    assert (no_header.status_code, no_header.json()["error"]["code"]) == (400, "INVALID_REQUEST")


def test_login_shows_the_same_order_stage_as_the_session(engine, monkeypatch):
    # 30분마다 한 단계씩 진행하므로 2시간 지난 주문은 배송 완료(3)다. 세션을 먼저 조회하지 않은 로그인 응답도 같아야 한다.
    monkeypatch.setenv("ORDER_STAGE_INTERVAL_SECONDS", "1800")
    get_settings.cache_clear()
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO orders VALUES (5, 1, :old, 0, 1000), (5, 2, :new, 0, 1000)"),
                     {"old": str(NOW - timedelta(hours=2)), "new": str(NOW - timedelta(minutes=5))})
    client = TestClient(app, base_url="https://testserver", headers={"X-Omni-Request": "1"})
    response = client.post(AUTH + "login", json={"email": EMAIL, "password": PASSWORD})
    login_stages = {order["id"]: order["stage"] for order in response.json()["data"]["orders"]}
    session = client.get(AUTH + "session").json()["data"]
    assert login_stages == {1: 3, 2: 0}
    assert {order["id"]: order["stage"] for order in session["orders"]} == login_stages


def test_elapsed_time_does_not_move_orders_that_have_shipment(engine, monkeypatch):
    # 출고 작업이 있는 주문은 실제 작업으로만 단계가 바뀐다. 취소된 출고 작업도 마찬가지다.
    monkeypatch.setenv("ORDER_STAGE_INTERVAL_SECONDS", "1800")
    get_settings.cache_clear()
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO orders VALUES (5, 1, :old, 0, 1000), (5, 2, :old, 1, 1000), (5, 3, :old, 0, 1000)"),
                     {"old": str(NOW - timedelta(hours=2))})
        conn.execute(text("INSERT INTO shipments(order_id, status) VALUES (2, 'PICKING'), (3, 'CANCELED')"))
    orders = login().get(AUTH + "session").json()["data"]["orders"]
    assert {order["id"]: order["stage"] for order in orders} == {1: 3, 2: 1, 3: 0}


def test_session_orders_can_be_cancelled_only_before_picking(engine):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO orders VALUES (5, 1, :now, 1, 1000), (5, 2, :now, 0, 1000), (5, 3, :now, 1, 1000)"),
                     {"now": str(NOW)})
        conn.execute(text("INSERT INTO shipments(order_id, status) VALUES (2, 'REQUESTED'), (3, 'PICKING')"))
    orders = login().get(AUTH + "session").json()["data"]["orders"]
    assert {order["id"]: order["cancellable"] for order in orders} == {1: True, 2: True, 3: False}


@pytest.mark.parametrize("stage, claim, allowed", [
    (0, None, False), (1, None, False), (2, None, False), (3, None, True),
    (0, ("취소", "완료"), True), (1, ("취소", "완료"), True),
    (3, ("반품", "신청"), False), (3, ("교환", "신청"), False),
    (3, ("반품", "완료"), True), (3, ("교환", "거절"), True),
])
def test_withdraw_is_refused_while_an_order_is_unfinished(engine, stage, claim, allowed):
    # 끝난 주문(1)이 함께 있어도 끝나지 않은 주문(2)을 찾아야 한다.
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO orders VALUES (5, 1, :now, 3, 1000), (5, 2, :now, :stage, 1000)"),
                     {"now": str(NOW), "stage": stage})
        if claim:
            conn.execute(text("INSERT INTO order_claims VALUES (5, 2, :kind, :status)"),
                         {"kind": claim[0], "status": claim[1]})
    client = login()
    response = client.post(AUTH + "withdraw", json={"password": PASSWORD})
    with engine.connect() as conn:
        users = conn.execute(text("SELECT COUNT(*) FROM users")).scalar()
    if allowed:
        assert (response.status_code, users) == (200, 0)
        return
    error = response.json()["error"]
    assert (response.status_code, error["code"], users) == (409, "ORDER_IN_PROGRESS", 1)
    assert "탈퇴할 수 없어요" in error["message"]
    # 거절하면 로그인 상태도 그대로다.
    assert "set-cookie" not in response.headers
    assert client.get(AUTH + "session").json()["data"]["user_id"] == 5


def test_other_members_orders_do_not_block_withdrawal(engine):
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO orders VALUES (6, 1, :now, 0, 1000)"), {"now": str(NOW)})
    assert login().post(AUTH + "withdraw", json={"password": PASSWORD}).status_code == 200
