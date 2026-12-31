import pytest
from sqlalchemy import text

from app.main import app
from common.database.dependencies import get_db_engine


def test_stock_is_cast_to_integer_for_mariadb():
    # MariaDB의 COALESCE(INT UNSIGNED, 0)는 DECIMAL이라 JSON에 "456"처럼 문자열로 나간다.
    # SQLite 테스트로는 재현되지 않으므로 SQL에 CAST가 있는지 확인한다.
    import inspect
    from common.product_queries import PRODUCT_SELECT
    from services.product.repositories import catalog_repository
    assert "CAST(COALESCE(st.quantity,0) AS UNSIGNED) AS stock" in PRODUCT_SELECT
    assert "AS UNSIGNED) AS stock" in inspect.getsource(catalog_repository.read_stats)


def test_products_include_rating_as_integer_percent(client, catalog_engine):
    from common.product_queries import PRODUCT_SELECT
    # MariaDB DECIMAL은 JSON 문자열이 되므로 반올림한 정수로 보낸다.
    assert "CAST(ROUND(rating_pct) AS UNSIGNED) AS rating" in PRODUCT_SELECT
    with catalog_engine.begin() as conn:
        from common.product_queries import read_products
        products = {p["id"]: p for p in read_products(conn, [1, 2, 3])}
    assert (products[1]["rating"], products[2]["rating"], products[3]["rating"]) == (92, None, 80)


def test_sql_only_reviews_are_newest_first_with_masked_author(client, catalog_engine, monkeypatch):
    for key in ("MONGO_HOST", "MONGO_DB", "MONGO_USER", "MONGO_PASSWORD", "MONGO_COLLECTION", "MONGO_DETAIL_COLLECTION"):
        monkeypatch.delenv(key, raising=False)
    response = client.get("/api/v1/user/products/1/reviews")
    assert response.status_code == 200
    data = response.json()["data"]
    assert (data["total"], data["average"]) == (2, 4.5)
    assert [(r["id"], r["author"], r["stars"], r["body"]) for r in data["items"]] == [
        (2, "회원***", 4, "무난해요"), (1, "al***", 5, "촉촉해요")]
    # 공개 응답에는 회원 ID·주문번호·이메일이 없다.
    assert not {"email", "user_id", "order_id"} & set(data["items"][0])
    page = client.get("/api/v1/user/products/1/reviews", params={"limit": 1, "offset": 1}).json()["data"]
    assert [r["body"] for r in page["items"]] == ["촉촉해요"] and page["total"] == 2
    empty = client.get("/api/v1/user/products/2/reviews").json()["data"]
    assert empty == {"total": 0, "average": None, "items": []}


@pytest.mark.parametrize("mode", ["snapshot", "cdc", "incomplete"])
def test_review_store_failure_returns_503_without_sql(client, monkeypatch, mode):
    from unittest.mock import Mock
    from pymongo.errors import ServerSelectionTimeoutError
    from services.product.repositories import mongo_product_repository as mongo

    app.dependency_overrides[get_db_engine] = lambda: object()  # SQL fallback would fail.
    monkeypatch.setenv("MONGO_DETAIL_COLLECTION", "details" if mode == "snapshot" else "")
    if mode == "incomplete":
        monkeypatch.delenv("MONGO_HOST", raising=False)
        monkeypatch.setenv("MONGO_DB", "umni")
        # An incomplete connection must fail before any SQL fallback.
    else:
        reviews = Mock()
        monkeypatch.setenv("MONGO_HOST", "test-mongo")
        reviews.aggregate.side_effect = ServerSelectionTimeoutError("offline")
        monkeypatch.setattr(mongo, "cdc_database", lambda: {"cdc_shop_review": reviews})
    assert client.get("/api/v1/user/products/1/reviews").status_code == 503


