# [기능 B 소유] Level 4. 데이터 분석 API·서비스 테스트입니다.
from datetime import date

import pytest

from app.api.admin.analytics import get_analytics_service
from app.core.exceptions import InvalidRequestException
from app.main import app
from app.repositories import analytics_repository
from app.services.admin.analytics_service import AnalyticsService

METRIC_ROW = {"key": "order_count", "label": "접수 주문 수", "value": 120, "unit": "건"}


def test_overview_api(client, fake_engine, monkeypatch):
    received = {}

    def fake_fetch(conn, start_date, end_date, center_id=None):
        received.update(start_date=start_date, end_date=end_date, center_id=center_id)
        return [METRIC_ROW]

    monkeypatch.setattr(analytics_repository, "fetch_overview_metrics", fake_fetch)
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(fake_engine)

    response = client.get(
        "/api/v1/admin/analytics/overview",
        params={"start_date": "2026-12-01", "end_date": "2026-12-18", "center_id": 1},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    assert body["data"]["metrics"] == [{**METRIC_ROW, "value": 120.0}]
    assert received == {"start_date": date(2026, 12, 1), "end_date": date(2026, 12, 18), "center_id": 1}


def test_overview_api_invalid_period(client, fake_engine):
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(fake_engine)

    response = client.get(
        "/api/v1/admin/analytics/overview",
        params={"start_date": "2026-12-18", "end_date": "2026-12-01"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_PERIOD"


def test_overview_api_requires_period(client, fake_engine):
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(fake_engine)

    response = client.get("/api/v1/admin/analytics/overview")

    assert response.status_code == 422


def test_overview_service_rejects_long_period(fake_engine):
    with pytest.raises(InvalidRequestException) as exc_info:
        AnalyticsService(fake_engine).get_overview(date(2025, 1, 1), date(2026, 12, 31))

    assert exc_info.value.code == "PERIOD_TOO_LONG"
