# [기능 B 소유] Level 4. 데이터 분석 업무 규칙(기간 검증, 지표 계산)을 처리합니다.
# 물류 네트워크(logistics_network) 모듈의 서비스·Repository를 import하지 않습니다.
from datetime import date

from sqlalchemy import Engine

from ...core.exceptions import InvalidRequestException
from ...repositories import analytics_repository
from ...schemas.admin.analytics import AnalyticsOverviewResponse, MetricItem

MAX_PERIOD_DAYS = 366


class AnalyticsService:
    def __init__(self, engine: Engine):
        self._engine = engine

    def get_overview(self, start_date: date, end_date: date, center_id: int | None = None) -> AnalyticsOverviewResponse:
        if start_date > end_date:
            raise InvalidRequestException("start_date는 end_date보다 늦을 수 없습니다.", code="INVALID_PERIOD")
        if (end_date - start_date).days >= MAX_PERIOD_DAYS:
            raise InvalidRequestException(f"조회 기간은 최대 {MAX_PERIOD_DAYS}일입니다.", code="PERIOD_TOO_LONG")

        with self._engine.begin() as conn:
            rows = analytics_repository.fetch_overview_metrics(conn, start_date, end_date, center_id)

        return AnalyticsOverviewResponse(
            start_date=start_date,
            end_date=end_date,
            center_id=center_id,
            metrics=[MetricItem.model_validate(row) for row in rows],
        )
