from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError
from fastapi.testclient import TestClient

from common.core.exceptions import ConflictException, InvalidRequestException
from common.database.dependencies import get_db_engine
from app.main import app
from app.repositories import inventory_repository
from app.repositories.member_repository import Members
from app.schemas.user.member import Address, Alert, Checkout, Claim, Preferences, Profile, Review, Revision
from app.services.user.member_service import digest


def test_member_validation_does_not_echo_password():
    app.dependency_overrides[get_db_engine] = lambda: MagicMock()
    try:
        client = TestClient(app, base_url="https://testserver")
        secret = "invalid-private-input"
        path = "/api/v1/user/auth/login"
        result = client.post(path, json={"email": "x", "password": secret})
        assert result.status_code == 400
        result = client.post(path, headers={"X-Omni-Request": "1"},
                             json={"email": "x", "password": secret})
        assert result.status_code == 422
        assert secret not in result.text
    finally:
        app.dependency_overrides.pop(get_db_engine, None)


def test_session_lookup_only_binds_digest():
    db = MagicMock()
    token = "session-token"
    Members(db).identify(digest(token))
    assert db.execute.call_args.args[1]["token"] != token
    assert "expires_at>UNIX_TIMESTAMP()" in str(db.execute.call_args.args[0])


def test_wrong_user_and_stale_revision():
    db = MagicMock()
    repo = Members(db)
    repo.uid = 2
    with pytest.raises(ConflictException):
        repo.advance(Revision(user_id=1, revision=2))
    db.execute.assert_not_called()
    db.execute.return_value.rowcount = 0
    with pytest.raises(ConflictException):
        repo.advance(Revision(user_id=2, revision=2))


def test_review_edit_targets_the_members_order_item_only():
    db = MagicMock()
    repo = Members(db)
    repo.uid = 5
    review = Review(user_id=5, revision=1, order=13, id=7, stars=4, body="수정한 후기", edit=True)
    repo.review(review)
    db.execute.assert_called_once()
    sql, params = db.execute.call_args.args
    assert "UPDATE reviews SET stars=:stars, body=:body" in str(sql)
    assert "WHERE user_id=:uid AND order_id=:oid AND product_id=:pid" in str(sql)
    assert params == {"uid": 5, "oid": 13, "pid": 7, "stars": 4, "body": "수정한 후기"}


def test_missing_review_edit_does_not_recreate_review():
    db = MagicMock()
    db.execute.return_value.rowcount = 0
    repo = Members(db)
    repo.uid = 5
    with pytest.raises(ConflictException):
        repo.review(Review(user_id=5, revision=1, order=13, id=7, stars=4, body="수정", edit=True))
    db.execute.assert_called_once()


@pytest.mark.parametrize("change", [{"remove": True}, {"body": "  "}, {"stars": 0}, {"stars": 6}])
def test_reject_invalid_review_edits(change):
    payload = dict(user_id=5, revision=1, order=13, id=7, stars=4, body="수정", edit=True)
    with pytest.raises(ValidationError):
        Review.model_validate({**payload, **change})


def test_price_mismatch_cannot_place_order():
    db = MagicMock()
    db.execute.return_value.all.return_value = [(97, 1, 26500)]
    body = Checkout(user_id=1, revision=0, amount=1,
                    address=Address(recipient="홍길동", zip="12345", street="서울", detail=""))
    with pytest.raises(ConflictException):
        Members(db).checkout(body)
    assert db.execute.call_count == 1


class CheckoutConnection:
    # 주문 SQL은 MariaDB 전용 구문(FOR UPDATE, UPDATE ... JOIN)을 써서 SQLite로 실행할 수 없다.
    # 실행된 SQL과 파라미터를 기록하고 SQL 종류별로 준비한 결과를 돌려준다.
    def __init__(self, items=(), stage=0):
        self.items, self.stage, self.calls = items, stage, []

    def execute(self, statement, params):
        sql = " ".join(str(statement).split())
        self.calls.append((sql, params))
        result = MagicMock()
        if sql.startswith("SELECT product_id"):
            result.all.return_value = self.items
        elif sql.startswith("SELECT stage"):
            result.scalar.return_value = self.stage
        elif sql.startswith("INSERT INTO orders"):
            result.lastrowid = 55
        return result

    def find(self, prefix):
        return [(sql, params) for sql, params in self.calls if sql.startswith(prefix)]


def checkout_body(**values):
    return Checkout(user_id=1, revision=0,
                    address=Address(recipient="홍길동", zip="12345", street="서울", detail=""), **values)


