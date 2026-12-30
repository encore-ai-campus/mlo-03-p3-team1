# 여러 서비스가 함께 쓰는 로그인 세션 확인과 회원 상태 조회를 검사합니다.
from unittest.mock import MagicMock

import pytest

from common import order_progress
from common.core.exceptions import ConflictException
from common.member.repository import Members, order_with_claim
from common.member.schemas import Revision
from common.member.service import digest, member_session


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


@pytest.mark.parametrize("claim_type, claim_status, cancelled, claim", [
    (None, None, False, None),
    ("취소", "완료", True, None),
    ("반품", "신청", False, "반품 신청"),
    ("반품", "완료", False, "반품 완료"),
    ("교환", "거절", False, "교환 거절"),
    ("교환", None, False, "교환 신청"),  # 상태 칼럼이 없던 이전 데이터
])
def test_order_claim_label_includes_processing_status(claim_type, claim_status, cancelled, claim):
    order = order_with_claim({"id": 7, "stage": 3, "claim_type": claim_type, "claim_status": claim_status,
                              "shipment_status": None})
    assert (order["cancelled"], order["claim"]) == (cancelled, claim)
    assert "claim_type" not in order and "claim_status" not in order


@pytest.mark.parametrize("stage, shipment_status, claim_type, cancellable", [
    (0, None, None, True), (1, None, None, True), (2, None, None, False), (3, None, None, False),
    (0, "REQUESTED", None, True),
    (1, "PICKING", None, False), (1, "PACKED", None, False), (2, "SHIPPED", None, False), (3, "DELIVERED", None, False),
    (0, "CANCELED", "취소", False), (1, None, "취소", False), (3, None, "반품", False),
])
def test_order_tells_whether_customer_can_cancel(stage, shipment_status, claim_type, cancellable):
    order = order_with_claim({"id": 7, "stage": stage, "claim_type": claim_type, "claim_status": "완료",
                              "shipment_status": shipment_status})
    assert order["cancellable"] is cancellable
    assert "shipment_status" not in order


def test_member_request_applies_elapsed_order_progress_for_own_orders(monkeypatch, fake_engine):
    calls = []
    monkeypatch.setattr(Members, "identify", lambda self, token: setattr(self, "uid", 5) or 5)
    monkeypatch.setattr(Members, "read", lambda self: {"user_id": self.uid})
    monkeypatch.setattr(order_progress, "progress_by_elapsed_time",
                        lambda conn, interval, user_id=None: calls.append(user_id))
    assert member_session(fake_engine, "token") == {"user_id": 5}
    assert calls == [5]


def test_guest_session_does_not_touch_orders(monkeypatch, fake_engine):
    monkeypatch.setattr(Members, "identify", lambda self, token: None)
    monkeypatch.setattr(order_progress, "progress_by_elapsed_time",
                        lambda *args, **kwargs: pytest.fail("비회원 요청은 주문을 갱신하지 않는다"))
    assert member_session(fake_engine, "") is None
