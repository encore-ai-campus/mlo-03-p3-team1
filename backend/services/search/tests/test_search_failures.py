# Elasticsearch나 MariaDB에 문제가 있을 때 검색 단독 앱의 응답을 검사합니다. HTTP 연결만 가짜로 바꿉니다.
import json
from contextlib import contextmanager
from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from common.database.dependencies import get_db_engine
from services.search import elasticsearch
from services.search.main import app
from services.search.repositories import elasticsearch_product_repository

STOREFRONT = "/api/v1/user/search/storefront/products"


def product(product_id):
    return {"_source": {
        "product_id": product_id, "category_id": 103, "brand_name": "브랜드", "product_name": f"크림 {product_id}",
        "flags": None, "list_price": 2000, "sale_price": 1000, "rating_pct": None, "image_url": None,
        "product_category_links": [], "review_total": 0, "wishlist_count": 0,
        "source_review_count": 0}}


class Response(BytesIO):
    def __init__(self, status, body):
        super().__init__(json.dumps(body).encode())
        self.status = status


@pytest.fixture
def es(monkeypatch):
    """ES 응답을 정하는 함수. 상태 코드와 본문을 주거나, 연결할 때 발생할 예외를 준다."""
    for name, value in {"PRODUCT_SEARCH_BACKEND": "elasticsearch", "ELASTICSEARCH_URL": "https://es.invalid:9200",
                        "ELASTICSEARCH_USERNAME": "user", "ELASTICSEARCH_PASSWORD": "private-value",
                        "ELASTICSEARCH_PRODUCT_INDEX": "products"}.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("ELASTICSEARCH_CA_CERT", raising=False)

    def respond(status=200, body=None, error=None):
        class Connection:
            def __init__(self, *args, **kwargs):
                pass

            def request(self, *args, **kwargs):
                if error:
                    raise error

            def getresponse(self):
                return Response(status, body)

            def close(self):
                pass

        monkeypatch.setattr(elasticsearch, "HTTPSConnection", Connection)

    return respond


def found(*product_ids, timed_out=False):
    return {"timed_out": timed_out, "_shards": {"failed": 0},
            "hits": {"total": {"relation": "eq", "value": len(product_ids)}, "hits": [product(i) for i in product_ids]}}


@pytest.mark.parametrize("failure", [
    {"error": ConnectionRefusedError()},
    {"error": TimeoutError()},
    {"status": 401, "body": {"error": "private-upstream-message"}},
    {"body": found(1, timed_out=True)},
], ids=["connection", "timeout", "unauthorized", "partial"])
def test_elasticsearch_failure_only_affects_storefront_search(client, catalog_engine, es, failure):
    es(**failure)
    response = client.get(STOREFRONT, params={"q": "크림"})
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "PRODUCT_SEARCH_UNAVAILABLE"
    assert "private" not in response.text and "es.invalid" not in response.text
    # MariaDB를 쓰는 상품·매장 검색과 FAQ는 계속 동작한다.
    products = client.get("/api/v1/user/search/products", params={"q": "수분크림"})
    assert [item["id"] for item in products.json()["data"]["items"]] == [1]
    assert client.get("/api/v1/user/search/stores", params={"q": "강남"}).json()["data"]["items"] == ["ST-1"]
    assert client.get("/api/v1/user/search/faq").status_code == 200


def test_product_missing_in_mariadb_is_shown_as_out_of_stock(client, catalog_engine, es):
    es(body=found(1, 999))
    data = client.get(STOREFRONT, params={"q": "크림"}).json()["data"]
    assert data["total"] == 2
    assert [(item["id"], item["stock"]) for item in data["items"]] == [(1, 7), (999, 0)]


def test_storefront_hydrates_card_stats_when_the_new_index_excludes_them(client, catalog_engine, es):
    response = found(1)
    source = response["hits"]["hits"][0]["_source"]
    for field in ("review_total", "wishlist_count", "rating_pct"):
        del source[field]
    es(body=response)

    live = client.get(STOREFRONT, params={"q": "수분크림"})
    catalog = client.get("/api/v1/user/search/products", params={"q": "수분크림"})

    assert live.status_code == catalog.status_code == 200
    result, expected = [reply.json()["data"]["items"][0] for reply in (live, catalog)]
    for field in ("reviews", "likes", "rating", "stock"):
        assert result[field] == expected[field]


def test_storefront_popularity_uses_indexed_review_count(client, catalog_engine, es, monkeypatch):
    requests = []

    def send(method, path, body):
        requests.append(body)
        return found(3, 1)

    monkeypatch.setattr(elasticsearch_product_repository, "es_request", lambda: send)
    response = client.get(STOREFRONT, params={"q": "바디케어", "sort": "source_reviews", "page_size": 2})

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["data"]["items"]] == [3, 1]
    assert len(requests) == 1
    assert requests[0]["sort"][1:] == [
        {"source_review_count": "desc"}, {"product_id": "asc"},
    ]
    assert requests[0]["sort"][0]["_script"]["script"]["params"]["terms"] == ["바디케어"]


def test_mariadb_stock_failure_is_not_returned_as_out_of_stock(es):
    class BrokenEngine:
        @contextmanager
        def begin(self):
            raise OperationalError("SELECT", {}, Exception("private-database-message"))
            yield

    es(body=found(1))
    app.dependency_overrides[get_db_engine] = BrokenEngine
    try:
        response = TestClient(app, raise_server_exceptions=False).get(STOREFRONT, params={"q": "크림"})
    finally:
        app.dependency_overrides.clear()
    assert response.status_code == 500 and "private" not in response.text
