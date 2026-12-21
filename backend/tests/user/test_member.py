from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ConflictException
from app.database.dependencies import get_db_engine
from app.main import app
from app.repositories.member_repository import Members
from app.schemas.user.member import Address, Checkout, Revision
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


def test_price_mismatch_cannot_place_order():
    db = MagicMock()
    db.execute.return_value.all.return_value = [(97, 1, 26500)]
    body = Checkout(user_id=1, revision=0, amount=1,
                    address=Address(recipient="홍길동", zip="12345", street="서울", detail=""))
    with pytest.raises(ConflictException):
        Members(db).checkout(body)
    assert db.execute.call_count == 1


def test_direct_checkout_keeps_cart_and_uses_database_price():
    db = MagicMock()
    db.execute.return_value.all.return_value = [(97, 2, 15000)]
    body = Checkout(user_id=1, revision=0, amount=30000,
                    address=Address(recipient="홍길동", zip="12345", street="서울", detail=""),
                    direct={"id": 97, "quantity": 2})
    repo = Members(db)
    repo.uid = 1
    repo.checkout(body)
    statements = [str(call.args[0]) for call in db.execute.call_args_list]
    assert "FROM products" in statements[0]
    assert not any("cart_items" in sql for sql in statements)
    assert db.execute.call_args_list[2].args[1]["price"] == 15000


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
