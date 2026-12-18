# [기능 B 소유] Level 4. 데이터 분석 관리자 API입니다.
# 경로 접두사 /api/v1/admin/analytics 는 api/admin/router.py에서 등록합니다.
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from ...common.response import ApiResponse, ok
from ...database.dependencies import get_db_engine
from ...schemas.admin.analytics import AnalyticsOverviewResponse
from ...services.admin.analytics_service import AnalyticsService

router = APIRouter()


def get_analytics_service(engine: Annotated[Engine, Depends(get_db_engine)]) -> AnalyticsService:
    return AnalyticsService(engine)


ServiceDep = Annotated[AnalyticsService, Depends(get_analytics_service)]


@router.get("/overview", response_model=ApiResponse[AnalyticsOverviewResponse])
def get_overview(
    service: ServiceDep,
    start_date: Annotated[date, Query()],
    end_date: Annotated[date, Query()],
    center_id: Annotated[int | None, Query(ge=1)] = None,
):
    return ok(service.get_overview(start_date, end_date, center_id))
