from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from common.core.exceptions import AppException, ConflictException
from common.member.repository import Members
from common.member.schemas import Address
from common.shipment import settings, workflow
from common.stock import ledger
from services.order.repositories import checkout_repository
from services.order.schemas.user import Checkout, Claim


def test_price_mismatch_cannot_place_order():
    db = MagicMock()
    db.execute.return_value.all.return_value = [(97, 1, 26500)]
    body = Checkout(user_id=1, revision=0, amount=1,
                    address=Address(recipient="홍길동", zip="12345", street="서울", detail=""))
    with pytest.raises(ConflictException):
        checkout_repository.checkout(Members(db), body)
    assert db.execute.call_count == 1


class CheckoutConnection:
    # 주문 SQL은 MariaDB 전용 구문(FOR UPDATE, UPDATE ... JOIN)을 써서 SQLite로 실행할 수 없다.
    # 실행된 SQL과 파라미터를 기록하고 SQL 종류별로 준비한 결과를 돌려준다.
    def __init__(self, items=(), stage=0, shipment_id=None):
        self.items, self.stage, self.shipment_id, self.calls = items, stage, shipment_id, []

    def execute(self, statement, params):
        sql = " ".join(str(statement).split())
        self.calls.append((sql, params))
        result = MagicMock()
        if sql.startswith("SELECT product_id"):
            result.all.return_value = self.items
        elif sql.startswith("SELECT stage"):
            result.scalar.return_value = self.stage
        elif sql.startswith("SELECT shipment_id"):
            result.scalar.return_value = self.shipment_id  # 기본은 출고 작업이 없는 주문
        elif sql.startswith("SELECT setting_value"):
            result.scalar.return_value = None  # 저장된 설정 없음
        elif sql.startswith("INSERT INTO orders"):
            result.lastrowid = 55
        return result

    def find(self, prefix):
        return [(sql, params) for sql, params in self.calls if sql.startswith(prefix)]


def checkout_body(**values):
    return Checkout(user_id=1, revision=0,
                    address=Address(recipient="홍길동", zip="12345", street="서울", detail=""), **values)


def record_shipping(monkeypatch, calls, error=None):
    # 센터 선택과 재고 차감은 재고 원장 테스트(test_stock_ledger.py)에서 SQLite로 검사하고, 여기서는 호출 시점과 인수만 본다.
    def ship(connection, order_id, need, postcode):
        calls.append(("ship", (order_id, need, postcode)))
        if error:
            raise error
        return "DC-1"
    monkeypatch.setattr(ledger, "ship_order", ship)


def test_direct_checkout_keeps_cart_uses_database_price_and_records_mock_payment(monkeypatch):
    db = CheckoutConnection(items=[(97, 2, 15000)])
    record_shipping(monkeypatch, db.calls)
    repo = Members(db)
    repo.uid = 1
    checkout_repository.checkout(repo, checkout_body(amount=30000, direct={"id": 97, "quantity": 2}, method="간편결제"))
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
        checkout_repository.checkout(repo, checkout_body(amount=35000))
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
    monkeypatch.setattr(ledger, "restore_order",
                        lambda connection, order_id, reason: restored.append((order_id, reason)))
    repo = Members(db)
    repo.uid = 1
    checkout_repository.claim(repo, Claim(user_id=1, revision=0, order=7, action="주문 취소"))
    assert restored == [(7, "취소 복구")]
    assert db.find("UPDATE order_payments")[0][1] == {"oid": 7}
    # 취소는 신청 즉시 완료 상태로 기록한다.
    insert = db.find("INSERT INTO order_claims")[0][1]
    assert (insert["kind"], insert["status"], insert["cancel"]) == ("취소", "완료", True)
    db.calls.clear()
    db.stage = 3
    checkout_repository.claim(repo, Claim(user_id=1, revision=0, order=7, action="반품"))
    assert [sql.split()[0] for sql, _ in db.calls] == ["SELECT", "INSERT"] and restored == [(7, "취소 복구")]
    # 반품·교환은 관리자 처리를 기다리는 신청 상태로 남고 재고·결제는 그대로다.
    assert (db.calls[1][1]["kind"], db.calls[1][1]["status"]) == ("반품", "신청")


def record_shipment(monkeypatch, calls, enabled):
    # 출고 작업의 저장 내용은 tests/test_shipment_workflow.py에서 SQLite로 검사하고, 여기서는 호출 시점과 인수만 본다.
    monkeypatch.setattr(settings, "flow_enabled", lambda connection: enabled)
    monkeypatch.setattr(workflow, "create", lambda connection, *args: calls.append(("shipment", args)))


def test_checkout_creates_shipment_after_stock_is_allocated(monkeypatch):
    db = CheckoutConnection(items=[(97, 2, 15000)])
    record_shipping(monkeypatch, db.calls)
    record_shipment(monkeypatch, db.calls, enabled=True)
    repo = Members(db)
    repo.uid = 1
    checkout_repository.checkout(repo, checkout_body(amount=30000))
    assert db.find("shipment") == [("shipment", (55, "DC-1", {97: 2}))]
    kinds = [sql for sql, _ in db.calls]
    assert kinds.index("ship") < kinds.index("shipment")


def test_checkout_without_switch_creates_no_shipment(monkeypatch):
    db = CheckoutConnection(items=[(97, 2, 15000)])
    record_shipping(monkeypatch, db.calls)
    record_shipment(monkeypatch, db.calls, enabled=False)
    repo = Members(db)
    repo.uid = 1
    checkout_repository.checkout(repo, checkout_body(amount=30000))
    assert not db.find("shipment") and db.find("INSERT INTO order_payments")


def test_cancel_stops_shipment_before_restoring_stock(monkeypatch):
    db = CheckoutConnection(stage=1)
    calls = []
    monkeypatch.setattr(workflow, "cancel", lambda connection, order_id: calls.append(("shipment", order_id)))
    monkeypatch.setattr(ledger, "restore_order",
                        lambda connection, order_id, reason: calls.append(("stock", order_id)))
    repo = Members(db)
    repo.uid = 1
    checkout_repository.claim(repo, Claim(user_id=1, revision=0, order=7, action="주문 취소"))
    assert calls == [("shipment", 7), ("stock", 7)]
    calls.clear()
    db.stage = 3
    checkout_repository.claim(repo, Claim(user_id=1, revision=0, order=7, action="반품"))
    assert calls == []


@pytest.mark.parametrize("stage, shipment, status, code", [
    (1, "PICKING", 409, "SHIPMENT_STARTED"),
    (1, "PACKED", 409, "SHIPMENT_STARTED"),
    (2, "SHIPPED", 400, "INVALID_REQUEST"),
    (3, "DELIVERED", 400, "INVALID_REQUEST"),
])
def test_cancel_rejection_code_depends_on_order_stage(monkeypatch, stage, shipment, status, code):
    # 주문 단계를 출고 상태보다 먼저 검사한다. signup.md의 취소 응답 설명과 같아야 한다.
    db = CheckoutConnection(stage=stage, shipment_id=1)
    monkeypatch.setattr(workflow, "_lock", lambda *args: {"shipment_id": 1, "status": shipment})
    monkeypatch.setattr(ledger, "restore_order", lambda *args: pytest.fail("거절한 취소가 재고를 되돌렸다"))
    repo = Members(db)
    repo.uid = 1
    with pytest.raises(AppException) as error:
        checkout_repository.claim(repo, Claim(user_id=1, revision=0, order=7, action="주문 취소"))
    assert (error.value.status_code, error.value.code) == (status, code)
    assert not db.find("UPDATE order_payments")
