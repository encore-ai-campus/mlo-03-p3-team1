from decimal import Decimal

from common.core import permissions
from common.database.dependencies import get_db_engine
from services.inventory.repositories import store_scene_repository
from services.inventory.services import store_scene_service


READ = "/api/v1/user/store-stock/stores/ST-1/scene"
WRITE = "/api/v1/admin/inventory/store-scenes"


def test_selected_store_reads_saved_scene_and_admin_can_change_it(client, catalog_engine, monkeypatch):
    scene = {"size": "large", "visitor_count": Decimal("10"), "running": Decimal("0")}
    monkeypatch.setattr(store_scene_repository, "read_scene", lambda conn, code: scene)

    def save(conn, code, size, visitor_count):
        assert code == "ST-1"
        scene.update(size=size, visitor_count=visitor_count)

    monkeypatch.setattr(store_scene_repository, "save_scene", save)
    assert client.get(READ).json()["data"] == {"size": "large", "visitor_count": 10, "running": False}
    assert client.get(READ).headers["cache-control"] == "no-store"
    monkeypatch.setattr(permissions, "_has_admin_token", lambda request: request.headers.get("X-Admin-Token") == "test")
    result = client.post(WRITE + "/ST-1", json={"size": "medium", "visitor_count": 0}, headers={"X-Admin-Token": "test"})
    assert result.status_code == 200
    assert client.get(READ).json()["data"] == {"size": "medium", "visitor_count": 0, "running": False}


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



def test_admin_simulation_controls_preserve_the_store_settings(client, target_app, fake_engine, monkeypatch):
    scene = {"warehouse_id": "ST-1", "name": "Test store", "address": "서울특별시 중구 테스트로 1", "size": "large", "visitor_count": Decimal("10"), "running": Decimal("1")}
    target_app.dependency_overrides[get_db_engine] = lambda: fake_engine
    monkeypatch.setattr(permissions, "_has_admin_token", lambda request: request.headers.get("X-Admin-Token") == "test")
    monkeypatch.setattr(store_scene_repository, "list_scenes", lambda conn: [scene])
    monkeypatch.setattr(store_scene_repository, "read_scene", lambda conn, code: scene if code == "ST-1" else None)
    monkeypatch.setattr(store_scene_repository, "count_stores", lambda conn: 1)

    def save(conn, running, store_code=None):
        assert store_code in (None, "ST-1")
        scene.update(running=running)

    monkeypatch.setattr(store_scene_repository, "save_simulation_status", save)
    headers = {"X-Admin-Token": "test"}
    bulk = WRITE + "/simulation/all"
    assert client.get(WRITE).status_code == 401
    assert client.get(WRITE, headers=headers).json()["data"] == [scene]
    assert client.post(bulk, json={"running": False}).status_code == 401
    assert client.post(bulk, json={"running": "false"}, headers=headers).status_code == 422
    stopped = client.post(WRITE + "/ST-1/simulation", json={"running": False}, headers=headers)
    assert stopped.json()["data"] == {"size": "large", "visitor_count": 10, "running": False}
    assert client.get(READ).json()["data"]["running"] is False
    assert client.post(WRITE + "/ST-missing/simulation", json={"running": True}, headers=headers).status_code == 404
    assert client.post(bulk, json={"running": True}, headers=headers).json()["data"] == {
        "store_count": 1, "running": True,
    }
    assert client.get(READ).json()["data"] == {"size": "large", "visitor_count": 10, "running": True}


def test_random_visitors_uses_the_range_for_each_store_size(client, target_app, fake_engine, monkeypatch):
    target_app.dependency_overrides[get_db_engine] = lambda: fake_engine
    stores = [
        {"warehouse_id": "ST-1", "size": "small"},
        {"warehouse_id": "ST-2", "size": "medium"},
        {"warehouse_id": "ST-3", "size": "large"},
        {"warehouse_id": "ST-4", "size": "large"},
    ]
    written = []
    bounds = []
    monkeypatch.setattr(permissions, "_has_admin_token", lambda request: request.headers.get("X-Admin-Token") == "test")
    monkeypatch.setattr(store_scene_repository, "list_scenes", lambda conn: stores)
    monkeypatch.setattr(store_scene_repository, "save_visitor_assignments", lambda conn, rows: written.extend(rows))

    def pick(low, high):
        bounds.append((low, high))
        return high if len(bounds) % 2 == 0 else low

    monkeypatch.setattr(store_scene_service, "randint", pick)
    url = WRITE + "/visitors/random"
    payload = {"small": {"minimum": 0, "maximum": 2}, "medium": {"minimum": 8, "maximum": 8},
               "large": {"minimum": 14, "maximum": 20}}
    headers = {"X-Admin-Token": "test"}
    assert client.post(url, json=payload).status_code == 401
    for invalid in ({"minimum": 6, "maximum": 5}, {"minimum": 0, "maximum": 21}, {"minimum": "1", "maximum": 3}):
        assert client.post(url, json={**payload, "small": invalid}, headers=headers).status_code == 422
    assert not written
    result = client.post(url, json=payload, headers=headers)
    assert result.status_code == 200
    assert bounds == [(0, 2), (8, 8), (14, 20), (14, 20)]
    expected = [{"warehouse_id": row["warehouse_id"], "visitor_count": count}
                for row, count in zip(stores, [0, 8, 14, 20])]
    assert result.json()["data"]["assignments"] == expected
    assert written == [{**row, "size": store["size"]} for row, store in zip(expected, stores)]
