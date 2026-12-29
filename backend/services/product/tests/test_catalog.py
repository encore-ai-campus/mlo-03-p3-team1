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
        monkeypatch.setattr(mongo, "product_collection", lambda: None)
    else:
        reviews = Mock()
        monkeypatch.setenv("MONGO_HOST", "test-mongo")
        reviews.aggregate.side_effect = ServerSelectionTimeoutError("offline")
        monkeypatch.setattr(mongo, "product_collection", lambda: Mock(database={"reviews_cdc": reviews}))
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


def test_snapshot_detail_never_uses_sql(client, catalog_engine, monkeypatch):
    from unittest.mock import Mock
    from pymongo.errors import ServerSelectionTimeoutError
    from services.product.repositories import mongo_product_repository as mongo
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
    base = "/api/v1/user/products"
    assert client.get("/api/v1/user/auth/session").json()["data"] is None
    assert client.get(base + "?detail=true").json()["data"]["stores"]
    collection.reset_mock()
    data = client.get(base + "/1/stats").json()["data"]
    assert collection.find_one.call_count == 1
    assert data["product"]["id"] == 1 and data["category"]["parent"] == "스킨케어"
    assert data["stock"] == 7 and data["store_stock"]["ST-1"] == 50
    assert data["likes"] == 1 and data["examples"]["review"]["body"]
    assert data["review_board"]["total"] == len(data["review_board"]["items"])
    assert all("@" not in item["author"] for item in data["review_board"]["items"])
    assert data["question_board"]["total"] == 1
    assert client.get(base + "/1/questions").json()["data"] == data["question_board"]
    assert client.get(base + "/999/stats").json()["data"] is None
    collection.find_one.side_effect = ServerSelectionTimeoutError()
    assert client.get(base + "/1/stats").status_code == 503


@pytest.mark.parametrize("detail_collection", ["", "test_details"])
def test_reviews_use_cdc_in_both_detail_modes(client, monkeypatch, detail_collection):
    from unittest.mock import Mock
    from services.product.repositories import mongo_product_repository as mongo
    from services.product.services import catalog_service as service

    for key in mongo.MONGO_CONNECTION_KEYS:
        monkeypatch.setenv(key, "test")
    monkeypatch.setenv("MONGO_DETAIL_COLLECTION", detail_collection)
    snapshot_read = Mock(return_value={"review_board": {"total": 1, "items": [{"id": 42}]}})
    monkeypatch.setattr(service, "read_snapshot", snapshot_read)
    app.dependency_overrides[get_db_engine] = lambda: object()
    base = "/api/v1/user/products"
    reviews = Mock()
    reviews.aggregate.return_value = iter([{"total": 12, "average": 4.25}])
    cursor = reviews.find.return_value
    cursor.sort.return_value.skip.return_value.limit.return_value = [
        {"review_id": 99, "created_at": "2026-12-28T12:00:00Z", "stars": 5, "body": "CDC 리뷰"}
    ]
    monkeypatch.setattr(mongo, "product_collection", lambda: Mock(database={"reviews_cdc": reviews}))
    spy = Mock(wraps=mongo.read_cdc_reviews)
    monkeypatch.setattr(service, "read_cdc_reviews", spy)
    result = client.get(base + "/1/reviews?offset=10&limit=1").json()["data"]
    spy.assert_called_once_with(1, 1, 10)
    snapshot_read.assert_not_called()
    assert result != snapshot_read.return_value["review_board"]
    assert result == {"total": 12, "average": 4.2, "items": [
        {"id": 99, "date": "2026-12-28T12:00:00Z", "stars": 5, "body": "CDC 리뷰", "author": "회원***"}]}
    assert reviews.aggregate.call_args.args[0][0] == {"$match": {"_id.product_id": 1}}
    assert reviews.find.call_args.args[0] == {"_id.product_id": 1}
    cursor.sort.assert_called_once_with([("created_at", -1), ("review_id", -1)])
    cursor.sort.return_value.skip.assert_called_once_with(10)
    cursor.sort.return_value.skip.return_value.limit.assert_called_once_with(1)


