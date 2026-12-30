from app.main import app
from common import order_progress
from common.database.dependencies import get_db_engine
from common.member.repository import Members
from services.order.repositories import checkout_repository
from services.order.schemas.user import OrderSearch
from services.order.services import member_order_service


def test_order_search_rejects_missing_session_and_reversed_dates(client, fake_engine, monkeypatch):
    app.dependency_overrides[get_db_engine] = lambda: fake_engine

    class UnauthenticatedRepository:
        def __init__(self, connection):
            pass

        def identify(self, token):
            return None

    monkeypatch.setattr(member_order_service, "Members", UnauthenticatedRepository)
    endpoint = "/api/v1/user/auth/orders/search"
    assert client.get(endpoint, params={"keyword": "토너"}).status_code == 401
    assert client.get(endpoint, params={"start": "2026-12-21", "end": "2026-12-20"}).status_code == 422


def test_order_search_reflects_elapsed_time_before_reading(client, fake_engine, monkeypatch):
    # 검색 조건에도 주문 단계가 쓰이므로, 시간 경과분을 반영한 다음에 검색해야 한다.
    app.dependency_overrides[get_db_engine] = lambda: fake_engine
    calls = []

    def identify(member, token):
        member.uid = 3
        return 3

    monkeypatch.setattr(Members, "identify", identify)
    monkeypatch.setattr(order_progress, "progress_by_elapsed_time",
                        lambda connection, interval, user_id=None: calls.append(("progress", user_id)))
    monkeypatch.setattr(checkout_repository, "search_order_ids",
                        lambda member, criteria: calls.append(("search", member.uid)) or {"items": [], "total": 0})
    assert client.get("/api/v1/user/auth/orders/search").status_code == 200
    assert calls == [("progress", 3), ("search", 3)]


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
            return RecordedResult([{"id": 7, "date": "2026-12-21", "stage": 1, "amount": 15000, "claim_type": None,
                                    "shipment_status": "PICKING"}])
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
    connection = RecordingConnection()
    repo = Members(connection)
    repo.uid = 3
    result = checkout_repository.search_order_ids(repo, OrderSearch(keyword="라운드 랩 독도%"))
    sql, params = connection.calls[0]
    assert (params["keyword"], params["word0"], params["word1"], params["word2"]) == (
        "라운드 랩 독도%", "%라운드%", "%랩%", "%독도!%%")
    assert "LIKE :word2 ESCAPE '!'" in sql and "CONCAT_WS('', p.brand_name, p.product_name)" in sql
    order = result["items"][0]
    assert result["total"] == 1 and order["items"] == {1: 2, 404: 1}
    assert "AS shipment_status" in connection.calls[1][0] and order["cancellable"] is False
    assert order["payment"] == {"method": "카드", "approval": "A1B2C3D4E5F6",
                                "paid_at": "2026-12-21", "refunded_at": None}
    # 상품 테이블에 없는 상품(404)은 상품 정보 없이 주문 품목만 남는다.
    assert order["products"] == [{"id": 1, "category": 103, "brand": "라운드랩", "name": "독도 크림", "reviews_capped": False,
                                  "links": [{"category": 103, "position": 1}]}]


def test_order_search_without_keyword_skips_word_conditions():
    connection = RecordingConnection()
    repo = Members(connection)
    repo.uid = 3
    checkout_repository.search_order_ids(repo, OrderSearch())
    sql, params = connection.calls[0]
    assert ":word0" not in sql and "word0" not in params
