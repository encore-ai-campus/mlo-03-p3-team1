import json
from pathlib import Path

import pytest
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

from app.common.search import literal_contains_pattern
from app.database.dependencies import get_db_engine
from app.main import app
from app.services.user import member_service, search_service


def test_product_search_passes_keyword_and_pagination_to_repository(client, fake_engine, monkeypatch):
    app.dependency_overrides[get_db_engine] = lambda: fake_engine

    def search(connection, keywords, include_categories, pagination, sort, category_id, brand):
        assert keywords == ["브랜드", "%_!"]
        assert literal_contains_pattern(keywords[1]) == "%!%!_!!%"
        assert include_categories
        assert (pagination.offset, sort, category_id, brand) == (2, "low", 4, None)
        return pagination.result([12], 3)

    monkeypatch.setattr(search_service, "search_product_ids", search)
    response = client.get("/api/v1/user/search/products", params={
        "q": "브랜드 %_!", "page": 2, "page_size": 2, "sort": "low", "category_id": 4,
    })
    assert response.status_code == 200
    assert response.json()["data"] == {"items": [12], "total": 3, "page": 2, "page_size": 2}
    assert client.get("/api/v1/user/search/products", params={"q": "토너", "page_size": 101}).status_code == 422


@pytest.fixture
def catalog_engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def add_mariadb_functions(dbapi_connection, _):
        dbapi_connection.create_function("GREATEST", -1, max)

    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE product_categories (
            category_id INTEGER PRIMARY KEY, parent_id INTEGER, category_name TEXT NOT NULL)"""))
        conn.execute(text("""CREATE TABLE products (
            product_id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL, brand_name TEXT NOT NULL,
            product_name TEXT NOT NULL, list_price INTEGER NOT NULL, sale_price INTEGER NOT NULL, flags TEXT)"""))
        conn.execute(text("""CREATE TABLE product_category_links (
            product_id INTEGER, category_id INTEGER, display_rank INTEGER)"""))
        conn.execute(text("""INSERT INTO product_categories VALUES
            (100, NULL, '스킨케어'), (103, 100, '크림'), (1100, NULL, '더모 코스메틱'), (1101, 1100, '바디케어')"""))
        conn.execute(text("""INSERT INTO products VALUES
            (1, 103, '라운드랩', '독도 수분 크림 80ml', 20000, 15000, '쿠폰,증정'),
            (2, 103, 'Torriden', 'DIVE-IN 세럼 100%_A', 20000, 20000, NULL),
            (3, 1101, '피지오겔', '데일리 바디 로션', 18000, 9000, '오늘드림')"""))
        conn.execute(text("INSERT INTO product_category_links VALUES (1, 103, 1), (1, 1101, 2), (3, 1101, 1)"))
    app.dependency_overrides[get_db_engine] = lambda: engine
    yield engine
    engine.dispose()


def product_ids(client, q, **params):
    response = client.get("/api/v1/user/search/products", params={"q": q, "sort": "id", **params})
    assert response.status_code == 200
    return response.json()["data"]["items"]


def test_product_search_matches_every_word_across_fields(client, catalog_engine):
    assert product_ids(client, "수분크림") == [1]
    assert product_ids(client, "크림 수분") == [1]
    assert product_ids(client, "라운드랩독도") == [1]
    assert product_ids(client, "라운드랩 로션") == []
    assert product_ids(client, "torriden dive-in") == [2]
    assert product_ids(client, "%") == product_ids(client, "_") == [2]


def test_product_search_includes_flags_and_categories_only_when_requested(client, catalog_engine):
    assert product_ids(client, "증정") == [1]
    assert product_ids(client, "오늘 드림") == [3]
    assert product_ids(client, "바디케어") == [1, 3]
    assert product_ids(client, "더모코스메틱 쿠폰") == [1]
    assert product_ids(client, "증정", include_categories=False) == []
    assert product_ids(client, "크림", include_categories=False) == [1]
    assert product_ids(client, "로션", sort="sale") == [3]


def test_store_search_pages_are_consistent_with_shopping_store_codes(client):
    stores = search_service.stores()
    network = Path(__file__).resolve().parents[3] / "frontend/src/admin/network/network.json"
    places = json.loads(network.read_text(encoding="utf-8"))["places"]
    assert {(code, name) for code, name, _, _ in stores} == {
        (code, name) for _, code, name, *_ in places if code.startswith("ST-")
    }
    params = {"q": "수 원", "region": "경기", "city": "수원시", "page_size": 2, "stock_product_id": 16}
    first = client.get("/api/v1/user/search/stores", params=params).json()["data"]
    second = client.get("/api/v1/user/search/stores", params={**params, "page": 2}).json()["data"]
    ids = first["items"] + second["items"]
    assert first["total"] > len(ids) == len(set(ids)) == 4
    assert ids == sorted(ids, key=lambda store_id: (-search_service.simulated_quantity(16, store_id), store_id))
    assert client.get("/api/v1/user/search/faq", params={"q": "배 송 비"}).json()["data"][0][0] == "배송비는 얼마인가요?"


def test_order_search_rejects_missing_session_and_reversed_dates(client, fake_engine, monkeypatch):
    app.dependency_overrides[get_db_engine] = lambda: fake_engine

    class UnauthenticatedRepository:
        def __init__(self, connection):
            pass

        def identify(self, token):
            return None

    monkeypatch.setattr(member_service, "Members", UnauthenticatedRepository)
    endpoint = "/api/v1/user/auth/orders/search"
    assert client.get(endpoint, params={"keyword": "토너"}).status_code == 401
    assert client.get(endpoint, params={"start": "2026-12-21", "end": "2026-12-20"}).status_code == 422
