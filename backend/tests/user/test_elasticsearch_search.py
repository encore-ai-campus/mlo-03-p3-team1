from types import SimpleNamespace

import pytest

from app.repositories import elasticsearch_product_repository as repository
from app.services.user import search_service


def test_elasticsearch_search_uses_current_mariadb_stock(monkeypatch):
    page = SimpleNamespace(offset=0, page_size=10, result=lambda items, total: {"items": items, "total": total})
    item = {"id": 42, "name": "sample"}
    monkeypatch.setenv("PRODUCT_SEARCH_BACKEND", "elasticsearch")
    monkeypatch.setattr(search_service, "es_products", lambda *args: ([item], 1))
    monkeypatch.setattr(search_service, "read_stock", lambda connection, ids: {42: 7})

    class Engine:
        def begin(self):
            class Context:
                def __enter__(self):
                    return object()

                def __exit__(self, *_):
                    pass

            return Context()

    result = search_service.products(Engine(), "sample", False, page, "rank", None, None)
    assert result == {"items": [{"id": 42, "name": "sample", "stock": 7}], "total": 1}


def test_elasticsearch_rejects_partial_results(monkeypatch):
    page = SimpleNamespace(offset=0, page_size=10)
    monkeypatch.setenv("ELASTICSEARCH_PRODUCT_INDEX", "products")
    monkeypatch.setattr(repository, "es_request", lambda: lambda *args: {
        "timed_out": False, "_shards": {"failed": 1}, "hits": {"total": {"relation": "eq", "value": 0}, "hits": []}
    })
    with pytest.raises(repository.SearchUnavailable):
        repository.search_products("sample", False, page, "rank", None, None)
