# [기능 B 소유] 분석 더미 데이터 생성 스크립트(scripts/seed_analytics.py) 테스트입니다.
from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.pool import StaticPool

from scripts import seed_analytics as seed
from services.analytics.schemas.admin import AnalyticsFilter
from services.analytics.services.analytics_service import AnalyticsService
from services.analytics.tests.test_analytics_repository import run_ddl

END = date(2026, 12, 18)
DAYS = 30
START = END - timedelta(days=DAYS - 1)


def load(rows):
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    with engine.begin() as conn:
        run_ddl(conn)
        for statement in seed.to_sql(rows, START, END).split(";\n"):
            body = "\n".join(line for line in statement.splitlines() if not line.startswith("--"))
            if body.strip():
                conn.execute(text(body))
    return engine


@pytest.fixture
def rows():
    return seed.generate(END, DAYS, seed=42)


def test_generate_is_deterministic(rows):
    assert seed.generate(END, DAYS, seed=42) == rows
    assert seed.generate(END, DAYS, seed=7) != rows


def test_generate_respects_invariants(rows):
    assert all(START <= row["stat_date"] <= END for table in rows.values() for row in table)
    assert all(row["delayed_shipments"] <= row["total_shipments"] for row in rows["analytics_delivery_daily"])
    assert all(
        row["fulfilled_quantity"] <= row["requested_quantity"] for row in rows["analytics_replenishment_daily"]
    )
    facility_types = {row["facility_type"] for row in rows["analytics_facility_daily"]}
    assert facility_types == {"CENTRAL_DC", "REGIONAL_DC", "HUB", "TERMINAL"}
    assert len(rows["analytics_facility_daily"]) == DAYS * 6
    assert len(rows["analytics_demand_daily"]) == DAYS * 7 * len(seed.SKUS)  # 센터 4 + 매장 3


def test_generate_rejects_invalid_days():
    with pytest.raises(ValueError):
        seed.generate(END, 0)


def test_generated_sql_loads_and_injected_anomalies_are_detected(rows):
    engine = load(rows)
    try:
        result = AnalyticsService(engine).get_anomalies(AnalyticsFilter(start_date=START, end_date=END))
    finally:
        engine.dispose()

    found = {(item.anomaly_type, item.facility_id, item.detected_on) for item in result.items}
    assert ("THROUGHPUT_SPIKE", "DC-04", END - timedelta(days=3)) in found
    assert ("DELIVERY_DELAY", "DC-02", END) in found
    assert ("STOCKOUT", "ST-01", END - timedelta(days=1)) in found


def test_no_anomalies_option_skips_injected_data():
    engine = load(seed.generate(END, DAYS, seed=42, anomalies=False))
    try:
        result = AnalyticsService(engine).get_anomalies(AnalyticsFilter(start_date=START, end_date=END))
    finally:
        engine.dispose()

    found = {(item.anomaly_type, item.facility_id, item.severity) for item in result.items}
    assert ("DELIVERY_DELAY", "DC-02", "CRITICAL") not in found
    assert ("STOCKOUT", "ST-01", "CRITICAL") not in found  # 기본 데이터의 결품은 하루 최대 2건


def test_sql_is_rerunnable(rows):
    engine = load(rows)
    try:
        with engine.begin() as conn:
            for statement in seed.to_sql(rows, START, END).split(";\n"):
                body = "\n".join(line for line in statement.splitlines() if not line.startswith("--"))
                if body.strip():
                    conn.execute(text(body))
            count = conn.execute(text("SELECT COUNT(*) FROM analytics_facility_daily")).scalar()
    finally:
        engine.dispose()

    assert count == DAYS * 6


def test_main_without_output_changes_nothing(capsys):
    seed.main(["--days", "3", "--end-date", "2026-12-18"])

    assert "요약만 출력" in capsys.readouterr().out


def test_main_writes_sql_file(tmp_path):
    output = tmp_path / "seed.sql"

    seed.main(["--days", "3", "--end-date", "2026-12-18", "--output", str(output)])

    content = output.read_text(encoding="utf-8")
    assert content.count("DELETE FROM") == 4
    assert "INSERT INTO analytics_demand_daily" in content
