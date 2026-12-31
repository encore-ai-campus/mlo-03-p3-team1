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


def test_rank_prioritizes_product_name_without_changing_explicit_sorts():
    page = SimpleNamespace(offset=0, page_size=10)
    body = repository.query_body("판테놀", True, page, "rank", None, None)
    priority, display_rank, product_id = body["sort"]

    assert priority["_script"]["script"]["params"] == {"terms": ["판테놀"]}
    assert "doc['search_name']" in priority["_script"]["script"]["source"]
    assert "doc['brand_name']" in priority["_script"]["script"]["source"]
    assert display_rank == {"display_rank": "asc"}
    assert product_id == {"product_id": "asc"}
    assert repository.query_body("판테놀", True, page, "low", None, None)["sort"] == repository.SORTS["low"]


def test_fuzzy_fallback_uses_one_edit_and_keeps_filters():
    page = SimpleNamespace(offset=0, page_size=5)
    body = repository.fuzzy_query_body("세라미이드 판테놀", True, page, "rank", 103, "라운드랩")
    fuzzy = body["query"]["bool"]

    assert [part["fuzzy"]["search_all.grams"]["fuzziness"] for part in fuzzy["must"]] == [1, 1]
    assert [part["fuzzy"]["search_name.grams"]["value"] for part in fuzzy["should"]] == ["세라미이드", "판테놀"]
    assert fuzzy["filter"] == [{"term": {"category_ids": 103}}, {"term": {"brand_name": "라운드랩"}}]
    assert body["sort"] == [{"_score": "desc"}, *repository.SORTS["rank"]]
    assert repository.fuzzy_query_body("히열", True, page, "rank", None, None) is None
    phrase = repository.fuzzy_query_body("브링그링 판테놀", True, page, "rank", None, None)
    assert [part["fuzzy"]["search_all.grams"]["value"] for part in phrase["query"]["bool"]["must"]] == ["브링그링", "판테놀"]
    mixed = repository.fuzzy_query_body("브링그링 크림", True, page, "rank", None, None)
    assert mixed["query"]["bool"]["must"][1] == {"term": {"search_all.grams": "크림"}}


def test_fuzzy_search_runs_only_after_zero_exact_hits(monkeypatch):
    page = SimpleNamespace(offset=0, page_size=5)
    monkeypatch.setenv("ELASTICSEARCH_PRODUCT_INDEX", "products")
    calls = []

    def send(method, path, body):
        calls.append(body)
        count = 0 if len(calls) == 1 else 2
        return {"timed_out": False, "_shards": {"failed": 0},
                "hits": {"total": {"relation": "eq", "value": count},
                         "hits": [] if count == 0 else [{"_source": {"product_id": 1}},
                                                       {"_source": {"product_id": 2}}]}}

    monkeypatch.setattr(repository, "es_request", lambda: send)
    monkeypatch.setattr(repository, "product_item", lambda source: {"id": source["product_id"]})
    assert repository.search_products("세라미이드", True, page, "rank", None, None) == ([{"id": 1}, {"id": 2}], 2)
    assert len(calls) == 2
    assert "filter" in calls[0]["query"]["bool"]
    assert "must" in calls[1]["query"]["bool"]

    calls.clear()
    assert repository.search_products("히열", True, page, "rank", None, None) == ([], 0)
    assert len(calls) == 1

    calls.clear()
    def exact_match(method, path, body):
        calls.append(body)
        return {"timed_out": False, "_shards": {"failed": 0},
                "hits": {"total": {"relation": "eq", "value": 1},
                         "hits": [{"_source": {"product_id": 3}}]}}

    monkeypatch.setattr(repository, "es_request", lambda: exact_match)
    assert repository.search_products("판테녈", True, page, "rank", None, None) == ([{"id": 3}], 1)
    assert len(calls) == 1
