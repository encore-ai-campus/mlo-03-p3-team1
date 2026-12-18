# [기능 B 소유] Level 4. 데이터 분석 API·서비스 테스트입니다.
from datetime import date

import pytest

from app.api.admin.analytics import get_analytics_service
from app.core.exceptions import InvalidRequestException
from app.main import app
from app.repositories import analytics_repository as repository
from app.schemas.admin.analytics import AnalyticsFilter
from app.services.admin.analytics_service import AnalyticsService

BASE_URL = "/api/v1/admin/analytics"
PERIOD = {"start_date": "2026-12-01", "end_date": "2026-12-18"}


@pytest.fixture
def use_fake_service(fake_engine):
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(fake_engine)


@pytest.mark.parametrize(
    ("path", "fetcher"),
    [
        ("facility-productivity", "fetch_facility_productivity"),
        ("delivery-delays", "fetch_delivery_delays"),
        ("replenishment-efficiency", "fetch_replenishment_efficiency"),
        ("demand-forecast", "fetch_demand_forecast"),
        ("anomalies", "fetch_anomalies"),
    ],
)
def test_each_analysis_endpoint_passes_filter(client, use_fake_service, monkeypatch, path, fetcher):
    received = {}

    def fake_fetch(conn, condition):
        received["condition"] = condition
        return []

    monkeypatch.setattr(repository, fetcher, fake_fetch)

    response = client.get(f"{BASE_URL}/{path}", params={**PERIOD, "facility_id": "DC-001", "region": "수도권"})

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["items"] == []
    assert body["data"]["filter"]["facility_id"] == "DC-001"
    assert received["condition"].start_date == date(2026, 12, 1)
    assert received["condition"].region == "수도권"


def test_delivery_delays_items(client, use_fake_service, monkeypatch):
    row = {"facility_id": "DC-001", "total_shipments": 200, "delayed_shipments": 10, "delay_rate": 0.05}
    monkeypatch.setattr(repository, "fetch_delivery_delays", lambda conn, condition: [row])

    response = client.get(f"{BASE_URL}/delivery-delays", params=PERIOD)

    assert response.json()["data"]["items"] == [{**row, "avg_delay_minutes": None}]


def test_invalid_period_returns_400(client, use_fake_service):
    response = client.get(
        f"{BASE_URL}/facility-productivity", params={"start_date": "2026-12-18", "end_date": "2026-12-01"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PERIOD"


def test_period_is_required(client, use_fake_service):
    response = client.get(f"{BASE_URL}/anomalies")

    assert response.status_code == 422


def test_demand_forecast_limits_period(fake_engine):
    condition = AnalyticsFilter(start_date=date(2026, 12, 1), end_date=date(2027, 6, 1))

    with pytest.raises(InvalidRequestException) as exc_info:
        AnalyticsService(fake_engine).get_demand_forecast(condition)

    assert exc_info.value.code == "PERIOD_TOO_LONG"
