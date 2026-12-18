# [기능 B 소유] 데이터 분석용 집계 SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
# 데이터 출처: 분석 전용 일별 집계 테이블(sql/modules/analytics.sql, 기능 B 소유).
# 다른 기능이 소유한 원본 테이블은 조인하지 않습니다. 필터용 facility_type, region은 집계 테이블에 함께 저장합니다.
# 커밋·롤백은 하지 않습니다. 트랜잭션은 서비스가 관리합니다.
from datetime import date
from typing import Any

from sqlalchemy import Connection, Date, bindparam, text

from ..schemas.admin.analytics import AnalyticsFilter

# 컬럼명은 코드 상수만 사용한다. 사용자 입력은 모두 바인드 매개변수로 전달한다.
_FACILITY_FILTER = """
    stat_date BETWEEN :start_date AND :end_date
    AND (:facility_id IS NULL OR facility_id = :facility_id)
    AND (:facility_type IS NULL OR facility_type = :facility_type)
    AND (:region IS NULL OR region = :region)
"""

_REPLENISHMENT_FILTER = """
    stat_date BETWEEN :start_date AND :end_date
    AND (:facility_id IS NULL OR store_facility_id = :facility_id OR source_facility_id = :facility_id)
    AND (:region IS NULL OR region = :region)
"""


def _statement(sql: str):
    return text(sql).bindparams(bindparam("start_date", type_=Date), bindparam("end_date", type_=Date))


def _params(condition: AnalyticsFilter, start_date: date | None = None) -> dict[str, Any]:
    return {
        "start_date": start_date or condition.start_date,
        "end_date": condition.end_date,
        "facility_id": condition.facility_id,
        "facility_type": condition.facility_type.value if condition.facility_type else None,
        "region": condition.region,
    }


def _fetch(conn: Connection, sql: str, params: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(_statement(sql), params).mappings().all()]


def fetch_facility_productivity(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    sql = f"""
        SELECT facility_id,
               SUM(processed_orders) AS processed_orders,
               SUM(inbound_quantity) AS inbound_quantity,
               SUM(outbound_quantity) AS outbound_quantity,
               SUM(work_hours) AS work_hours,
               SUM(total_processing_minutes) AS total_processing_minutes
        FROM analytics_facility_daily
        WHERE {_FACILITY_FILTER}
        GROUP BY facility_id
    """
    return _fetch(conn, sql, _params(condition))


def fetch_delivery_delays(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    sql = f"""
        SELECT facility_id,
               SUM(total_shipments) AS total_shipments,
               SUM(delayed_shipments) AS delayed_shipments,
               SUM(total_delay_minutes) AS total_delay_minutes
        FROM analytics_delivery_daily
        WHERE {_FACILITY_FILTER}
        GROUP BY facility_id
    """
    return _fetch(conn, sql, _params(condition))


def fetch_replenishment_efficiency(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    sql = f"""
        SELECT store_facility_id,
               source_facility_id,
               SUM(request_count) AS request_count,
               SUM(requested_quantity) AS requested_quantity,
               SUM(fulfilled_quantity) AS fulfilled_quantity,
               SUM(completed_count) AS completed_count,
               SUM(total_lead_time_hours) AS total_lead_time_hours,
               SUM(stockout_count) AS stockout_count
        FROM analytics_replenishment_daily
        WHERE {_REPLENISHMENT_FILTER}
        GROUP BY store_facility_id, source_facility_id
    """
    return _fetch(conn, sql, _params(condition))


def fetch_daily_demand(conn: Connection, condition: AnalyticsFilter, sku_id: str | None = None) -> list[dict[str, Any]]:
    sql = f"""
        SELECT facility_id, stat_date, SUM(demand_quantity) AS demand_quantity
        FROM analytics_demand_daily
        WHERE {_FACILITY_FILTER}
          AND (:sku_id IS NULL OR sku_id = :sku_id)
        GROUP BY facility_id, stat_date
        ORDER BY facility_id, stat_date
    """
    return _fetch(conn, sql, {**_params(condition), "sku_id": sku_id})


def fetch_daily_outbound(conn: Connection, condition: AnalyticsFilter, start_date: date) -> list[dict[str, Any]]:
    # 이상 감지용: 조회 기간 앞의 기준 기간까지 포함해 조회한다.
    sql = f"""
        SELECT facility_id, stat_date, outbound_quantity
        FROM analytics_facility_daily
        WHERE {_FACILITY_FILTER}
        ORDER BY facility_id, stat_date
    """
    return _fetch(conn, sql, _params(condition, start_date))


def fetch_daily_delivery(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    sql = f"""
        SELECT facility_id, stat_date, total_shipments, delayed_shipments
        FROM analytics_delivery_daily
        WHERE {_FACILITY_FILTER}
        ORDER BY facility_id, stat_date
    """
    return _fetch(conn, sql, _params(condition))


def fetch_daily_stockouts(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    sql = f"""
        SELECT store_facility_id AS facility_id, stat_date, SUM(stockout_count) AS stockout_count
        FROM analytics_replenishment_daily
        WHERE {_REPLENISHMENT_FILTER}
        GROUP BY store_facility_id, stat_date
        HAVING SUM(stockout_count) > 0
        ORDER BY store_facility_id, stat_date
    """
    return _fetch(conn, sql, _params(condition))


def fetch_facility_directory(conn: Connection, condition: AnalyticsFilter) -> list[dict[str, Any]]:
    # 거점별 비교용: 조회 기간에 집계 데이터가 있는 거점과 유형·지역
    sql = f"""
        SELECT facility_id, MAX(facility_type) AS facility_type, MAX(region) AS region
        FROM (
            SELECT facility_id, facility_type, region FROM analytics_facility_daily WHERE {_FACILITY_FILTER}
            UNION
            SELECT facility_id, facility_type, region FROM analytics_delivery_daily WHERE {_FACILITY_FILTER}
            UNION
            SELECT facility_id, facility_type, region FROM analytics_demand_daily WHERE {_FACILITY_FILTER}
        ) facilities
        GROUP BY facility_id
    """
    return _fetch(conn, sql, _params(condition))
