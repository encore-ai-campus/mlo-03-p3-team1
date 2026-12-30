# 관리자 로그인, 세션, 계정 관리 명령과 모든 관리자 API의 접근 제한을 검증합니다.
import logging
import re

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

from app.main import app
from common.admin_session import ADMIN_COOKIE, digest
from common.core.config import get_settings
from common.database.dependencies import get_db_engine
from scripts import check_admin_login, check_settings, manage_admin
from services.user.services.admin_auth_service import LOGIN_FAILED

AUTH = "/api/v1/admin/auth"
EMAIL, PASSWORD = "admin@example.com", "test-Password!"
OURS = {"X-Omni-Request": "1"}
MOVEMENTS = "/api/v1/admin/inventory/movements"
RECEIPTS = "/api/v1/admin/inventory/receipts"


@pytest.fixture
def clock():
    return {"now": 1_800_000_000}


@pytest.fixture
def engine(clock, monkeypatch):
    for name in ("ADMIN_API_TOKEN", "WAREHOUSE_ADMIN_KEY", "ADMIN_SESSION_SECONDS"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def add_mariadb_functions(connection, _):
        connection.create_function("UNIX_TIMESTAMP", 0, lambda: clock["now"])

    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def drop_row_lock(conn, cursor, statement, parameters, context, many):
        return statement.replace("FOR UPDATE", ""), parameters  # SQLite에는 행 잠금이 없다.

    with engine.begin() as connection:
        connection.execute(text("""CREATE TABLE admin_users (admin_id INTEGER PRIMARY KEY, email TEXT UNIQUE,
            password_hash TEXT, name TEXT, is_active INTEGER DEFAULT 1, failed_count INTEGER DEFAULT 0,
            locked_until INTEGER DEFAULT 0)"""))
        connection.execute(text("CREATE TABLE admin_sessions (token_hash TEXT PRIMARY KEY, admin_id INTEGER, expires_at INTEGER)"))
        connection.execute(text("CREATE TABLE user_sessions (token_hash TEXT PRIMARY KEY, user_id INTEGER, expires_at INTEGER)"))
    manage_admin.add(engine, EMAIL, "홍길동", PASSWORD)
    app.dependency_overrides[get_db_engine] = lambda: engine
    yield engine
    app.dependency_overrides.clear()
    get_settings.cache_clear()
    engine.dispose()


@pytest.fixture
def admin(engine):
    # 쿠키가 Secure라서 HTTPS 주소로 요청해야 다시 전송된다.
    with TestClient(app, base_url="https://testserver") as client:
        yield client


def login(client, password=PASSWORD, email=EMAIL):
    return client.post(f"{AUTH}/login", json={"email": email, "password": password}, headers=OURS)


def is_logged_in(client):
    return client.get(f"{AUTH}/session").status_code == 200


def test_login_session_and_logout(admin, engine):
    assert not is_logged_in(admin)
    response = login(admin, email="Admin@Example.com")
    assert response.status_code == 200 and response.json()["data"] == {
        "admin_id": 1, "name": "홍길동", "expires_in": 3600}
    cookie = response.headers["set-cookie"].lower()
    for part in ("httponly", "secure", "samesite=strict", "path=/api/v1/admin", "max-age=3600"):
        assert part in cookie
    with engine.connect() as connection:
        saved = connection.scalar(text("SELECT token_hash FROM admin_sessions"))
    assert saved == digest(admin.cookies[ADMIN_COOKIE]) != admin.cookies[ADMIN_COOKIE]
    session = admin.get(f"{AUTH}/session")
    assert session.json()["data"] == response.json()["data"] and session.headers["cache-control"] == "private, no-store"
    old = admin.cookies[ADMIN_COOKIE]
    assert admin.post(f"{AUTH}/logout", headers=OURS).status_code == 200
    assert ADMIN_COOKIE not in admin.cookies
    admin.cookies.set(ADMIN_COOKIE, old)
    assert not is_logged_in(admin)
    assert admin.post(f"{AUTH}/logout", headers=OURS).status_code == 200


def test_session_ends_after_one_hour_even_while_in_use(admin, clock):
    login(admin)
    clock["now"] += 3599
    assert is_logged_in(admin)
    clock["now"] += 1
    admin.cookies.set(ADMIN_COOKIE, admin.cookies.get(ADMIN_COOKIE) or "expired")
    assert not is_logged_in(admin)


@pytest.mark.parametrize("value, seconds", [("", 3600), ("7200", 7200)])
def test_session_length_setting(monkeypatch, admin, value, seconds):
    monkeypatch.setenv("ADMIN_SESSION_SECONDS", value)
    get_settings.cache_clear()
    assert f"max-age={seconds}" in login(admin).headers["set-cookie"].lower()


def test_every_login_failure_looks_the_same(admin, engine):
    manage_admin.add(engine, "off@example.com", "중지", PASSWORD)
    manage_admin.disable(engine, "off@example.com")
    responses = [login(admin, "wrong-Password!"), login(admin, email="none@example.com"),
                 login(admin, email="off@example.com")]
    assert {r.status_code for r in responses} == {401}
    assert {r.json()["error"]["message"] for r in responses} == {LOGIN_FAILED}


def test_five_failures_lock_for_fifteen_minutes(admin, engine, clock):
    for _ in range(4):
        login(admin, "wrong-Password!")
    assert login(admin).status_code == 200  # 성공하면 횟수를 다시 센다.
    for _ in range(5):
        assert login(admin, "wrong-Password!").status_code == 401
    locked = login(admin)
    assert locked.status_code == 401 and locked.json()["error"]["message"] == LOGIN_FAILED
    assert is_logged_in(admin)  # 이미 로그인한 세션은 끊기지 않는다.
    clock["now"] += 900
    for _ in range(4):
        login(admin, "wrong-Password!")
    assert login(admin).status_code == 200  # 잠금이 풀리면 다시 5번까지 시도할 수 있다.
    for _ in range(5):
        login(admin, "wrong-Password!")
    manage_admin.unlock(engine, EMAIL)
    assert login(admin).status_code == 200


def test_disable_and_password_change_end_sessions(admin, engine):
    login(admin)
    with engine.begin() as connection:  # 세션이 남아 있어도 사용 중지된 계정은 막는다.
        connection.execute(text("UPDATE admin_users SET is_active=0"))
    assert not is_logged_in(admin)
    manage_admin.enable(engine, EMAIL)
    assert is_logged_in(admin)
    manage_admin.set_password(engine, EMAIL, "changed-Password!")
    assert not is_logged_in(admin)
    assert login(admin).status_code == 401 and login(admin, "changed-Password!").status_code == 200
    manage_admin.disable(engine, EMAIL)
    manage_admin.enable(engine, EMAIL)
    assert not is_logged_in(admin)


@pytest.mark.parametrize("password", ["short-Pw!", "nospecialletters", "123456789012!", "a!" * 65])
def test_account_command_rejects_weak_password(engine, password):
    with pytest.raises(ValueError):
        manage_admin.add(engine, "new@example.com", "새 관리자", password)
    with pytest.raises(ValueError):
        manage_admin.set_password(engine, EMAIL, password)


def test_account_command_rejects_wrong_target(engine):
    for email in ("ADMIN@example.com", "not-an-email"):
        with pytest.raises(ValueError):
            manage_admin.add(engine, email, "중복", PASSWORD)
    with pytest.raises(ValueError):
        manage_admin.disable(engine, "none@example.com")
    assert [tuple(row) for row in manage_admin.accounts(engine)] == [(EMAIL, "홍길동", 1, 0)]


def test_input_error_does_not_return_password(admin):
    response = admin.post(f"{AUTH}/login", json={"email": "x", "password": PASSWORD}, headers=OURS)
    assert response.status_code == 422 and PASSWORD not in response.text


def test_change_requests_need_our_header(admin):
    assert admin.post(f"{AUTH}/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 400
    login(admin)
    assert admin.post(RECEIPTS, json={}).status_code == 400
    assert admin.post(RECEIPTS, json={}, headers=OURS).status_code == 422  # 인증을 통과해 입력값을 검사한다.


def test_customer_and_admin_sessions_are_separate(admin, engine, clock):
    with engine.begin() as connection:
        connection.execute(text("INSERT INTO user_sessions VALUES (:token, 1, :until)"),
                           {"token": digest("customer"), "until": clock["now"] + 100})
    admin.cookies.set(ADMIN_COOKIE, "customer")
    assert admin.get(MOVEMENTS).status_code == 401
    admin.cookies.clear()
    admin.cookies.set("omni_session", "customer")
    assert admin.get(MOVEMENTS).status_code == 401


def test_every_admin_api_rejects_anonymous_requests(admin):
    # 새 관리자 API를 인증 없이 추가하면 실패한다. 거점 위치는 화면을 로그인 방식으로 바꾼 뒤에 막는다.
    public = {f"POST {AUTH}/login", f"POST {AUTH}/logout", "GET /api/v1/admin/warehouses/locations"}
    checked = 0
    for path, methods in app.openapi()["paths"].items():
        for method in methods if path.startswith("/api/v1/admin/") else ():
            if f"{method.upper()} {path}" in public:
                continue
            response = admin.request(method, re.sub(r"\{\w+\}", "1", path), headers=OURS)
            assert response.status_code == 401, (method, path, response.status_code)
            assert response.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"
            checked += 1
    assert checked == 34


def test_old_keys_work_only_within_their_scope(admin, monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", "old-token")
    monkeypatch.setenv("WAREHOUSE_ADMIN_KEY", "old-key")
    get_settings.cache_clear()
    admin.cookies.set(ADMIN_COOKIE, "expired")  # 만료된 쿠키가 남아 있어도 기존 토큰을 쓸 수 있다.
    token, key = {"X-Admin-Token": "old-token"}, {"Authorization": "Bearer old-key"}
    summary, stock = "/api/v1/admin/analytics/summary", "/api/v1/admin/warehouses/products/0"
    # 422는 인증을 통과해 입력값을 검사했다는 뜻이다.
    assert admin.post(RECEIPTS, json={}, headers=token).status_code == 422
    assert admin.get(summary, headers=token).status_code == 422
    assert admin.get(stock, headers=key).status_code == 422
    for path in (RECEIPTS, "/api/v1/admin/orders/1/stage"):
        assert admin.post(path, json={}, headers={**OURS, **key}).status_code == 401
    assert admin.get(stock, headers=token).status_code == 401
    monkeypatch.setenv("ADMIN_API_TOKEN", "")
    monkeypatch.setenv("WAREHOUSE_ADMIN_KEY", "")
    get_settings.cache_clear()
    for value in ("", "old-token"):
        assert admin.get(MOVEMENTS, headers={"X-Admin-Token": value}).status_code == 401
    for value in ("Bearer ", "Bearer old-key"):
        assert admin.get(stock, headers={"Authorization": value}).status_code == 401


def test_changes_are_logged_with_admin_id(admin, monkeypatch, caplog):
    monkeypatch.setenv("ADMIN_API_TOKEN", "old-token")
    monkeypatch.setenv("WAREHOUSE_ADMIN_KEY", "old-key")
    get_settings.cache_clear()
    logging.getLogger("uvicorn.error").propagate = True
    with caplog.at_level(logging.INFO, logger="uvicorn.error"):
        admin.post(RECEIPTS, json={}, headers={"X-Admin-Token": "old-token"})
        # 기존 인증은 조회도 남긴다. 거절한 요청은 남기지 않는다.
        admin.get(f"{MOVEMENTS}?limit=0", headers={"X-Admin-Token": "old-token"})
        admin.get("/api/v1/admin/warehouses/products/0?q=secret", headers={"Authorization": "Bearer old-key"})
        admin.get(MOVEMENTS, headers={"X-Admin-Token": "wrong"})
        login(admin)
        admin.post(RECEIPTS, json={}, headers=OURS)
        admin.get("/api/v1/admin/analytics/summary")
    lines = [r.getMessage() for r in caplog.records if r.name == "uvicorn.error"]
    assert lines == [f"관리자 요청 admin_id=token POST {RECEIPTS}", f"관리자 요청 admin_id=token GET {MOVEMENTS}",
                     "관리자 요청 admin_id=stock_key GET /api/v1/admin/warehouses/products/0",
                     f"관리자 요청 admin_id=1 POST {RECEIPTS}"]
    for secret in (EMAIL, "old-token", "old-key", "secret", admin.cookies[ADMIN_COOKIE]):
        assert secret not in "\n".join(lines)


@pytest.mark.parametrize("value", ["1시간", "3600.5", "59", "86401", "-1"])
def test_wrong_session_length_breaks_only_admin_login(admin, monkeypatch, capsys, value):
    login(admin)
    monkeypatch.setenv("ADMIN_SESSION_SECONDS", value)
    get_settings.cache_clear()
    assert get_settings().db_port == 3306 and is_logged_in(admin)  # 다른 기능의 설정은 그대로 읽는다.
    with pytest.raises(ValueError, match="ADMIN_SESSION_SECONDS"):
        login(admin)
    with pytest.raises(SystemExit, match="설정 오류: ADMIN_SESSION_SECONDS"):
        check_settings.main()


def test_settings_check(monkeypatch, engine):
    check_settings.main()
    monkeypatch.setenv("DB_PORT", "삼삼공육")
    get_settings.cache_clear()
    with pytest.raises(SystemExit, match="설정 오류: DB_PORT"):
        check_settings.main()


def check_login(broken=None, password=PASSWORD, old=None):
    """확인 도구를 통합 앱에 연결해 실행한다. broken 주소는 로그인을 인식하지 못하고,
    old 주소는 관리자 번호와 남은 시간을 모르는 이전 버전처럼 응답한다."""
    lines, logins = [], []

    def send(method, url, token="", body=None):
        logins.append(url) if url.endswith("/login") else None
        if broken and broken in url and token:
            return 401, "", None
        with TestClient(app, base_url="https://testserver", cookies={ADMIN_COOKIE: token}) as client:
            response = client.request(method, "/" + url.split("/", 3)[3], json=body, headers=OURS)
            data = response.json().get("data")
            if old and old in url and data:
                data = {"name": data["name"]}
            return response.status_code, response.cookies.get(ADMIN_COOKIE, ""), data

    passed = check_admin_login.check([0, 10000], EMAIL, password, send, lines.append)
    return passed, [line for line in lines if line.startswith("실패")], logins


def test_deployed_login_check(engine):
    assert check_login() == (True, [], [f"http://127.0.0.1:{p}{AUTH}/login" for p in (8002, 8000, 18002, 18000)])
    passed, failures, _ = check_login(broken=":18004")
    assert not passed and failures and all(" 18004 " in line for line in failures)
    passed, failures, _ = check_login(old=":18002")
    assert not passed and failures and all(" 18002 " in line and "없음" in line for line in failures)
    # 비밀번호가 틀리면 계정이 잠기지 않게 한 번만 시도한다.
    passed, _, logins = check_login(password="wrong-Password!")
    assert not passed and len(logins) == 1
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT COUNT(*) FROM admin_sessions")) == 0


@pytest.mark.parametrize("arguments", [[], ["192.168.0.128"], ["0", "http://example.com"], ["-1"]])
def test_deployed_login_check_refuses_other_hosts(monkeypatch, arguments):
    # 비밀번호를 묻기 전에 멈춘다.
    monkeypatch.setattr("sys.argv", ["check_admin_login", *arguments])
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("계속 진행했다"))
    with pytest.raises(SystemExit, match="서버 주소 대신"):
        check_admin_login.main()


def test_session_tells_who_and_how_long(admin, engine, clock):
    # 이름이 같아도 번호로 구분하고, 확인할 때마다 남은 시간을 줄여서 알려 준다.
    manage_admin.add(engine, "other@example.com", "홍길동", PASSWORD)
    login(admin)
    clock["now"] += 3599
    assert admin.get(f"{AUTH}/session").json()["data"] == {"admin_id": 1, "name": "홍길동", "expires_in": 1}
    clock["now"] += 1
    assert not is_logged_in(admin)
    assert login(admin, email="other@example.com").json()["data"]["admin_id"] == 2
