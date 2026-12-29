# [기능 B 소유] Level 4. 데이터 분석 API 테스트입니다. (요청 검증·응답 형식)
from datetime import date

import pytest

from app.main import app
from common.core.exceptions import InvalidRequestException
from common.core.permissions import require_admin
from services.analytics.api.admin import get_analytics_service
from services.analytics.repositories import analytics_repository as repository
from services.analytics.schemas.admin import AnalyticsFilter
from services.analytics.services.analytics_service import AnalyticsService

BASE_URL = "/api/v1/admin/analytics"
PERIOD = {"start_date": "2026-12-01", "end_date": "2026-12-18"}
FETCHERS = [
    "fetch_facility_productivity",
    "fetch_delivery_delays",
    "fetch_replenishment_efficiency",
    "fetch_daily_demand",
    "fetch_daily_outbound",
    "fetch_daily_delivery",
    "fetch_daily_stockouts",
    "fetch_facility_directory",
]


@pytest.fixture(autouse=True)
def logged_in_admin(client):
    # 로그인 검사는 tests/admin/test_auth.py에서 확인한다.
    app.dependency_overrides[require_admin] = lambda: None


@pytest.fixture
def use_fake_service(fake_engine, monkeypatch):
    received = []

    def fake_fetch(conn, condition, *args):
        received.append(condition)
        return []

    for name in FETCHERS:
        monkeypatch.setattr(repository, name, fake_fetch)
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(fake_engine)
    return received


@pytest.mark.parametrize(
    "path",
    [
        "summary",
        "facility-comparison",
        "facility-productivity",
        "delivery-delays",
        "replenishment-efficiency",
        "demand-forecast",
        "anomalies",
    ],
)
def test_each_analysis_endpoint_passes_filter(client, use_fake_service, path):
    response = client.get(
        f"{BASE_URL}/{path}",
        params={**PERIOD, "facility_id": "DC-01", "facility_type": "CENTRAL_DC", "region": "수도권"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["filter"]["facility_type"] == "CENTRAL_DC"
    assert use_fake_service[0].start_date == date(2026, 12, 1)
    assert use_fake_service[0].region == "수도권"


def test_delivery_delay_response_fields(client, use_fake_service, monkeypatch):
    row = {"facility_id": "DC-01", "total_shipments": 200, "delayed_shipments": 10, "total_delay_minutes": 300}
    monkeypatch.setattr(repository, "fetch_delivery_delays", lambda conn, condition: [row])

    response = client.get(f"{BASE_URL}/delivery-delays", params=PERIOD)

    assert response.json()["data"]["items"] == [
        {"facility_id": "DC-01", "total_shipments": 200, "delayed_shipments": 10, "delay_rate": 0.05,
         "avg_delay_minutes": 30.0}
    ]


def test_invalid_period_returns_400(client, use_fake_service):
    response = client.get(
        f"{BASE_URL}/facility-productivity", params={"start_date": "2026-12-18", "end_date": "2026-12-01"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PERIOD"


def test_period_is_required(client, use_fake_service):
    assert client.get(f"{BASE_URL}/anomalies").status_code == 422


@pytest.mark.parametrize("horizon", [0, 31])
def test_demand_forecast_horizon_range(client, use_fake_service, horizon):
    response = client.get(f"{BASE_URL}/demand-forecast", params={**PERIOD, "horizon_days": horizon})

    assert response.status_code == 422


def test_demand_forecast_limits_history_period(fake_engine):
    condition = AnalyticsFilter(start_date=date(2026, 6, 1), end_date=date(2026, 12, 1))

    with pytest.raises(InvalidRequestException) as exc_info:
        AnalyticsService(fake_engine).get_demand_forecast(condition)

    assert exc_info.value.code == "PERIOD_TOO_LONG"


def test_summary_response_without_data(client, use_fake_service):
    response = client.get(f"{BASE_URL}/summary", params=PERIOD)

    data = response.json()["data"]
    assert response.status_code == 200
    assert data["forecast_date"] == "2026-12-19"
    assert (data["outbound_per_hour"], data["delay_rate"], data["fill_rate"]) == (None, None, None)
    assert (data["critical_anomalies"], data["warning_anomalies"]) == (0, 0)