def test_product_questions_show_only_public_ones(client, catalog_engine):
    data = client.get("/api/v1/user/products/1/questions").json()["data"]
    assert data["total"] == 1
    [item] = data["items"]
    assert (item["title"], item["answer"], item["author"]) == ("공개 질문", "하루 두 번", "회원***")
    assert "email" not in item and "user_id" not in item


@pytest.mark.parametrize("path", ["/api/v1/user/products/0/reviews", "/api/v1/user/products/1/questions?limit=51",
                                  "/api/v1/user/products/1/reviews?offset=-1"])
def test_product_board_rejects_invalid_paging(client, path):
    assert client.get(path).status_code == 422


def test_same_time_and_text_reviews_stay_separate(client, catalog_engine):
    # 같은 시각·같은 내용·같은 가림 결과여도 리뷰 번호로 구분된다.
    with catalog_engine.begin() as conn:
        conn.execute(text("""INSERT INTO reviews VALUES
            ('2026-12-05 10:00:00', 1, 21, 3, 5, '좋아요', 10), ('2026-12-05 10:00:00', 3, 22, 3, 5, '좋아요', 11)"""))
    items = client.get("/api/v1/user/products/3/reviews").json()["data"]["items"]
    assert [r["id"] for r in items] == [11, 10]


@pytest.mark.parametrize("email, shown", [
    ("a@example.com", "회원***"), ("@example.com", "회원***"), (None, "회원***"),
    ("ab@example.com", "a***"), ("abc@example.com", "a***"), ("abcd@example.com", "ab***"), ("alice@example.com", "al***"),
])
def test_mask_author_shows_at_most_two_letters_and_never_whole_short_id(email, shown):
    from services.product.repositories.catalog_repository import mask_author
    assert mask_author(email) == shown


def test_snapshot_export_preserves_public_board(catalog_engine):
    from scripts.snapshot_product_details import snapshot

    with catalog_engine.connect() as connection:
        details, catalog = snapshot(connection, include_examples=True)
    assert catalog["stores"] and details[1]["store_stock"]["ST-1"] == 50
    assert details[1]["examples"]["review"]["body"]
    reviews = details[1]["review_board"]
    assert reviews["total"] == len(reviews["items"])
    assert all("@" not in item["author"] for item in reviews["items"])
    assert details[1]["question_board"]["total"] == 1


@pytest.mark.parametrize("detail_collection", ["", "test_details"])
def test_reviews_use_cdc_in_both_detail_modes(client, monkeypatch, detail_collection):
    from unittest.mock import Mock
    from services.product.repositories import mongo_product_repository as mongo
    from services.product.services import catalog_service as service

    for key in mongo.MONGO_CONNECTION_KEYS:
        monkeypatch.setenv(key, "test")
    monkeypatch.setenv("MONGO_DETAIL_COLLECTION", detail_collection)
    app.dependency_overrides[get_db_engine] = lambda: object()
    base = "/api/v1/user/products"
    reviews = Mock()
    reviews.aggregate.return_value = iter([{"total": 12, "average": 4.25}])
    cursor = reviews.find.return_value
    cursor.sort.return_value.skip.return_value.limit.return_value = [
        {"review_id": 99, "created_at": "2026-12-28T12:00:00Z", "stars": 5, "body": "CDC 리뷰"}
    ]
    monkeypatch.setattr(mongo, "cdc_database", lambda: {"cdc_shop_review": reviews})
    spy = Mock(wraps=mongo.read_cdc_reviews)
    monkeypatch.setattr(service, "read_cdc_reviews", spy)
    result = client.get(base + "/1/reviews?offset=10&limit=1").json()["data"]
    spy.assert_called_once_with(1, 1, 10)
    assert result == {"total": 12, "average": 4.2, "items": [
        {"id": 99, "date": "2026-12-28T12:00:00Z", "stars": 5, "body": "CDC 리뷰", "author": "회원***"}]}
    assert reviews.aggregate.call_args.args[0][0] == {"$match": {"_id.product_id": 1}}
    assert reviews.find.call_args.args[0] == {"_id.product_id": 1}
    cursor.sort.assert_called_once_with([("created_at", -1), ("review_id", -1)])
    cursor.sort.return_value.skip.assert_called_once_with(10)
    cursor.sort.return_value.skip.return_value.limit.assert_called_once_with(1)


