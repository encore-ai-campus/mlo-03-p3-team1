import json
from pathlib import Path

from app.common.search import literal_contains_pattern
from app.database.dependencies import get_db_engine
from app.main import app
from app.services.user import member_service, search_service


def test_product_search_passes_keyword_and_pagination_to_repository(client, fake_engine, monkeypatch):
    app.dependency_overrides[get_db_engine] = lambda: fake_engine

    def search(connection, keyword, include_categories, pagination, sort, category_id, brand):
        assert keyword == "브랜드%_!"
        assert literal_contains_pattern(keyword) == "%브랜드!%!_!!%"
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
