# [기능 B 소유] 분석 집계 SQL과 서비스 계산을 SQLite 메모리 DB로 검증하는 통합 테스트입니다.
# sql/modules/analytics.sql 초안을 그대로 실행해 테이블을 만든다. (운영 MariaDB에는 적용하지 않음)
from datetime import date, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from common.enums import FacilityType
from services.analytics.repositories import analytics_repository as repository
from services.analytics.schemas.admin import AnalyticsFilter
from services.analytics.services.analytics_service import AnalyticsService

SQL_PATH = Path(__file__).resolve().parents[3] / "sql" / "modules" / "analytics.sql"
DAY = date(2026, 12, 1)


def run_ddl(conn):
    lines = [line for line in SQL_PATH.read_text(encoding="utf-8").splitlines() if not line.strip().startswith("--")]
    for statement in "\n".join(lines).split(";"):
        if statement.strip():
            conn.execute(text(statement))


def insert(conn, table, rows):
    columns = list(rows[0])
    sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})"
    conn.execute(text(sql), [{**row, "stat_date": row["stat_date"].isoformat()} for row in rows])


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        run_ddl(conn)
        insert(conn, "analytics_facility_daily", [
            {"stat_date": DAY, "facility_id": "DC-01", "facility_type": "CENTRAL_DC", "region": "수도권",
             "processed_orders": 400, "inbound_quantity": 1200, "outbound_quantity": 3100,
             "work_hours": 50, "total_processing_minutes": 12000},
            {"stat_date": DAY + timedelta(days=1), "facility_id": "DC-01", "facility_type": "CENTRAL_DC",
             "region": "수도권", "processed_orders": 100, "inbound_quantity": 0, "outbound_quantity": 900,
             "work_hours": 10, "total_processing_minutes": 3000},
            {"stat_date": DAY, "facility_id": "DC-02", "facility_type": "REGIONAL_DC", "region": "강원",
             "processed_orders": 150, "inbound_quantity": 980, "outbound_quantity": 1510,
             "work_hours": 30, "total_processing_minutes": 4500},
        ])
        insert(conn, "analytics_delivery_daily", [
            {"stat_date": DAY, "facility_id": "DC-01", "facility_type": "CENTRAL_DC", "region": "수도권",
             "total_shipments": 480, "delayed_shipments": 0, "total_delay_minutes": 0},
            {"stat_date": DAY, "facility_id": "DC-02", "facility_type": "REGIONAL_DC", "region": "강원",
             "total_shipments": 20, "delayed_shipments": 9, "total_delay_minutes": 540},
        ])
        insert(conn, "analytics_replenishment_daily", [
            {"stat_date": DAY, "store_facility_id": "ST-01", "source_facility_id": "DC-01", "region": "수도권",
             "request_count": 2, "requested_quantity": 260, "fulfilled_quantity": 90, "completed_count": 1,
             "total_lead_time_hours": 30, "stockout_count": 6},
            {"stat_date": DAY, "store_facility_id": "ST-02", "source_facility_id": "DC-03", "region": "호남",
             "request_count": 1, "requested_quantity": 180, "fulfilled_quantity": 180, "completed_count": 1,
             "total_lead_time_hours": 12, "stockout_count": 0},
        ])
        insert(conn, "analytics_demand_daily", [
            {"stat_date": DAY, "facility_id": "DC-01", "facility_type": "CENTRAL_DC", "region": "수도권",
             "sku_id": "SKIN-001", "demand_quantity": 100},
            {"stat_date": DAY, "facility_id": "DC-01", "facility_type": "CENTRAL_DC", "region": "수도권",
             "sku_id": "MAKE-001", "demand_quantity": 50},
            {"stat_date": DAY + timedelta(days=2), "facility_id": "DC-01", "facility_type": "CENTRAL_DC",
             "region": "수도권", "sku_id": "SKIN-001", "demand_quantity": 200},
        ])
    yield engine
    engine.dispose()


def condition(**kwargs):
    return AnalyticsFilter(start_date=DAY, end_date=DAY + timedelta(days=2), **kwargs)


def test_productivity_sql_sums_by_facility_and_filters(engine):
    with engine.connect() as conn:
        rows = repository.fetch_facility_productivity(conn, condition())
        central = repository.fetch_facility_productivity(conn, condition(facility_type=FacilityType.CENTRAL_DC))
        region = repository.fetch_facility_productivity(conn, condition(region="강원"))

    by_id = {row["facility_id"]: row for row in rows}
    assert by_id["DC-01"]["outbound_quantity"] == 4000
    assert float(by_id["DC-01"]["work_hours"]) == 60
    assert [row["facility_id"] for row in central] == ["DC-01"]
    assert [row["facility_id"] for row in region] == ["DC-02"]


def test_period_filter_excludes_outside_dates(engine):
    with engine.connect() as conn:
        rows = repository.fetch_facility_productivity(conn, AnalyticsFilter(start_date=DAY, end_date=DAY))

    assert {row["facility_id"]: row["outbound_quantity"] for row in rows} == {"DC-01": 3100, "DC-02": 1510}


def test_productivity_service_computes_rates(engine):
    result = AnalyticsService(engine).get_facility_productivity(condition())

    first = result.items[0]
    assert first.facility_id == "DC-01"  # 시간당 출고량 높은 순
    assert first.outbound_per_hour == 66.67  # 4000 / 60
    assert first.avg_processing_minutes == 30.0  # 15000 / 500