@pytest.fixture
def cdc(monkeypatch):
    from unittest.mock import MagicMock

    from bson.decimal128 import Decimal128
    from bson.int64 import Int64

    from services.product.repositories import mongo_product_repository as mongo

    collections = {name: MagicMock() for name in (
        "cdc_shop_product", "cdc_shop_product_disclosure", "cdc_shop_product_question", "cdc_shop_review",
    )}
    collections["cdc_shop_product_disclosure"].find_one.return_value = None
    collections["cdc_shop_product"].find_one.return_value = {
        "_id": {"product_id": Int64(101)}, "category_id": Int64(103),
        "brand_name": "CDC brand", "product_name": "CDC product",
        "list_price": Int64(20000), "sale_price": Int64(15000), "rating_pct": Decimal128("92.50"),
        "review_count": 12, "review_count_capped": 1, "detail_image_urls": ["/product-detail-images/example.png"],
    }
    collections["cdc_shop_review"].count_documents.return_value = 2
    monkeypatch.setenv("MONGO_HOST", "test")
    monkeypatch.setenv("MONGO_DETAIL_COLLECTION", "ignored_legacy_snapshot")
    monkeypatch.setattr(mongo, "cdc_database", lambda: collections)
    app.dependency_overrides[get_db_engine] = lambda: object()  # SQL queries would fail.
    return collections


DETAIL_URL = "/api/v1/user/products/101/stats"


@pytest.mark.parametrize("origin", [None, "GENERATED", "ADMIN"])
def test_cdc_product_reads_disclosure_from_mongo_without_sql(client, cdc, origin):
    disclosures = cdc["cdc_shop_product_disclosure"]
    if origin is not None:
        disclosures.find_one.return_value = {"ingredients": "정제수, 글리세린", "origin": origin}

    data = client.get(DETAIL_URL).json()["data"]
    assert data["product"]["id"] == 101
    assert (data["product"]["name"], data["product"]["price"], data["product"]["rating"]) == ("CDC product", 15000, 93)
    assert data["detail_image_urls"] == ["/product-detail-images/example.png"]
    assert data["reviews"] == 14 and data["reviews_capped"] is True
    assert disclosures.find_one.call_args.args[0] == {"_id": {"product_id": 101}}
    assert disclosures.find_one.call_args.args[1]["_id"] == 0
    if origin is None:
        assert data["disclosure"] is None
    else:
        assert data["disclosure"]["ingredients"] == "정제수, 글리세린"
        assert data["disclosure"]["is_example"] is (origin == "GENERATED")
        assert "origin" not in data["disclosure"]
    cdc["cdc_shop_product"].find_one.assert_called_once_with({"_id": {"product_id": 101}})
    cdc["cdc_shop_review"].count_documents.assert_called_once_with({"_id.product_id": 101})


@pytest.mark.parametrize("stored", ["missing", None, []])
def test_cdc_product_assigns_detail_images_when_not_stored(client, cdc, stored):
    from services.product.repositories.detail_image_urls import detail_image_urls

    row = cdc["cdc_shop_product"].find_one.return_value
    if stored == "missing":  # CDC 재적재나 신규 등록 직후의 문서
        del row["detail_image_urls"]
    else:
        row["detail_image_urls"] = stored

    urls = client.get(DETAIL_URL).json()["data"]["detail_image_urls"]
    assert urls and urls == detail_image_urls(101)