def record_shipping(monkeypatch, calls, error=None):
    # 센터 선택과 재고 차감은 test_stock_ledger.py에서 SQLite로 검사하고, 여기서는 호출 시점과 인수만 본다.
    def ship(connection, order_id, need, postcode):
        calls.append(("ship", (order_id, need, postcode)))
        if error:
            raise error
        return "DC-1"
    monkeypatch.setattr(inventory_repository, "ship_order", ship)


def test_direct_checkout_keeps_cart_uses_database_price_and_records_mock_payment(monkeypatch):
    db = CheckoutConnection(items=[(97, 2, 15000)])
    record_shipping(monkeypatch, db.calls)
    repo = Members(db)
    repo.uid = 1
    repo.checkout(checkout_body(amount=30000, direct={"id": 97, "quantity": 2}, method="간편결제"))
    assert "FROM products" in db.calls[0][0]
    assert not any("cart_items" in sql for sql, _ in db.calls)
    assert db.find("INSERT INTO order_items")[0][1]["price"] == 15000
    # 주문·주문 상품을 넣은 뒤 배송지 우편번호로 한 물류센터에서 출고하고, 그다음 결제를 남긴다.
    kinds = [sql.split("(")[0] for sql, _ in db.calls]
    assert kinds.index("INSERT INTO order_items") < kinds.index("ship") < kinds.index("INSERT INTO order_payments")
    assert db.find("ship") == [("ship", (55, {97: 2}, "12345"))]
    assert not db.find("UPDATE product_stock")
    [(_, payment)] = db.find("INSERT INTO order_payments")
    assert (payment["oid"], payment["method"], payment["amount"]) == (55, "간편결제", 30000)
    assert len(payment["approval"]) == 12 and int(payment["approval"], 16) >= 0


def test_checkout_stops_before_payment_when_no_center_can_ship(monkeypatch):
    db = CheckoutConnection(items=[(97, 3, 10000), (98, 1, 5000)])
    record_shipping(monkeypatch, db.calls, ConflictException("재고가 부족해요: 독도 크림 (2개 남음)."))
    repo = Members(db)
    repo.uid = 1
    with pytest.raises(ConflictException) as error:
        repo.checkout(checkout_body(amount=35000))
    assert "독도 크림 (2개 남음)" in error.value.message
    # 앞서 넣은 주문 행은 서비스의 engine.begin() 트랜잭션이 롤백한다. 결제와 장바구니 비우기까지 가지 않는다.
    assert not db.find("INSERT INTO order_payments") and not db.find("DELETE FROM cart_items")


def test_checkout_payment_method_defaults_to_card_and_rejects_unknown():
    assert checkout_body(amount=1).method == "카드"
    with pytest.raises(ValidationError):
        checkout_body(amount=1, method="현금")


def test_cancel_restores_stock_and_refunds_but_return_does_not(monkeypatch):
    db = CheckoutConnection(stage=0)
    restored = []
    monkeypatch.setattr(inventory_repository, "restore_order",
                        lambda connection, order_id, reason: restored.append((order_id, reason)))
    repo = Members(db)
    repo.uid = 1
    repo.claim(Claim(user_id=1, revision=0, order=7, action="주문 취소"))
    assert restored == [(7, "취소 복구")]
    assert db.find("UPDATE order_payments")[0][1] == {"oid": 7}
    # 취소는 신청 즉시 완료 상태로 기록한다.
    insert = db.find("INSERT INTO order_claims")[0][1]
    assert (insert["kind"], insert["status"], insert["cancel"]) == ("취소", "완료", True)
    db.calls.clear()
    db.stage = 3
    repo.claim(Claim(user_id=1, revision=0, order=7, action="반품"))
    assert [sql.split()[0] for sql, _ in db.calls] == ["SELECT", "INSERT"] and restored == [(7, "취소 복구")]
    # 반품·교환은 관리자 처리를 기다리는 신청 상태로 남고 재고·결제는 그대로다.
    assert (db.calls[1][1]["kind"], db.calls[1][1]["status"]) == ("반품", "신청")


@pytest.mark.parametrize("claim_type, claim_status, cancelled, claim", [
    (None, None, False, None),
    ("취소", "완료", True, None),
    ("반품", "신청", False, "반품 신청"),
    ("반품", "완료", False, "반품 완료"),
    ("교환", "거절", False, "교환 거절"),
    ("교환", None, False, "교환 신청"),  # 상태 칼럼이 없던 이전 데이터
])
def test_order_claim_label_includes_processing_status(claim_type, claim_status, cancelled, claim):
    from app.repositories.member_repository import order_with_claim
    order = order_with_claim({"id": 7, "claim_type": claim_type, "claim_status": claim_status})
    assert (order["cancelled"], order["claim"]) == (cancelled, claim)
    assert "claim_type" not in order and "claim_status" not in order


