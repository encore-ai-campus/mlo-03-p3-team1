from types import SimpleNamespace

import pytest

from common.database.dependencies import get_db_engine
from services.search.main import app
from services.search.repositories import elasticsearch_product_repository as repository
from services.search.services import search_service


def test_only_storefront_route_uses_elasticsearch_with_current_mariadb_stock(client, fake_engine, monkeypatch):
    item = {"id": 42, "name": "sample"}
    app.dependency_overrides[get_db_engine] = lambda: fake_engine
    monkeypatch.setenv("PRODUCT_SEARCH_BACKEND", "elasticsearch")
    monkeypatch.setattr(search_service, "es_products", lambda *args: ([item], 1))
    monkeypatch.setattr(search_service, "read_stock", lambda connection, ids: {42: 7})
    monkeypatch.setattr(search_service, "search_product_ids", lambda conn, terms, categories, pagination, *args:
                        pagination.result([{"id": 51}], 1))

    storefront = client.get("/api/v1/user/search/storefront/products", params={"q": "sample"})
    general = client.get("/api/v1/user/search/products", params={"q": "sample"})
    assert storefront.status_code == general.status_code == 200
    assert storefront.json()["data"]["items"] == [{"id": 42, "name": "sample", "stock": 7}]
    assert general.json()["data"]["items"] == [{"id": 51}]


def test_elasticsearch_rejects_partial_results(monkeypatch):
    page = SimpleNamespace(offset=0, page_size=10)
    monkeypatch.setenv("ELASTICSEARCH_PRODUCT_INDEX", "products")
    monkeypatch.setattr(repository, "es_request", lambda: lambda *args: {
        "timed_out": False, "_shards": {"failed": 1}, "hits": {"total": {"relation": "eq", "value": 0}, "hits": []}
    })
    with pytest.raises(repository.SearchUnavailable):
        repository.search_products("sample", False, page, "rank", None, None)
