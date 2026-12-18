# [기능 B 소유] 데이터 분석용 집계 SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
# 데이터 출처: Spark Batch가 만든 Gold 집계 테이블(분석 전용) 또는 다른 기능 소유 테이블의 읽기 전용 조회.
# 다른 기능이 소유한 테이블은 SELECT만 합니다. 쓰기는 분석 전용 테이블에만 수행합니다.
# TODO(기능 B): ERD와 지표 산식 확정 후 각 함수를 text() SQL로 구현한다. 지금은 빈 결과를 반환한다.
from typing import Any

from sqlalchemy import Connection

from ..schemas.admin.analytics import AnalyticsFilter


def fetch_facility_productivity(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    return []


def fetch_delivery_delays(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    return []


def fetch_replenishment_efficiency(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    return []


def fetch_demand_forecast(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    return []


def fetch_anomalies(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    return []