def test_delivery_delay_service(engine):
    result = AnalyticsService(engine).get_delivery_delays(condition())

    worst = result.items[0]
    assert (worst.facility_id, worst.delay_rate, worst.avg_delay_minutes) == ("DC-02", 0.45, 60.0)


def test_replenishment_service_filters_store_or_source(engine):
    service = AnalyticsService(engine)

    all_items = service.get_replenishment_efficiency(condition()).items
    by_source = service.get_replenishment_efficiency(condition(facility_id="DC-01")).items

    assert all_items[0].store_facility_id == "ST-01"  # 충족률 낮은 순
    assert all_items[0].fill_rate == 0.3462
    assert all_items[0].avg_lead_time_hours == 30.0
    assert [item.store_facility_id for item in by_source] == ["ST-01"]


def test_demand_forecast_service(engine):
    result = AnalyticsService(engine).get_demand_forecast(condition(), horizon_days=2)

    actual = [(item.forecast_date, item.actual_quantity) for item in result.items if item.actual_quantity is not None]
    forecast = [(item.forecast_date, item.forecast_quantity) for item in result.items if item.forecast_quantity]
    assert actual == [(DAY, 150.0), (DAY + timedelta(days=1), 0.0), (DAY + timedelta(days=2), 200.0)]
    assert forecast == [(DAY + timedelta(days=3), 116.67), (DAY + timedelta(days=4), 116.67)]


def test_demand_forecast_filters_sku(engine):
    result = AnalyticsService(engine).get_demand_forecast(condition(), horizon_days=1, sku_id="MAKE-001")

    assert [item.actual_quantity for item in result.items if item.actual_quantity is not None] == [50.0, 0.0, 0.0]


def test_anomalies_service_detects_delay_and_stockout(engine):
    result = AnalyticsService(engine).get_anomalies(condition())

    found = [(item.anomaly_type, item.severity, item.facility_id) for item in result.items]
    assert ("DELIVERY_DELAY", "CRITICAL", "DC-02") in found
    assert ("STOCKOUT", "CRITICAL", "ST-01") in found
    assert found[0][1] == "CRITICAL"


def test_anomalies_service_detects_throughput_spike(engine):
    with engine.begin() as conn:
        insert(conn, "analytics_facility_daily", [
            {"stat_date": DAY + timedelta(days=d), "facility_id": "DC-09", "facility_type": "REGIONAL_DC",
             "region": "영남", "processed_orders": 0, "inbound_quantity": 0,
             "outbound_quantity": 1000 if d == 0 else 100 + d % 3, "work_hours": 0, "total_processing_minutes": 0}
            for d in range(-7, 1)
        ])

    result = AnalyticsService(engine).get_anomalies(AnalyticsFilter(start_date=DAY, end_date=DAY, facility_id="DC-09"))

    assert [(item.anomaly_type, item.detected_on) for item in result.items] == [("THROUGHPUT_SPIKE", DAY)]


def test_facility_directory_sql_lists_facilities_with_type(engine):
    with engine.connect() as conn:
        rows = repository.fetch_facility_directory(conn, condition())
        central = repository.fetch_facility_directory(conn, condition(facility_type=FacilityType.CENTRAL_DC))

    assert {row["facility_id"]: row["facility_type"] for row in rows} == {"DC-01": "CENTRAL_DC", "DC-02": "REGIONAL_DC"}
    assert [row["facility_id"] for row in central] == ["DC-01"]


def test_summary_service_sums_before_ratio(engine):
    summary = AnalyticsService(engine).get_summary(condition())

    assert (summary.outbound_quantity, summary.work_hours) == (5510, 90.0)
    assert summary.outbound_per_hour == 61.22  # 5510 / 90, 거점별 생산성의 평균이 아님
    assert (summary.total_shipments, summary.delayed_shipments, summary.delay_rate) == (500, 9, 0.018)
    assert (summary.requested_quantity, summary.fulfilled_quantity, summary.fill_rate) == (440, 270, 0.6136)
    assert summary.forecast_date == DAY + timedelta(days=3)
    assert summary.forecast_quantity == 50.0  # 마지막 7일 이동평균 (150 + 0 + 200) / 7, 데이터 없는 날은 0
    assert summary.critical_anomalies >= 2


def test_summary_service_returns_none_without_data(engine):
    empty = AnalyticsService(engine).get_summary(condition(region="제주"))

    assert (empty.outbound_per_hour, empty.delay_rate, empty.fill_rate, empty.forecast_quantity) == (None,) * 4
    assert (empty.critical_anomalies, empty.warning_anomalies) == (0, 0)


def test_facility_comparison_service_merges_metrics(engine):
    items = AnalyticsService(engine).get_facility_comparison(condition()).items

    assert [item.facility_id for item in items] == ["DC-01", "DC-02"]  # 중앙센터 → 지역센터 순
    dc01, dc02 = items
    assert (dc01.outbound_quantity, dc01.outbound_per_hour, dc01.delay_rate) == (4000, 66.67, 0.0)
    assert dc01.forecast_quantity is not None
    assert (dc02.delay_rate, dc02.critical_anomalies, dc02.forecast_quantity) == (0.45, 1, None)
    assert dc02.fill_rate is None  # 매장 지표는 센터에 없음
