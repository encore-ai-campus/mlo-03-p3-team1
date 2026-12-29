# [기능 A 소유] Level 1. 전국 물류 네트워크 API·서비스 테스트입니다.
import pytest

from app.main import app
from common.core.exceptions import InvalidRequestException, NotFoundException
from common.core.permissions import require_admin
from services.inventory.api.logistics_network import get_logistics_network_service
from services.inventory.repositories import logistics_network_repository as repository
from services.inventory.services.logistics_network_service import LogisticsNetworkService

BASE_URL = "/api/v1/admin/logistics-network"

FACILITY_ROW = {
    "facility_id": "DC-001",
    "facility_name": "수도권 물류센터",
    "facility_type": "REGIONAL_DC",
    "latitude": 37.2636,
    "longitude": 127.0286,
    "region": "수도권",
    "status": "ACTIVE",
    "address": None,
    "capacity": 100000,
}


@pytest.fixture(autouse=True)
def logged_in_admin(client):
    # 로그인 검사는 tests/admin/test_auth.py에서 확인한다.
    app.dependency_overrides[require_admin] = lambda: None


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
        params={"facility_type": "REGIONAL_DC", "region": "수도권", "keyword": "수도권"},
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data[0]["facility_id"] == "DC-001"
    assert data[0]["alert_level"] == "NORMAL"
    assert "capacity" not in data[0]  # 마커 응답에는 상세 정보를 싣지 않는다
    assert received == {
        "facility_type": "REGIONAL_DC",
        "region": "수도권",
        "keyword": "수도권",
    }


@pytest.mark.parametrize("facility_type", ["WAREHOUSE", "DISTRIBUTION_CENTER", "FACTORY"])
def test_list_facilities_rejects_non_meeting_type(client, use_fake_service, facility_type):
    response = client.get(f"{BASE_URL}/facilities", params={"facility_type": facility_type})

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


@pytest.mark.parametrize(
    ("facility_type", "expected"),
    [("CENTRAL_DC", True), ("REGIONAL_DC", True), ("HUB", False), ("TERMINAL", False), ("STORE", False)],
)
def test_detail_view_only_for_centers(fake_engine, monkeypatch, facility_type, expected):
    row = {**FACILITY_ROW, "facility_type": facility_type}
    monkeypatch.setattr(repository, "find_facility_by_id", lambda conn, facility_id: row)

    facility = LogisticsNetworkService(fake_engine).get_facility("DC-001")

    assert facility.has_detail_view is expected
