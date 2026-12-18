# [기능 A 소유] Level 1. 전국 물류 네트워크 API·서비스 테스트입니다.
import pytest

from app.api.admin.logistics_network import get_logistics_network_service
from app.core.exceptions import NotFoundException
from app.main import app
from app.repositories import logistics_network_repository
from app.services.admin.logistics_network_service import LogisticsNetworkService

CENTER_ROW = {
    "center_id": 1,
    "center_code": "ICN01",
    "center_name": "인천 물류센터",
    "region": "수도권",
    "address": None,
    "is_active": True,
}


def test_list_centers_api(client, fake_engine, monkeypatch):
    received = {}

    def fake_find_centers(conn, region=None):
        received["region"] = region
        return [CENTER_ROW]

    monkeypatch.setattr(logistics_network_repository, "find_centers", fake_find_centers)
    app.dependency_overrides[get_logistics_network_service] = lambda: LogisticsNetworkService(fake_engine)

    response = client.get("/api/v1/admin/logistics-network/centers", params={"region": "수도권"})

    assert response.status_code == 200
    assert response.json() == {"success": True, "data": [CENTER_ROW], "message": None}
    assert received["region"] == "수도권"


def test_get_center_not_found_api(client, fake_engine, monkeypatch):
    monkeypatch.setattr(logistics_network_repository, "find_center_by_id", lambda conn, center_id: None)
    app.dependency_overrides[get_logistics_network_service] = lambda: LogisticsNetworkService(fake_engine)

    response = client.get("/api/v1/admin/logistics-network/centers/999")

    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "error": {"code": "CENTER_NOT_FOUND", "message": "물류센터를 찾을 수 없습니다. center_id=999"},
    }


def test_get_center_service(fake_engine, monkeypatch):
    monkeypatch.setattr(logistics_network_repository, "find_center_by_id", lambda conn, center_id: CENTER_ROW)

    center = LogisticsNetworkService(fake_engine).get_center(1)

    assert center.center_code == "ICN01"


def test_get_center_service_raises_not_found(fake_engine, monkeypatch):
    monkeypatch.setattr(logistics_network_repository, "find_center_by_id", lambda conn, center_id: None)

    with pytest.raises(NotFoundException):
        LogisticsNetworkService(fake_engine).get_center(1)
