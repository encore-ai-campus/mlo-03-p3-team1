import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, text
from sqlalchemy.pool import StaticPool

from app.api.user.product.main import app as product_app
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
def product_client():
    with TestClient(product_app) as test_client:
        yield test_client
    product_app.dependency_overrides.clear()


def test_product_service_routes(client, product_client):
    paths = set(product_app.openapi()["paths"])
    assert paths == {
        "/health",
        "/api/v1/user/products",
        "/api/v1/user/products/stock",
        "/api/v1/user/products/{pid}/stats",
        "/api/v1/user/products/{pid}/reviews",
        "/api/v1/user/products/{pid}/questions",
    }
    assert paths.intersection(app.openapi()["paths"]) == {"/health"}
    assert client.get("/api/v1/user/products").status_code == 404
    assert product_client.get("/health").json() == {"status": "ok"}


@pytest.fixture
def catalog_engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def add_mariadb_functions(dbapi_connection, _):
        dbapi_connection.create_function("GREATEST", -1, max)

    with engine.begin() as conn:
        conn.execute(text("""CREATE TABLE product_categories (
            category_id INTEGER PRIMARY KEY, parent_id INTEGER, category_name TEXT NOT NULL,
            sort_order INTEGER NOT NULL DEFAULT 0)"""))
        conn.execute(text("""CREATE TABLE products (
            product_id INTEGER PRIMARY KEY, category_id INTEGER NOT NULL, brand_name TEXT NOT NULL,
            product_name TEXT NOT NULL, list_price INTEGER NOT NULL, sale_price INTEGER NOT NULL, flags TEXT,
            review_count INTEGER, image_url TEXT, rating_pct REAL, review_count_capped INTEGER NOT NULL DEFAULT 0)"""))
        conn.execute(text("""CREATE TABLE product_disclosures (
            product_id INTEGER PRIMARY KEY, volume_or_weight TEXT, product_specification TEXT,
            shelf_life TEXT, directions TEXT, manufacturer TEXT, responsible_seller TEXT,
            customized_seller TEXT, country_of_origin TEXT, ingredients TEXT,
            functional_cosmetic_status TEXT, precautions TEXT, quality_guarantee TEXT,
            customer_service_phone TEXT,
            origin TEXT NOT NULL DEFAULT 'GENERATED')"""))
        conn.execute(text("""CREATE TABLE product_category_links (
            product_id INTEGER, category_id INTEGER, display_rank INTEGER)"""))
        conn.execute(text("""CREATE TABLE reviews (
            created_at TEXT, user_id INTEGER, order_id INTEGER, product_id INTEGER, stars INTEGER, body TEXT,
            review_id INTEGER PRIMARY KEY)"""))
        conn.execute(text("CREATE TABLE users (user_id INTEGER PRIMARY KEY, email TEXT)"))
        conn.execute(text("""CREATE TABLE inquiries (
            inquiry_id INTEGER PRIMARY KEY, created_at TEXT, user_id INTEGER, product_id INTEGER, category TEXT,
            title TEXT, body TEXT, answer TEXT, answered_at TEXT, is_public INTEGER NOT NULL DEFAULT 0)"""))
        conn.execute(text("CREATE TABLE wishlists (product_id INTEGER)"))
        # 온라인 재고는 물류센터 재고 합계다. 매장(ST-1) 재고는 온라인 재고에 들어가지 않는다.
        conn.execute(text("""CREATE TABLE warehouse (warehouse_id TEXT PRIMARY KEY, name TEXT, facility_type TEXT,
            region_id INTEGER, address TEXT, latitude REAL, longitude REAL)"""))
        conn.execute(text("""INSERT INTO warehouse VALUES
            ('DC-1', '중앙', '중앙 물류센터', 1, '경기도 이천시', 37.2, 127.4),
            ('RC-1', '지역', '지역 물류센터', 1, '경기도 용인시', 37.2, 127.1),
            ('ST-1', '올리브영 강남점', '오프라인 매장', 1, '서울특별시 강남구 강남대로 1', 37.5, 127.0),
            ('ST-2', '올리브영 수원역점', '오프라인 매장', 1, '경기도 수원시 팔달구 덕영대로 1', 37.26, 127.0),
            ('ST-3', '올리브영 영통점', '오프라인 매장', 1, '경기도 수원시 영통구 봉영로 1', 37.25, 127.07),
            ('ST-4', '올리브영 수원 인계점', '오프라인 매장', 1, '경기도 수원시 팔달구 효원로 1', 37.26, 127.03),
            ('ST-5', '올리브영 부산서면점', '오프라인 매장', 4, '부산광역시 부산진구 중앙대로 1', 35.15, 129.05)"""))
        conn.execute(text("CREATE TABLE warehouse_stock (warehouse_id TEXT, product_id INTEGER, quantity INTEGER)"))
        conn.execute(text("""INSERT INTO warehouse_stock VALUES
            ('DC-1', 1, 4), ('RC-1', 1, 3), ('ST-1', 1, 50), ('ST-1', 2, 9), ('ST-3', 1, 2), ('ST-4', 1, 7)"""))
        conn.execute(text("""INSERT INTO product_categories (category_id, parent_id, category_name) VALUES
            (100, NULL, '스킨케어'), (103, 100, '크림'), (1100, NULL, '더모 코스메틱'), (1101, 1100, '바디케어')"""))
        conn.execute(text("""INSERT INTO products VALUES
            (1, 103, '라운드랩', '독도 수분 크림 80ml', 20000, 15000, '쿠폰,증정', 10, 'https://image.example/1.jpg', 92.4, 0),
            (2, 103, 'Torriden', 'DIVE-IN 세럼 100%_A', 20000, 20000, NULL, NULL, NULL, NULL, 0),
            (3, 1101, '피지오겔', '데일리 바디 로션', 18000, 9000, '오늘드림', 999, NULL, 80, 1)"""))
        conn.execute(text("INSERT INTO users VALUES (1, 'alice@example.com'), (2, 'b@example.com'), (3, 'bob@example.com')"))
        conn.execute(text("""INSERT INTO reviews VALUES
            ('2026-12-01 10:00:00', 1, 11, 1, 5, '촉촉해요', 1), ('2026-12-03 09:00:00', 2, 12, 1, 4, '무난해요', 2)"""))
        conn.execute(text("""INSERT INTO inquiries VALUES
            (1, '2026-12-01', 1, 1, '성분', '비공개 질문', '내용1', NULL, NULL, 0),
            (2, '2026-12-02', 2, 1, '사용법', '공개 질문', '내용2', '하루 두 번', '2026-12-03', 1),
            (3, '2026-12-02', 1, NULL, '배송', '1:1 문의', '내용3', NULL, NULL, 0)"""))
        conn.execute(text("INSERT INTO wishlists VALUES (1)"))
        conn.execute(text("INSERT INTO product_category_links VALUES (1, 103, 1), (1, 1101, 2), (3, 1101, 1)"))
    app.dependency_overrides[get_db_engine] = lambda: engine
    product_app.dependency_overrides[get_db_engine] = lambda: engine
    yield engine
    product_app.dependency_overrides.clear()
    engine.dispose()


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