@pytest.mark.parametrize("broken,status", [("missing", 200), ("incomplete", 503), ("offline", 503)])
def test_cdc_product_never_falls_back_to_sql(client, cdc, broken, status):
    from pymongo.errors import ServerSelectionTimeoutError

    products = cdc["cdc_shop_product"]
    if broken == "missing":
        products.find_one.return_value = None
    elif broken == "incomplete":
        del products.find_one.return_value["product_name"]
    else:
        products.find_one.side_effect = ServerSelectionTimeoutError()
    response = client.get(DETAIL_URL)
    assert response.status_code == status
    if broken == "missing":
        assert response.json()["data"] is None
    cdc["cdc_shop_product_disclosure"].find_one.assert_not_called()


def test_cdc_questions_use_public_replica_and_paginate(client, cdc):
    questions = cdc["cdc_shop_product_question"]
    questions.aggregate.return_value = iter([{"count": [{"total": 2}], "items": [
        {"_id": {"is_example": True, "question_id": 7}, "created_at": "2026-12-29",
         "title": "Example", "answer": None, "email": "unexpected@example.com"},
    ]}])
    board = client.get("/api/v1/user/products/101/questions?limit=1&offset=1").json()["data"]
    assert board["total"] == 2 and board["items"][0]["id"] == -7
    assert "email" not in board["items"][0]
    pipeline = questions.aggregate.call_args.args[0]
    assert pipeline[0]["$match"] == {"product_id": 101, "_id.is_example": {"$in": [False, True]}}
    assert pipeline[1]["$facet"]["items"][1:3] == [{"$skip": 1}, {"$limit": 1}]


def test_disclosure_only_on_matching_product_detail(client, catalog_engine):
    with catalog_engine.begin() as conn:
        conn.execute(text("""INSERT INTO product_disclosures VALUES
            (1, '80ml', '모든 피부', '36개월', '바르세요', '제조사', '판매사', '해당 없음', '대한민국',
             '정제수, 글리세린', '해당 없음', '주의사항', '보증 기준', '000-0000', 'GENERATED', '2026-12-28 07:48:55')"""))
    base = "/api/v1/user/products"
    product = client.get(base).json()["data"]["products"][0]
    match = client.get("/api/v1/user/search/products", params={"q": "독도"}).json()["data"]["items"][0]
    assert "disclosure" not in product and "disclosure" not in match
    detail = client.get(f"{base}/{match['id']}/stats").json()["data"]
    assert detail["stock"] == 7 and detail["likes"] == 1
    assert len(detail["disclosure"]) == 14
    assert detail["disclosure"]["is_example"] is True and "origin" not in detail
    assert detail["disclosure"]["ingredients"] == "정제수, 글리세린"
    assert detail["disclosure"]["volume_or_weight"] == "80ml"
    assert client.get(f"{base}/2/stats").json()["data"]["disclosure"] is None
    with catalog_engine.begin() as conn:
        conn.execute(text("UPDATE product_disclosures SET origin='ADMIN'"))
    assert client.get(f"{base}/1/stats").json()["data"]["disclosure"]["is_example"] is False
    assert client.get(f"{base}/999/stats").json()["data"] is None


def test_capped_review_count_is_flagged_in_every_product_response(client, catalog_engine):
    catalog = {p["id"]: p for p in client.get("/api/v1/user/products").json()["data"]["products"]}
    assert catalog[3]["reviews_capped"] is True and catalog[1]["reviews_capped"] is False
    assert catalog[1]["source_review_count"] == 10 and catalog[1]["reviews"] == 12
    assert catalog[2]["source_review_count"] == 0
    item = client.get("/api/v1/user/search/products", params={"q": "피지오겔"}).json()["data"]["items"][0]
    assert item["reviews_capped"] is True
    assert client.get("/api/v1/user/products/3/stats").json()["data"]["reviews_capped"] is True
    assert client.get("/api/v1/user/products/1/stats").json()["data"]["reviews_capped"] is False
    assert client.get("/api/v1/user/products/999/stats").json()["data"] is None
