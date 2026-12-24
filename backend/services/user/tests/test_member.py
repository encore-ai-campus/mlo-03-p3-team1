from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from common.core.exceptions import InvalidRequestException
from common.database.dependencies import get_db_engine
from common.member.repository import Members
from services.user.repositories import member_repository
from services.user.schemas.member import Alert, Preferences, Profile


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
        member_repository.profile(repo, Profile(user_id=1, revision=0, name="홍길동", preferred_store_id="ST-GONE"))
    assert not any(sql.startswith(("UPDATE", "INSERT")) for sql, _ in db.calls)
    # 확인 쿼리는 오프라인 매장만 찾는다.
    assert db.calls[0][1]["kind"] == "오프라인 매장"
    db.calls.clear()
    member_repository.profile(repo, Profile(user_id=1, revision=0, name="홍길동", preferred_store_id="ST-A"))
    assert db.calls[1][0].startswith("UPDATE users") and db.calls[1][1]["store"] == "ST-A"


def test_preferences_check_only_newly_added_stores(monkeypatch):
    repo = Members(StoreConnection({"ST-A", "ST-B"}))
    repo.uid = 1
    current = dict(cart={}, likes=[], favorites=["ST-OLD"], alerts=[{"id": 1, "store": "ST-OLD"}], addresses=[])
    monkeypatch.setattr(repo, "saved_items", lambda: current)
    checked = []
    monkeypatch.setattr(member_repository, "check_stores", lambda member, ids: checked.append(set(ids)))
    run = MagicMock()
    run.return_value.one.return_value = ("", None)  # 저장된 이름, 기본 매장
    monkeypatch.setattr(repo, "run", run)
    member_repository.preferences(repo, Preferences(
        user_id=1, revision=0, name="", cart={}, likes=[], addresses=[],
        favorites=["ST-OLD", "ST-A"], alerts=[{"id": 1, "store": "ST-OLD"}, {"id": 2, "store": "ST-B"}]))
    # 이미 저장된 매장(ST-OLD)은 다시 확인하지 않는다.
    assert checked == [{"ST-A", "ST-B"}]
