# 기본 매장이 관심 매장 목록에 항상 남는지, 저장한 다음 세션을 다시 조회해 검사합니다.
import pytest
from sqlalchemy import event, text

from .test_sessions import AUTH, engine, login  # noqa: F401  (engine은 pytest fixture)


@pytest.fixture
def member(engine):  # noqa: F811
    @event.listens_for(engine, "before_cursor_execute", retval=True)
    def translate_upsert(conn, cursor, statement, parameters, context, executemany):
        return statement.replace("ON DUPLICATE KEY UPDATE store_id=", "ON CONFLICT DO UPDATE SET store_id="), parameters

    with engine.begin() as conn:
        conn.execute(text("CREATE UNIQUE INDEX one_favorite ON user_favorite_stores(user_id, store_id)"))
        conn.execute(text("CREATE TABLE warehouse (warehouse_id, facility_type)"))
        conn.execute(text("INSERT INTO warehouse VALUES ('ST-A', '오프라인 매장'), ('ST-B', '오프라인 매장')"))
    return login()


def session(client):
    return client.get(AUTH + "session").json()["data"]


def save_profile(client, store):
    response = client.post(AUTH + "profile", json={
        "user_id": 5, "revision": session(client)["revision"], "name": "홍길동", "preferred_store_id": store})
    assert response.status_code == 200


def save_favorites(client, *stores):
    response = client.post(AUTH + "preferences", json={
        "user_id": 5, "revision": session(client)["revision"], "name": "홍길동", "cart": {}, "likes": [],
        "alerts": [], "addresses": [], "favorites": list(stores)})
    assert response.status_code == 200


def stores(client):
    data = session(client)
    return data["preferred_store_id"], sorted(data["favorites"])


def test_preferred_store_stays_in_favorites(member):
    save_profile(member, "ST-A")
    save_favorites(member)
    assert stores(member) == ("ST-A", ["ST-A"])
    save_favorites(member, "ST-B")
    assert stores(member) == ("ST-A", ["ST-A", "ST-B"])


def test_previous_preferred_store_becomes_a_normal_favorite(member):
    save_profile(member, "ST-A")
    save_profile(member, "ST-B")
    assert stores(member) == ("ST-B", ["ST-A", "ST-B"])
    # 이제 기본 매장이 아니므로 관심 매장에서 뺄 수 있다.
    save_favorites(member, "ST-B")
    assert stores(member) == ("ST-B", ["ST-B"])


def test_favorites_can_be_empty_without_a_preferred_store(member):
    save_favorites(member, "ST-A")
    save_favorites(member)
    assert stores(member) == (None, [])