def test_member_request_applies_elapsed_order_progress_for_own_orders(monkeypatch, fake_engine):
    from app.services.user import member_service
    calls = []
    monkeypatch.setattr(Members, "identify", lambda self, token: setattr(self, "uid", 5) or 5)
    monkeypatch.setattr(Members, "read", lambda self: {"user_id": self.uid})
    monkeypatch.setattr(member_service.order_repository, "progress_by_elapsed_time",
                        lambda conn, interval, user_id=None: calls.append(user_id))
    assert member_service.session(fake_engine, "token") == {"user_id": 5}
    assert calls == [5]


def test_guest_session_does_not_touch_orders(monkeypatch, fake_engine):
    from app.services.user import member_service
    monkeypatch.setattr(Members, "identify", lambda self, token: None)
    monkeypatch.setattr(member_service.order_repository, "progress_by_elapsed_time",
                        lambda *args, **kwargs: pytest.fail("비회원 요청은 주문을 갱신하지 않는다"))
    assert member_service.session(fake_engine, "") is None


def test_inquiry_public_choice_only_applies_to_product_questions():
    from app.schemas.user.member import Inquiry
    db = MagicMock()
    repo = Members(db)
    repo.uid = 1
    calls = []
    repo.run = lambda sql, **params: calls.append((sql, params))
    base = dict(user_id=1, revision=0, title="질문", body="내용")
    repo.inquiry(Inquiry(**base, category="성분", product=5, public=True))
    repo.inquiry(Inquiry(**base, category="배송", product=None, public=True))
    repo.inquiry(Inquiry(**base, category="성분", product=5))
    assert "is_public" in calls[0][0]
    # 상품 Q&A만 공개를 고를 수 있고, 기본값과 1:1 문의는 비공개다.
    assert [params["public"] for _, params in calls] == [True, False, False]


@pytest.mark.parametrize("store", [101001, "101001", "ST-", "st-ma01", "ST-MA01; DROP", "ST-" + "A" * 30])
def test_store_ids_must_be_database_store_codes(store):
    # 옛 숫자 매장 ID는 더 받지 않는다. 매장 ID는 DB 거점 ID(ST-영문·숫자) 형식이다.
    with pytest.raises(ValidationError):
        Profile(user_id=1, revision=0, name="홍길동", preferred_store_id=store)
    with pytest.raises(ValidationError):
        Alert(id=1, store=store)
    assert Profile(user_id=1, revision=0, name="홍길동", preferred_store_id="ST-MA0101A22").preferred_store_id == "ST-MA0101A22"


class StoreConnection:
    # 저장 전 매장 확인 쿼리에 DB에 있는 매장만 돌려준다.
    def __init__(self, known):
        self.known, self.calls = set(known), []

    def execute(self, statement, params):
        sql = " ".join(str(statement).split())
        self.calls.append((sql, params))
        result = MagicMock()
        if sql.startswith("SELECT warehouse_id FROM warehouse"):
            result.scalars.return_value = [i for i in params["ids"] if i in self.known]
        return result


def test_profile_rejects_unknown_store_before_saving():
    db = StoreConnection({"ST-A"})
    repo = Members(db)
    repo.uid = 1
    with pytest.raises(InvalidRequestException):
        repo.profile(Profile(user_id=1, revision=0, name="홍길동", preferred_store_id="ST-GONE"))
    assert not any(sql.startswith(("UPDATE", "INSERT")) for sql, _ in db.calls)
    # 확인 쿼리는 오프라인 매장만 찾는다.
    assert db.calls[0][1]["kind"] == "오프라인 매장"
    db.calls.clear()
    repo.profile(Profile(user_id=1, revision=0, name="홍길동", preferred_store_id="ST-A"))
    assert db.calls[1][0].startswith("UPDATE users") and db.calls[1][1]["store"] == "ST-A"


def test_preferences_check_only_newly_added_stores(monkeypatch):
    repo = Members(StoreConnection({"ST-A", "ST-B"}))
    repo.uid = 1
    current = dict(cart={}, likes=[], favorites=["ST-OLD"], alerts=[{"id": 1, "store": "ST-OLD"}], addresses=[])
    monkeypatch.setattr(repo, "saved_items", lambda: current)
    checked = []
    monkeypatch.setattr(repo, "check_stores", lambda ids: checked.append(set(ids)))
    monkeypatch.setattr(repo, "run", MagicMock())
    repo.preferences(Preferences(user_id=1, revision=0, name="", cart={}, likes=[], addresses=[],
                                 favorites=["ST-OLD", "ST-A"], alerts=[{"id": 1, "store": "ST-OLD"}, {"id": 2, "store": "ST-B"}]))
    # 이미 저장된 매장(ST-OLD)은 다시 확인하지 않는다.
    assert checked == [{"ST-A", "ST-B"}]