@pytest.fixture
def cdc(monkeypatch, catalog_engine):
    """Debezium Sink가 저장하는 형식의 상품·고시 문서. 실제 MongoDB와 같은 숫자 타입을 쓴다."""
    from unittest.mock import MagicMock
    from bson.decimal128 import Decimal128
    from bson.int64 import Int64
    from services.product.repositories import mongo_product_repository as mongo

    with catalog_engine.begin() as conn:
        conn.execute(text("INSERT INTO product_disclosures (product_id, ingredients) VALUES (1, '기존 성분')"))
    key = {"product_id": Int64(1)}
    rows = {
        "product_cdc": {
            "_id": key, "category_id": Int64(103), "brand_name": "브랜드", "product_name": "상세 상품",
            "list_price": Int64(20000), "sale_price": Int64(15000), "rating_pct": Decimal128("92.50"),
            "flags": None, "image_url": None, "source_goods_no": "internal",
        },
        "product_disclosure_cdc": {"_id": key, "origin": "ADMIN", **dict.fromkeys(mongo.DISCLOSURE_FIELDS, "상세 값")},
    }
    collections = {name: MagicMock() for name in rows}
    for name, collection in collections.items():
        collection.find_one.side_effect = lambda query, name=name: (
            rows[name] if query == {"_id": {"product_id": 1}} else None)
    events = MagicMock(database=collections)
    monkeypatch.delenv("MONGO_DETAIL_COLLECTION", raising=False)
    monkeypatch.setattr(mongo, "product_collection", lambda: events)
    return rows, collections


DETAIL_URL = "/api/v1/user/products/1/stats"


def test_cdc_product_and_disclosure_with_live_stock(client, cdc):
    data = client.get(DETAIL_URL).json()["data"]
    assert data["product"] == {
        "id": 1, "category": 103, "name": "상세 상품", "brand": "브랜드", "list": 20000, "price": 15000,
        "image": None, "flags": None, "rating": 93,
    }
    # 고시 내용은 MongoDB, 예시 여부·재고·찜은 MariaDB 값이다.
    assert data["disclosure"]["ingredients"] == "상세 값" and data["disclosure"]["is_example"] is True
    assert "origin" not in data["disclosure"] and len(data["disclosure"]) == 14
    assert data["stock"] == 7 and data["likes"] == 1
    assert client.get("/api/v1/user/products/999/stats").json()["data"] is None


def test_cdc_without_disclosure_reads_it_from_mariadb(client, cdc):
    rows, _ = cdc
    for disclosure in (None, {"_id": {"product_id": 1}, "ingredients": "일부만 있음"}):
        rows["product_disclosure_cdc"] = disclosure
        data = client.get(DETAIL_URL).json()["data"]
        assert data["product"]["name"] == "상세 상품" and data["disclosure"]["ingredients"] == "기존 성분"


def test_cdc_deleted_in_mariadb_is_not_shown(client, cdc, catalog_engine):
    # 삭제가 MongoDB에 늦게 반영돼도 원본에 없는 고시와 상품은 보여 주지 않는다.
    with catalog_engine.begin() as conn:
        conn.execute(text("DELETE FROM product_disclosures"))
    assert client.get(DETAIL_URL).json()["data"]["disclosure"] is None
    with catalog_engine.begin() as conn:
        conn.execute(text("DELETE FROM products WHERE product_id=1"))
    assert client.get(DETAIL_URL).json()["data"] is None


@pytest.mark.parametrize("broken", ["missing", "incomplete", "product_down", "disclosure_down"])
def test_cdc_failure_falls_back_to_mariadb(client, cdc, broken):
    from pymongo.errors import ServerSelectionTimeoutError
    rows, collections = cdc
    if broken == "missing":
        rows["product_cdc"] = None
    elif broken == "incomplete":
        del rows["product_cdc"]["sale_price"]
    else:
        name = "product_cdc" if broken == "product_down" else "product_disclosure_cdc"
        collections[name].find_one.side_effect = ServerSelectionTimeoutError()
    data = client.get(DETAIL_URL).json()["data"]
    assert "product" not in data and data["disclosure"]["ingredients"] == "기존 성분"
    assert data["stock"] == 7


def test_disclosure_only_on_matching_product_detail(client, catalog_engine):
    with catalog_engine.begin() as conn:
        conn.execute(text("""INSERT INTO product_disclosures VALUES
            (1, '80ml', '모든 피부', '36개월', '바르세요', '제조사', '판매사', '해당 없음', '대한민국',
             '정제수, 글리세린', '해당 없음', '주의사항', '보증 기준', '000-0000', 'GENERATED')"""))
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
    item = client.get("/api/v1/user/search/products", params={"q": "피지오겔"}).json()["data"]["items"][0]
    assert item["reviews_capped"] is True
    assert client.get("/api/v1/user/products/3/stats").json()["data"]["reviews_capped"] is True
    assert client.get("/api/v1/user/products/1/stats").json()["data"]["reviews_capped"] is False
    assert client.get("/api/v1/user/products/999/stats").json()["data"] is None