def test_product_search_returns_current_product_info(client, catalog_engine):
    data = client.get("/api/v1/user/search/products", params={"q": "라운드랩"}).json()["data"]
    assert data["total"] == 1
    assert data["items"] == [{
        "id": 1, "category": 103, "brand": "라운드랩", "name": "독도 수분 크림 80ml",
        "list": 20000, "price": 15000, "reviews": 12, "reviews_capped": False, "likes": 1,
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


class RecordedResult:
    def __init__(self, rows):
        self.rows = rows

    def scalar_one(self):
        return self.rows

    def mappings(self):
        return self

    def all(self):
        return self.rows

    def __iter__(self):
        return iter(self.rows)


class RecordingConnection:
    # 주문 검색 SQL은 MariaDB 전용 함수(DATE_ADD ... INTERVAL, LPAD)를 써서 SQLite로 실행할 수 없다.
    # 실행된 SQL과 파라미터를 기록하고 SQL 종류별로 준비한 결과를 돌려준다.
    def __init__(self):
        self.calls = []

    def execute(self, statement, params):
        sql = str(statement)
        self.calls.append((sql, params))
        if sql.lstrip().startswith("SELECT COUNT(*)"):
            return RecordedResult(1)
        if "FROM orders o" in sql:
            return RecordedResult([{"id": 7, "date": "2026-12-21", "stage": 0, "amount": 15000, "claim_type": None}])
        if "FROM order_payments" in sql:
            return RecordedResult([{"order_id": 7, "method": "카드", "approval": "A1B2C3D4E5F6",
                                    "paid_at": "2026-12-21", "refunded_at": None}])
        if "FROM order_items" in sql:
            return RecordedResult([(7, 1, 2, 15000), (7, 404, 1, 1000)])
        if "FROM product_category_links" in sql:
            return RecordedResult([{"id": 1, "category": 103, "position": 1}])
        if "FROM products" in sql:
            return RecordedResult([{"id": 1, "category": 103, "brand": "라운드랩", "name": "독도 크림", "reviews_capped": 0}])
        raise AssertionError(sql)


def test_order_search_matches_every_word_and_returns_product_info():
    from app.repositories.member_repository import Members
    from app.schemas.user.member import OrderSearch

    connection = RecordingConnection()
    repo = Members(connection)
    repo.uid = 3
    result = repo.search_order_ids(OrderSearch(keyword="라운드 랩 독도%"))
    sql, params = connection.calls[0]
    assert (params["keyword"], params["word0"], params["word1"], params["word2"]) == (
        "라운드 랩 독도%", "%라운드%", "%랩%", "%독도!%%")
    assert "LIKE :word2 ESCAPE '!'" in sql and "CONCAT_WS('', p.brand_name, p.product_name)" in sql
    order = result["items"][0]
    assert result["total"] == 1 and order["items"] == {1: 2, 404: 1}
    assert order["payment"] == {"method": "카드", "approval": "A1B2C3D4E5F6",
                                "paid_at": "2026-12-21", "refunded_at": None}
    # 상품 테이블에 없는 상품(404)은 상품 정보 없이 주문 품목만 남는다.
    assert order["products"] == [{"id": 1, "category": 103, "brand": "라운드랩", "name": "독도 크림", "reviews_capped": False,
                                  "links": [{"category": 103, "position": 1}]}]


def test_order_search_without_keyword_skips_word_conditions():
    from app.repositories.member_repository import Members
    from app.schemas.user.member import OrderSearch

    connection = RecordingConnection()
    repo = Members(connection)
    repo.uid = 3
    repo.search_order_ids(OrderSearch())
    sql, params = connection.calls[0]
    assert ":word0" not in sql and "word0" not in params


def test_stock_is_cast_to_integer_for_mariadb():
    # MariaDB의 COALESCE(INT UNSIGNED, 0)는 DECIMAL이라 JSON에 "456"처럼 문자열로 나간다.
    # SQLite 테스트로는 재현되지 않으므로 SQL에 CAST가 있는지 확인한다.
    import inspect
    from app.repositories import catalog_repository
    assert "CAST(COALESCE(st.quantity,0) AS UNSIGNED) AS stock" in catalog_repository.PRODUCT_SELECT
    assert "AS UNSIGNED) AS stock" in inspect.getsource(catalog_repository.read_stats)


def test_product_stock_returns_current_stock_for_requested_ids(product_client, catalog_engine):
    response = product_client.get("/api/v1/user/products/stock", params={"ids": "1,2,3,999,1"})
    assert response.status_code == 200
    # 매장 재고만 있는 상품(2)과 재고 행이 없는 상품(3)은 0, 없는 상품(999)은 빠진다. JSON 키는 문자열이다.
    assert response.json()["data"] == {"1": 7, "2": 0, "3": 0}
    with catalog_engine.begin() as conn:
        conn.execute(text("UPDATE warehouse_stock SET quantity = 0 WHERE warehouse_id = 'DC-1' AND product_id = 1"))
        conn.execute(text("UPDATE warehouse_stock SET quantity = 2 WHERE warehouse_id = 'RC-1' AND product_id = 1"))
    assert product_client.get("/api/v1/user/products/stock", params={"ids": "1"}).json()["data"] == {"1": 2}


@pytest.mark.parametrize("ids", ["", "0", "1,,2", "a", "1;2", ",".join(["1"] * 101)])
def test_product_stock_rejects_invalid_or_too_many_ids(product_client, ids):
    assert product_client.get("/api/v1/user/products/stock", params={"ids": ids}).status_code == 422


def test_products_include_rating_as_integer_percent(client, catalog_engine):
    from app.repositories.catalog_repository import PRODUCT_SELECT
    # MariaDB DECIMAL은 JSON 문자열이 되므로 반올림한 정수로 보낸다.
    assert "CAST(ROUND(rating_pct) AS UNSIGNED) AS rating" in PRODUCT_SELECT
    with catalog_engine.begin() as conn:
        from app.repositories.catalog_repository import read_products
        products = {p["id"]: p for p in read_products(conn, [1, 2, 3])}
    assert (products[1]["rating"], products[2]["rating"], products[3]["rating"]) == (92, None, 80)


def test_product_reviews_are_newest_first_with_masked_author(product_client, catalog_engine):
    response = product_client.get("/api/v1/user/products/1/reviews")
    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["total"], data["average"]) == (2, 4.5)
    assert [(r["id"], r["author"], r["stars"], r["body"]) for r in data["items"]] == [
        (2, "회원***", 4, "무난해요"), (1, "al***", 5, "촉촉해요")]
    # 공개 응답에는 회원 ID·주문번호·이메일이 없다.
    assert not {"email", "user_id", "order_id"} & set(data["items"][0])
    page = product_client.get("/api/v1/user/products/1/reviews", params={"limit": 1, "offset": 1}).json()["data"]
    assert [r["body"] for r in page["items"]] == ["촉촉해요"] and page["total"] == 2
    empty = product_client.get("/api/v1/user/products/2/reviews").json()["data"]
    assert empty == {"total": 0, "average": None, "items": []}


def test_product_questions_show_only_public_ones(product_client, catalog_engine):
    data = product_client.get("/api/v1/user/products/1/questions").json()["data"]
    assert data["total"] == 1
    [item] = data["items"]
    assert (item["title"], item["answer"], item["author"]) == ("공개 질문", "하루 두 번", "회원***")
    assert "email" not in item and "user_id" not in item


@pytest.mark.parametrize("path", ["/api/v1/user/products/0/reviews", "/api/v1/user/products/1/questions?limit=51",
                                  "/api/v1/user/products/1/reviews?offset=-1"])
def test_product_board_rejects_invalid_paging(product_client, path):
    assert product_client.get(path).status_code == 422



def test_same_time_and_text_reviews_stay_separate(product_client, catalog_engine):
    # 같은 시각·같은 내용·같은 가림 결과여도 리뷰 번호로 구분된다.
    with catalog_engine.begin() as conn:
        conn.execute(text("""INSERT INTO reviews VALUES
            ('2026-12-05 10:00:00', 1, 21, 3, 5, '좋아요', 10), ('2026-12-05 10:00:00', 3, 22, 3, 5, '좋아요', 11)"""))
    items = product_client.get("/api/v1/user/products/3/reviews").json()["data"]["items"]
    assert [r["id"] for r in items] == [11, 10]


@pytest.mark.parametrize("email, shown", [
    ("a@example.com", "회원***"), ("@example.com", "회원***"), (None, "회원***"),
    ("ab@example.com", "a***"), ("abc@example.com", "a***"), ("abcd@example.com", "ab***"), ("alice@example.com", "al***"),
])
def test_mask_author_shows_at_most_two_letters_and_never_whole_short_id(email, shown):
    from app.repositories.catalog_repository import mask_author
    assert mask_author(email) == shown


def test_snapshot_detail_never_uses_sql(client, product_client, catalog_engine, monkeypatch):
    from unittest.mock import Mock
    from pymongo.errors import ServerSelectionTimeoutError
    from app.repositories import mongo_product_repository as mongo
    from scripts.snapshot_product_details import snapshot

    with catalog_engine.connect() as connection:
        details, catalog = snapshot(connection, include_examples=True)
    docs = {**details, "catalog": catalog}
    collection = Mock()
    collection.find_one.side_effect = lambda query, projection: (
        {"snapshot": docs[query["_id"]].copy()} if query["_id"] in docs else None
    )
    monkeypatch.setenv("MONGO_DETAIL_COLLECTION", "test_details")
    monkeypatch.setattr(mongo, "snapshot_collection", lambda: collection)
    app.dependency_overrides[get_db_engine] = lambda: object()  # SQL 호출 시 실패
    product_app.dependency_overrides[get_db_engine] = lambda: object()
    base = "/api/v1/user/products"
    assert client.get("/api/v1/user/auth/session").json()["data"] is None
    assert product_client.get(base + "?detail=true").json()["data"]["stores"]
    collection.reset_mock()
    data = product_client.get(base + "/1/stats").json()["data"]
    assert collection.find_one.call_count == 1
    assert data["product"]["id"] == 1 and data["category"]["parent"] == "스킨케어"
    assert data["stock"] == 7 and data["store_stock"]["ST-1"] == 50
    assert data["likes"] == 1 and data["examples"]["review"]["body"]
    assert data["review_board"]["total"] == len(data["review_board"]["items"])
    assert all("@" not in item["author"] for item in data["review_board"]["items"])
    assert data["question_board"]["total"] == 1
    for kind in ("reviews", "questions"):
        assert product_client.get(base + "/1/" + kind).json()["data"] == data[kind[:-1] + "_board"]
    assert product_client.get(base + "/999/stats").json()["data"] is None
    collection.find_one.side_effect = ServerSelectionTimeoutError()
    assert product_client.get(base + "/1/stats").status_code == 503


def test_mongo_product_detail_and_fallback(product_client, catalog_engine, monkeypatch):
    from unittest.mock import Mock
    from pymongo.errors import ServerSelectionTimeoutError
    from app.repositories import mongo_product_repository as mongo

    collection = Mock()
    monkeypatch.setattr(mongo, "product_collection", lambda: collection)
    with catalog_engine.begin() as conn:
        conn.execute(text("INSERT INTO product_disclosures (product_id, ingredients) VALUES (1, '기존 성분')"))
    event = {
        "product_id": 1, "brand_name": "브랜드", "product_name": "상세 상품",
        "sale_price": 15000, "list_price": 20000, "image_url": None,
        "disclosure": {key: "상세 값" for key in mongo.DISCLOSURE_FIELDS},
    }
    collection.find_one.return_value = {"value": event, "headers": ["internal"]}
    url = "/api/v1/user/products/1/stats"
    data = product_client.get(url).json()["data"]
    assert collection.find_one.call_args.args[0] == {"topic": "add_product", "value.product_id": 1}
    assert collection.find_one.call_args.kwargs["sort"][0] == ("consumed_at", -1)
    assert data["product"]["name"] == "상세 상품" and "headers" not in data
    assert data["disclosure"]["ingredients"] == "상세 값" and data["disclosure"]["is_example"]
    assert data["stock"] == 7 and data["likes"] == 1
    collection.find_one.side_effect = [None, {"value": {"product_id": 1}}, ServerSelectionTimeoutError()]
    for _ in range(3):
        fallback = product_client.get(url).json()["data"]
        assert "product" not in fallback and fallback["disclosure"]["ingredients"] == "기존 성분"


def test_disclosure_only_on_matching_product_detail(client, product_client, catalog_engine):
    with catalog_engine.begin() as conn:
        conn.execute(text("""INSERT INTO product_disclosures VALUES
            (1, '80ml', '모든 피부', '36개월', '바르세요', '제조사', '판매사', '해당 없음', '대한민국',
             '정제수, 글리세린', '해당 없음', '주의사항', '보증 기준', '000-0000', 'GENERATED')"""))
    base = "/api/v1/user/products"
    product = product_client.get(base).json()["data"]["products"][0]
    match = client.get("/api/v1/user/search/products", params={"q": "독도"}).json()["data"]["items"][0]
    assert "disclosure" not in product and "disclosure" not in match
    detail = product_client.get(f"{base}/{match['id']}/stats").json()["data"]
    assert detail["stock"] == 7 and detail["likes"] == 1
    assert len(detail["disclosure"]) == 14
    assert detail["disclosure"]["is_example"] is True and "origin" not in detail
    assert detail["disclosure"]["ingredients"] == "정제수, 글리세린"
    assert detail["disclosure"]["volume_or_weight"] == "80ml"
    assert product_client.get(f"{base}/2/stats").json()["data"]["disclosure"] is None
    with catalog_engine.begin() as conn:
        conn.execute(text("UPDATE product_disclosures SET origin='ADMIN'"))
    assert product_client.get(f"{base}/1/stats").json()["data"]["disclosure"]["is_example"] is False
    assert product_client.get(f"{base}/999/stats").json()["data"] is None


def test_capped_review_count_is_flagged_in_every_product_response(client, product_client, catalog_engine):
    catalog = {p["id"]: p for p in product_client.get("/api/v1/user/products").json()["data"]["products"]}
    assert catalog[3]["reviews_capped"] is True and catalog[1]["reviews_capped"] is False
    item = client.get("/api/v1/user/search/products", params={"q": "피지오겔"}).json()["data"]["items"][0]
    assert item["reviews_capped"] is True
    assert product_client.get("/api/v1/user/products/3/stats").json()["data"]["reviews_capped"] is True
    assert product_client.get("/api/v1/user/products/1/stats").json()["data"]["reviews_capped"] is False
    assert product_client.get("/api/v1/user/products/999/stats").json()["data"] is None
