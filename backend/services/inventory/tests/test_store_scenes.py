from common.core import permissions
from common.database.dependencies import get_db_engine
from services.inventory.repositories import store_scene_repository


READ = "/api/v1/user/store-stock/stores/ST-1/scene"
WRITE = "/api/v1/admin/inventory/store-scenes"


def test_selected_store_reads_saved_scene_and_admin_can_change_it(client, catalog_engine, monkeypatch):
    scene = {"capacity": 5000, "size": "large", "visitor_count": 10}
    monkeypatch.setattr(store_scene_repository, "read_scene", lambda conn, code: scene)

    def save(conn, code, size, visitor_count):
        assert code == "ST-1"
        scene.update(size=size, visitor_count=visitor_count)

    monkeypatch.setattr(store_scene_repository, "save_scene", save)
    assert client.get(READ).json()["data"] == {"size": "large", "visitor_count": 10}
    assert client.get(READ).headers["cache-control"] == "no-store"
    monkeypatch.setattr(permissions, "_has_admin_token", lambda request: request.headers.get("X-Admin-Token") == "test")
    result = client.post(WRITE + "/ST-1", json={"size": "medium", "visitor_count": 0}, headers={"X-Admin-Token": "test"})
    assert result.status_code == 200
    assert client.get(READ).json()["data"] == {"size": "medium", "visitor_count": 0}


def test_bulk_visitor_count_requires_admin_and_accepts_only_visitor_count(client, target_app, fake_engine, monkeypatch):
    target_app.dependency_overrides[get_db_engine] = lambda: fake_engine
    url = WRITE + "/visitors/all"
    calls = []
    monkeypatch.setattr(permissions, "_has_admin_token", lambda request: request.headers.get("X-Admin-Token") == "test")
    monkeypatch.setattr(store_scene_repository, "save_visitor_count_for_all", lambda conn, count: calls.append(count) or 2)

    assert client.post(url, json={"visitor_count": 5}).status_code == 401
    headers = {"X-Admin-Token": "test"}
    for body in ({"visitor_count": -1}, {"visitor_count": 21}, {"visitor_count": "3"}, {"visitor_count": 3, "size": "small"}):
        assert client.post(url, json=body, headers=headers).status_code == 422
    assert not calls
    assert client.post(url, json={"visitor_count": 0}, headers=headers).json()["data"] == {
        "store_count": 2, "visitor_count": 0,
    }
    assert calls == [0]
