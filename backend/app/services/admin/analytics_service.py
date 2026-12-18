# [기능 B 소유] Level 4. 데이터 분석 업무 규칙(조회 조건 검증, 결과 변환)을 처리합니다.
# 물류 네트워크(logistics_network) 모듈의 서비스·Repository를 import하지 않습니다.
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel
from sqlalchemy import Connection, Engine

from ...core.exceptions import InvalidRequestException
from ...repositories import analytics_repository as repository
from ...schemas.admin.analytics import (
    AnalyticsFilter,
    AnalyticsResult,
    AnomalyItem,
    DeliveryDelayItem,
    DemandForecastItem,
    FacilityProductivityItem,
    ReplenishmentEfficiencyItem,
)

MAX_PERIOD_DAYS = 366
MAX_FORECAST_DAYS = 90

Fetcher = Callable[[Connection, AnalyticsFilter], list[dict[str, Any]]]


class AnalyticsService:
    def __init__(self, engine: Engine):
        self._engine = engine

    def get_facility_productivity(self, condition: AnalyticsFilter) -> AnalyticsResult[FacilityProductivityItem]:
        return self._query(condition, repository.fetch_facility_productivity, FacilityProductivityItem)

    def get_delivery_delays(self, condition: AnalyticsFilter) -> AnalyticsResult[DeliveryDelayItem]:
        return self._query(condition, repository.fetch_delivery_delays, DeliveryDelayItem)

    def get_replenishment_efficiency(self, condition: AnalyticsFilter) -> AnalyticsResult[ReplenishmentEfficiencyItem]:
        return self._query(condition, repository.fetch_replenishment_efficiency, ReplenishmentEfficiencyItem)

    def get_demand_forecast(self, condition: AnalyticsFilter) -> AnalyticsResult[DemandForecastItem]:
        return self._query(
            condition, repository.fetch_demand_forecast, DemandForecastItem, max_days=MAX_FORECAST_DAYS
        )

    def get_anomalies(self, condition: AnalyticsFilter) -> AnalyticsResult[AnomalyItem]:
        return self._query(condition, repository.fetch_anomalies, AnomalyItem)

    def _query(
        self,
        condition: AnalyticsFilter,
        fetcher: Fetcher,
        item_type: type[BaseModel],
        max_days: int = MAX_PERIOD_DAYS,
    ) -> AnalyticsResult:
        self._validate_period(condition, max_days)
        with self._engine.begin() as conn:
            rows = fetcher(conn, condition)
        return AnalyticsResult(filter=condition, items=[item_type.model_validate(row) for row in rows])

    @staticmethod
    def _validate_period(condition: AnalyticsFilter, max_days: int) -> None:
        if condition.start_date > condition.end_date:
            raise InvalidRequestException("start_date는 end_date보다 늦을 수 없습니다.", code="INVALID_PERIOD")
        if (condition.end_date - condition.start_date).days >= max_days:
            raise InvalidRequestException(f"조회 기간은 최대 {max_days}일입니다.", code="PERIOD_TOO_LONG")
