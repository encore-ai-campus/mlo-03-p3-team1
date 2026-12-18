# [기능 B 소유] Level 4. 데이터 분석 관리자 API입니다.
# 경로 접두사 /api/v1/admin/analytics 는 api/admin/router.py에서 등록합니다.
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from ...common.enums import FacilityType
from ...common.response import ApiResponse, ok
from ...database.dependencies import get_db_engine
from ...schemas.admin.analytics import (
    AnalyticsFilter,
    AnalyticsResult,
    AnalyticsSummary,
    AnomalyItem,
    DeliveryDelayItem,
    DemandForecastItem,
    FacilityComparisonItem,
    FacilityProductivityItem,
    ReplenishmentEfficiencyItem,
)
from ...services.admin.analytics_service import AnalyticsService

router = APIRouter()


def get_analytics_service(engine: Annotated[Engine, Depends(get_db_engine)]) -> AnalyticsService:
    return AnalyticsService(engine)


def get_analytics_filter(
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    facility_id: Annotated[str | None, Query(max_length=30)] = None,
    facility_type: FacilityType | None = None,
    region: Annotated[str | None, Query(max_length=50)] = None,
) -> AnalyticsFilter:
    return AnalyticsFilter(
        start_date=start_date,
        end_date=end_date,
        facility_id=facility_id,
        facility_type=facility_type,
        region=region,
    )


ServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]
FilterDep = Annotated[AnalyticsFilter, Depends(get_analytics_filter)]


@router.get("/summary", response_model=ApiResponse[AnalyticsSummary])
def get_summary(service: ServiceDep, condition: FilterDep):
    # 화면 상단 지표 4개(생산성·지연율·보충률·다음 날 수요)와 이상 징후 건수
    return ok(service.get_summary(condition))


@router.get("/facility-comparison", response_model=ApiResponse[AnalyticsResult[FacilityComparisonItem]])
def get_facility_comparison(service: ServiceDep, condition: FilterDep):
    # 거점별 비교 표
    return ok(service.get_facility_comparison(condition))


@router.get("/facility-productivity", response_model=ApiResponse[AnalyticsResult[FacilityProductivityItem]])
def get_facility_productivity(service: ServiceDep, condition: FilterDep):
    return ok(service.get_facility_productivity(condition))


@router.get("/delivery-delays", response_model=ApiResponse[AnalyticsResult[DeliveryDelayItem]])
def get_delivery_delays(service: ServiceDep, condition: FilterDep):
    return ok(service.get_delivery_delays(condition))


@router.get("/replenishment-efficiency", response_model=ApiResponse[AnalyticsResult[ReplenishmentEfficiencyItem]])
def get_replenishment_efficiency(service: ServiceDep, condition: FilterDep):
    return ok(service.get_replenishment_efficiency(condition))


@router.get("/demand-forecast", response_model=ApiResponse[AnalyticsResult[DemandForecastItem]])
def get_demand_forecast(
    service: ServiceDep,
    condition: FilterDep,
    horizon_days: Annotated[int, Query(ge=1, le=30)] = 7,
    sku_id: Annotated[str | None, Query(max_length=50)] = None,
):
    # start_date~end_date는 과거 실적 기간(최대 90일), 예측은 end_date 다음 날부터 horizon_days일
    return ok(service.get_demand_forecast(condition, horizon_days, sku_id))


@router.get("/anomalies", response_model=ApiResponse[AnalyticsResult[AnomalyItem]])
def get_anomalies(service: ServiceDep, condition: FilterDep):
    return ok(service.get_anomalies(condition))
