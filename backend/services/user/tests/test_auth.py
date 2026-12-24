from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app.main import app
from common.database.dependencies import get_db_engine
from services.user.services.auth_service import hasher


def test_signup():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE users(email TEXT UNIQUE, password_hash TEXT NOT NULL)"))
    app.dependency_overrides[get_db_engine] = lambda: engine
    try:
        client = TestClient(app)
        path = "/api/v1/user/auth/signup"
        body = {"email": "Tester@example.com", "password": "test!1234"}
        assert client.post(path, json={**body, "password": "short"}).status_code == 400
        assert client.post(path, json={**body, "password": "longpassword123"}).status_code == 400
        assert client.post(path, json={**body, "password": "1234567!"}).status_code == 400
        assert client.post(path, json={**body, "email": "bad"}).status_code == 422
        result = client.post(path, json=body)
        assert result.status_code == 201 and body["password"] not in result.text
        assert client.post(path, json={**body, "email": body["email"].lower()}).status_code == 409
        with engine.connect() as conn:
            row = conn.execute(text("SELECT email, password_hash FROM users")).one()
            assert row.email == body["email"].lower()
            assert hasher.verify(row.password_hash, body["password"])
    finally:
        app.dependency_overrides.pop(get_db_engine, None)
        engine.dispose()
