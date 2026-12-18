# [기능 A 소유] Level 1. 전국 물류 네트워크 API·서비스 테스트입니다.
import pytest

from app.api.admin.logistics_network import get_logistics_network_service
from app.core.exceptions import InvalidRequestException, NotFoundException
from app.main import app
from app.repositories import logistics_network_repository as repository
from app.services.admin.logistics_network_service import LogisticsNetworkService

BASE_URL = "/api/v1/admin/logistics-network"

FACILITY_ROW = {
    "facility_id": "DC-001",
    "facility_name": "수도권 물류센터",
    "facility_type": "DISTRIBUTION_CENTER",
    "latitude": 37.2636,
    "longitude": 127.0286,
    "region": "수도권",
    "status": "ACTIVE",
    "address": None,
    "capacity": 100000,
    "parent_facility_id": None,
}


@pytest.fixture
def use_fake_service(fake_engine):
    app.dependency_overrides[get_logistics_network_service] = lambda: LogisticsNetworkService(fake_engine)


def test_list_facilities_passes_map_filters(client, use_fake_service, monkeypatch):
    received = {}

    def fake_find(conn, **kwargs):
        received.update(kwargs)
        return [FACILITY_ROW]

    monkeypatch.setattr(repository, "find_facilities", fake_find)

    response = client.get(
        f"{BASE_URL}/facilities",
        params={"facility_type": "DISTRIBUTION_CENTER", "region": "수도권", "keyword": "수도권"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data[0]["facility_id"] == "DC-001"
    assert data[0]["alert_level"] == "NORMAL"
    assert "parent_facility_id" not in data[0]  # 마커 응답에는 상세 정보를 싣지 않는다
    assert received == {
        "facility_type": "DISTRIBUTION_CENTER",
        "region": "수도권",
        "keyword": "수도권",
        "include_children": False,
    }


def test_list_facilities_rejects_unknown_type(client, use_fake_service):
    response = client.get(f"{BASE_URL}/facilities", params={"facility_type": "FACTORY"})

    assert response.status_code == 422


def test_get_facility_not_found(client, use_fake_service, monkeypatch):
    monkeypatch.setattr(repository, "find_facility_by_id", lambda conn, facility_id: None)

    response = client.get(f"{BASE_URL}/facilities/DC-999")

    assert response.status_code == 404
    assert response.json() == {
        "success": False,
        "error": {"code": "FACILITY_NOT_FOUND", "message": "물류 시설을 찾을 수 없습니다. facility_id=DC-999"},
    }


def test_facility_summary_defaults_to_zero(client, use_fake_service, monkeypatch):
    monkeypatch.setattr(repository, "find_facility_by_id", lambda conn, facility_id: FACILITY_ROW)
    monkeypatch.setattr(repository, "find_facility_summary", lambda conn, facility_id: None)

    response = client.get(f"{BASE_URL}/facilities/DC-001/summary")

    assert response.status_code == 200
    assert response.json()["data"] == {
        "facility_id": "DC-001",
        "on_hand_quantity": 0,
        "inbound_today": 0,
        "outbound_today": 0,
    }


def test_overview_and_vehicles(client, use_fake_service, monkeypatch):
    monkeypatch.setattr(
        repository, "count_overview", lambda conn: {"facility_count": 16, "vehicles_in_transit": 12, "delayed_count": 3}
    )
    monkeypatch.setattr(
        repository,
        "find_vehicles",
        lambda conn, status=None: [
            {"vehicle_id": "TRUCK-001", "vehicle_number": "12가3456", "vehicle_type": "TRUCK", "status": status}
        ],
    )

    overview = client.get(f"{BASE_URL}/overview")
    vehicles = client.get(f"{BASE_URL}/vehicles", params={"status": "IN_TRANSIT"})

    assert overview.json()["data"] == {"facility_count": 16, "vehicles_in_transit": 12, "delayed_count": 3}
    assert vehicles.json()["data"][0]["status"] == "IN_TRANSIT"


def test_list_routes_rejects_same_origin_destination(fake_engine):
    with pytest.raises(InvalidRequestException) as exc_info:
        LogisticsNetworkService(fake_engine).list_routes("DC-001", "DC-001")

    assert exc_info.value.code == "SAME_ORIGIN_DESTINATION"


def test_list_routes_returns_points(fake_engine, monkeypatch):
    route = {
        "route_id": "ROUTE-001",
        "origin_facility_id": "WH-001",
        "destination_facility_id": "DC-001",
        "distance_m": 78000,
        "estimated_duration_sec": 6300,
        "source": "SIMULATION",
        "points": [{"sequence": 1, "latitude": 37.1, "longitude": 127.1}],
    }
    monkeypatch.setattr(repository, "find_routes", lambda conn, origin, destination: [route])

    routes = LogisticsNetworkService(fake_engine).list_routes("WH-001", "DC-001")

    assert routes[0].points[0].latitude == 37.1


def test_get_facility_service_raises_not_found(fake_engine, monkeypatch):
    monkeypatch.setattr(repository, "find_facility_by_id", lambda conn, facility_id: None)

    with pytest.raises(NotFoundException):
        LogisticsNetworkService(fake_engine).get_facility("DC-001")
