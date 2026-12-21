# 상품 목록 및 상세 조회와 검색 API를 검증합니다.
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from app.database.dependencies import get_db_engine
from app.main import app

SEARCH = "/api/v1/user/products/search"


@pytest.fixture
def client():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE product_categories (
            category_id INTEGER PRIMARY KEY, parent_id INTEGER, category_name TEXT NOT NULL)"""))
        conn.execute(text("""CREATE TABLE products (
            product_id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL,
            brand_name TEXT NOT NULL, product_name TEXT NOT NULL, flags TEXT)"""))
        conn.execute(text("CREATE TABLE product_category_links (product_id INTEGER, category_id INTEGER)"))
        conn.execute(text("""INSERT INTO product_categories VALUES
            (100, NULL, '스킨케어'), (103, 100, '크림'), (1100, NULL, '더모 코스메틱'), (1101, 1100, '바디케어')"""))
        conn.execute(text("""INSERT INTO products VALUES
            (1, 103, '라운드랩', '독도 수분 크림 80ml', '쿠폰,증정'),
            (2, 103, 'Torriden', 'DIVE-IN 세럼 100%_A', NULL),
            (3, 1101, '피지오겔', '데일리 바디 로션', '오늘드림')"""))
        conn.execute(text("INSERT INTO product_category_links VALUES (1, 103), (1, 1101)"))
    app.dependency_overrides[get_db_engine] = lambda: engine
    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.pop(get_db_engine, None)
        engine.dispose()


def ids(client, q):
    response = client.get(SEARCH, params={"q": q})
    assert response.status_code == 200
    return response.json()["data"]["ids"]


def test_search_by_name_and_brand_ignores_case_and_spaces(client):
    assert ids(client, "수분크림") == [1]
    assert ids(client, "라운드 랩") == [1]
    assert ids(client, "torriden") == [2]
    assert ids(client, "dive-in") == [2]


def test_search_requires_every_word_across_fields(client):
    assert ids(client, "라운드랩 독도") == [1]
    assert ids(client, "라운드랩 로션") == []


def test_search_by_flags_and_categories(client):
    assert ids(client, "증정") == [1]
    assert ids(client, "오늘드림") == [3]
    assert ids(client, "크림") == [1, 2]
    assert ids(client, "스킨케어") == [1, 2]
    # 추가 진열 분류(product_category_links)와 그 대분류도 검색된다.
    assert ids(client, "바디케어") == [1, 3]
    assert ids(client, "더모코스메틱") == [1, 3]


def test_search_treats_like_wildcards_as_text(client):
    assert ids(client, "%") == [2]
    assert ids(client, "_") == [2]
    assert ids(client, "!") == []


def test_blank_and_too_long_queries(client):
    assert ids(client, "   ") == []
    assert client.get(SEARCH).json()["data"]["ids"] == []
    assert client.get(SEARCH, params={"q": "가" * 101}).status_code == 422
