from hashlib import sha256

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

from common.database.dependencies import get_db_engine
from services.user.main import app

PATH = "/api/v1/user/auth/delivery-addresses"


@pytest.fixture
def delivery_client():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    @event.listens_for(engine, "connect")
    def clock(connection, _):
        connection.create_function("UNIX_TIMESTAMP", 0, lambda: 100)
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE user_sessions(user_id, token_hash, expires_at)"))
        connection.execute(text("CREATE TABLE orders(user_id,order_id,recipient,postcode,street,detail)"))
        connection.execute(text("INSERT INTO user_sessions VALUES(1,:token,999)"),
                           {"token": sha256(b"delivery-test").hexdigest()})
        for uid, oid, address in [(1, 1, "첫 배송지"), (2, 9, "다른 회원의 주소"),
                                  (1, 2, "최근 배송지"), (1, 3, "최근 배송지")]:
            connection.execute(text("INSERT INTO orders VALUES(:uid,:oid,'테스터','12345',:street,'')"),
                               {"uid": uid, "oid": oid, "street": address})
    app.dependency_overrides[get_db_engine] = lambda: engine
    yield TestClient(app, base_url="https://testserver")
    app.dependency_overrides.clear()
    engine.dispose()


def test_only_own_unique_recent_addresses_are_returned(delivery_client):
    delivery_client.cookies.set("omni_session", "delivery-test")
    response = delivery_client.get(PATH)
    assert response.status_code == 200
    assert [address["street"] for address in response.json()["data"]] == ["최근 배송지", "첫 배송지"]
    assert "다른 회원" not in response.text
    assert response.headers["cache-control"] == "private, no-store"


def test_anonymous_cannot_read_delivery_history(delivery_client):
    response = delivery_client.get(PATH)
    assert response.status_code == 401
