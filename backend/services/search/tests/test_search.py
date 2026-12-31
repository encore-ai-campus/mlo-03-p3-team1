from sqlalchemy import text

from common.database.dependencies import get_db_engine
from common.search import literal_contains_pattern
from services.search.main import app
from services.search.services import search_service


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


def product_ids(client, q, **params):
    response = client.get("/api/v1/user/search/products", params={"q": q, "sort": "id", **params})
    assert response.status_code == 200
    return [item["id"] for item in response.json()["data"]["items"]]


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


def test_rank_prioritizes_product_name_before_display_rank_and_pagination(client, catalog_engine, monkeypatch):
    monkeypatch.setenv("PRODUCT_SEARCH_BACKEND", "mariadb")
    with catalog_engine.begin() as conn:
        conn.execute(text("UPDATE product_category_links SET display_rank = 10 WHERE product_id = 1"))
        conn.execute(text("INSERT INTO product_category_links VALUES (2, 103, 1)"))

    route = "/api/v1/user/search/storefront/products"
    first = client.get(route, params={"q": "크림", "page_size": 1}).json()["data"]
    second = client.get(route, params={"q": "크림", "page_size": 1, "page": 2}).json()["data"]
    assert first["total"] == second["total"] == 2
    assert [first["items"][0]["id"], second["items"][0]["id"]] == [1, 2]
    assert product_ids(client, "크림", sort="id") == [1, 2]


def test_product_search_returns_current_product_info(client, catalog_engine):
    data = client.get("/api/v1/user/search/products", params={"q": "라운드랩"}).json()["data"]
    assert data["total"] == 1
    assert data["items"] == [{
        "id": 1, "category": 103, "brand": "라운드랩", "name": "독도 수분 크림 80ml",
        "list": 20000, "price": 15000, "source_review_count": 10, "reviews": 12, "reviews_capped": False, "likes": 1,
        "image": "https://image.example/1.jpg", "flags": "쿠폰,증정", "stock": 7, "rating": 92,
        "links": [{"category": 103, "position": 1}, {"category": 1101, "position": 2}],
    }]
    # 검색 이후 DB가 바뀌면 다음 검색은 바뀐 값을 그대로 돌려준다.
    with catalog_engine.begin() as conn:
        conn.execute(text("UPDATE products SET sale_price = 12000, product_name = '독도 크림 리뉴얼' WHERE product_id = 1"))
        conn.execute(text("UPDATE warehouse_stock SET quantity = 2 WHERE warehouse_id = 'RC-1' AND product_id = 1"))
    item = client.get("/api/v1/user/search/products", params={"q": "라운드랩"}).json()["data"]["items"][0]
    assert (item["price"], item["name"], item["stock"]) == (12000, "독도 크림 리뉴얼", 6)
    # 센터 재고가 없는 상품은 품절(0)로 보낸다.
    assert client.get("/api/v1/user/search/products", params={"q": "피지오겔"}).json()["data"]["items"][0]["stock"] == 0


def test_storefront_popularity_sorts_source_reviews_before_pagination(client, catalog_engine, monkeypatch):
    monkeypatch.setenv("PRODUCT_SEARCH_BACKEND", "elasticsearch")

    with catalog_engine.begin() as conn:
        conn.execute(text("UPDATE products SET review_count = 11 WHERE product_id = 3"))

    def search(page):
        response = client.get("/api/v1/user/search/storefront/products", params={
            "q": "바디케어", "sort": "source_reviews", "page": page, "page_size": 1,
        })
        assert response.status_code == 200
        return response.json()["data"]["items"][0]

    first, second = search(1), search(2)
    assert (first["id"], first["source_review_count"], first["reviews"]) == (3, 11, 11)
    assert (second["id"], second["source_review_count"], second["reviews"]) == (1, 10, 12)

    with catalog_engine.begin() as conn:
        conn.execute(text("UPDATE products SET review_count = 10 WHERE product_id = 3"))

    assert [search(1)["id"], search(2)["id"]] == [1, 3]


def test_store_search_uses_database_stores_and_real_store_stock(client, catalog_engine):
    params = {"q": "수 원", "region": "경기", "city": "수원시", "page_size": 2, "stock_product_id": 1}
    first = client.get("/api/v1/user/search/stores", params=params).json()["data"]
    second = client.get("/api/v1/user/search/stores", params={**params, "page": 2}).json()["data"]
    # 주소의 "수원시"로 찾고, 상품 1의 매장 재고가 많은 순(ST-4 7개, ST-3 2개, ST-2 0개)으로 나눠 보낸다.
    assert (first["total"], first["items"], second["items"]) == (3, ["ST-4", "ST-3"], ["ST-2"])
    find = lambda **query: client.get("/api/v1/user/search/stores", params=query).json()["data"]["items"]
    assert find(q="강남", region="서울") == ["ST-1"]
    assert find(q="서면", region="경상") == ["ST-5"]
    assert find(q="물류") == []          # 물류센터는 매장 검색에 나오지 않는다
    assert find(q="st-") == ["ST-1", "ST-2", "ST-3", "ST-4", "ST-5"]
    assert client.get("/api/v1/user/search/faq", params={"q": "배 송 비"}).json()["data"][0][0] == "배송비는 얼마인가요?"
