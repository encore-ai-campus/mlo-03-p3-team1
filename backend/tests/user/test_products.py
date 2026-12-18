import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app.database.dependencies import get_db_engine
from app.main import app

URL = "/api/v1/user/products/search"


@pytest.fixture
def client():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE product_search(product_id INTEGER, search_text TEXT)"))
        conn.execute(text("INSERT INTO product_search VALUES (1,'립글로우'),(1,'립밤'),(2,'50%_!'),(3,'lume')"))
    app.dependency_overrides[get_db_engine] = lambda: engine
    try:
        with TestClient(app) as http:
            yield http
    finally:
        app.dependency_overrides.pop(get_db_engine, None)
        engine.dispose()


@pytest.mark.parametrize("q,expected", [
    ("글 로", [1]), ("립", [1]), ("LUME", [3]), ("%", [2]), ("_", [2]),
    ("!", [2]), ("없는상품", []), ("' OR 1=1 --", []),
])
def test_search(client, q, expected):
    response = client.get(URL, params={"q": q})
    assert response.status_code == 200
    assert response.json()["data"]["product_ids"] == expected


def test_invalid_query(client):
    assert client.get(URL, params={"q": "  "}).status_code == 400
    assert client.get(URL, params={"q": "a" * 81}).status_code == 422
