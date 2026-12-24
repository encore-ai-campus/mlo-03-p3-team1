# [기능 B 소유] 데이터 분석 전용 일별 집계 테이블의 더미 데이터를 생성합니다.
#
# 대상 테이블: sql/modules/analytics.sql (analytics_facility_daily, analytics_delivery_daily,
#              analytics_replenishment_daily, analytics_demand_daily)
# 이 스크립트는 테이블을 만들지 않습니다. 테이블 생성은 승인 후 별도로 진행합니다.
#
# 사용 예 (backend/ 에서 실행):
#   python -m scripts.seed_analytics                              # 생성 요약만 출력 (DB 변경 없음)
#   python -m scripts.seed_analytics --output analytics_seed.sql  # INSERT SQL 파일 생성
#   python -m scripts.seed_analytics --apply                      # .env의 DB에 적재 (기간 내 기존 데이터 삭제 후 삽입)
#   python -m scripts.seed_analytics --days 30 --end-date 2026-12-18 --seed 7 --no-anomalies
import argparse
import random
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

TABLES = (
    "analytics_facility_daily",
    "analytics_delivery_daily",
    "analytics_replenishment_daily",
    "analytics_demand_daily",
)


@dataclass(frozen=True)
class Facility:
    facility_id: str
    name: str
    facility_type: str  # common.enums.FacilityType 값 (2026-12-18 회의록 기준)
    region: str
    base_outbound: int = 0  # 하루 평균 출고(처리)량
    outbound_per_hour: float = 0  # 기준 생산성
    minutes_per_order: float = 0  # 주문(건)당 평균 처리 시간
    delay_rate: float = 0  # 기준 배송 지연율
    source_facility_id: str | None = None  # 매장의 보충 센터
    fill_rate: float = 1.0  # 매장 보충 기준 충족률


# 프론트 관리자 화면(frontend/admin/src/shared/simulation.js)과 같은 ID를 쓴다. 독립 창고는 두지 않는다.
FACILITIES = (
    Facility("DC-01", "이천 중앙센터", "CENTRAL_DC", "수도권", 3100, 62, 25, 0.010),
    Facility("DC-02", "원주 센터", "REGIONAL_DC", "강원", 1500, 50, 28, 0.030),
    Facility("DC-03", "광주 센터", "REGIONAL_DC", "호남", 1900, 48, 27, 0.015),
    Facility("DC-04", "대구 센터", "REGIONAL_DC", "영남", 2200, 64, 24, 0.020),
    Facility("HB-01", "대전 허브", "HUB", "충청", 3500, 110, 6, 0.012),
    Facility("TM-01", "부산 터미널", "TERMINAL", "영남", 1500, 56, 9, 0.025),
    Facility("ST-01", "강남 매장", "STORE", "수도권", source_facility_id="DC-01", fill_rate=0.65),
    Facility("ST-02", "전주 매장", "STORE", "호남", source_facility_id="DC-03", fill_rate=0.95),
    Facility("ST-03", "해운대 매장", "STORE", "영남", source_facility_id="DC-04", fill_rate=0.90),
)

# docs/product_category.txt 대분류에서 고른 가상 SKU와 수요 비중
SKUS = (
    ("SKIN-001", 0.18),  # 스킨케어 / 크림
    ("SKIN-002", 0.14),  # 스킨케어 / 에센스·세럼·앰플
    ("MASK-001", 0.10),  # 마스크팩 / 시트팩
    ("CLEAN-001", 0.10),  # 클렌징 / 폼·젤
    ("SUN-001", 0.12),  # 선케어 / 선크림
    ("MAKE-001", 0.12),  # 메이크업 / 립
    ("MAKE-002", 0.08),  # 메이크업 / 베이스
    ("HAIR-001", 0.07),  # 헤어케어 / 샴푸
    ("BODY-001", 0.06),  # 바디케어 / 바디로션
    ("NAIL-001", 0.03),  # 네일 / 일반네일
)

CENTER_TYPES = {"CENTRAL_DC", "REGIONAL_DC"}
THROUGHPUT_TYPES = CENTER_TYPES | {"HUB", "TERMINAL"}
ONLINE_DEMAND_SHARE = 0.35  # 센터 출고량 중 해당 센터 지역 수요로 잡는 비율
STORE_BASE_DEMAND = 160  # 매장 하루 평균 판매량

# 이상 감지 확인용으로 넣는 데이터 (조회 마지막 날 기준 상대 일자)
ANOMALY_SPIKE = ("DC-04", 3, 3.0)  # 대구 센터, 3일 전, 출고량 3배
ANOMALY_DELAY = ("DC-02", (0, 1), 0.45)  # 원주 센터, 최근 2일, 지연율 45%
ANOMALY_STOCKOUT = ("ST-01", 1, 6)  # 강남 매장, 1일 전, 결품 6건


def _weekday_factor(day: date, facility_type: str) -> float:
    weekend = day.weekday() >= 5
    if facility_type == "STORE":
        return 1.25 if weekend else 1.0  # 매장은 주말 판매 증가
    return 0.7 if weekend else 1.0  # 물류는 주말 처리량 감소


def _noise(rng: random.Random, spread: float = 0.08) -> float:
    return max(0.5, rng.gauss(1.0, spread))


def generate(end_date: date, days: int, seed: int = 42, anomalies: bool = True) -> dict[str, list[dict]]:
    """테이블별 행 목록을 만든다. 같은 seed와 기간이면 항상 같은 결과를 돌려준다."""
    if days < 1:
        raise ValueError("days는 1 이상이어야 합니다.")
    rng = random.Random(seed)
    start_date = end_date - timedelta(days=days - 1)
    rows: dict[str, list[dict]] = {table: [] for table in TABLES}

    for index in range(days):
        day = start_date + timedelta(days=index)
        days_before_end = (end_date - day).days
        trend = 1 + 0.002 * index  # 완만한 성장

        for facility in FACILITIES:
            factor = _weekday_factor(day, facility.facility_type) * trend

            if facility.facility_type in THROUGHPUT_TYPES:
                outbound = round(facility.base_outbound * factor * _noise(rng))
                if anomalies and (facility.facility_id, days_before_end) == ANOMALY_SPIKE[:2]:
                    outbound = round(outbound * ANOMALY_SPIKE[2])
                is_center = facility.facility_type in CENTER_TYPES
                processed = max(1, round(outbound / 3)) if is_center else outbound  # 센터는 주문당 평균 3개
                inbound = round(outbound * (0.9 if is_center else 1.0) * _noise(rng, 0.05))
                work_hours = round(outbound / facility.outbound_per_hour * _noise(rng, 0.06), 2)
                rows["analytics_facility_daily"].append({
                    "stat_date": day,
                    "facility_id": facility.facility_id,
                    "facility_type": facility.facility_type,
                    "region": facility.region,
                    "processed_orders": processed,
                    "inbound_quantity": inbound,
                    "outbound_quantity": outbound,
                    "work_hours": work_hours,
                    "total_processing_minutes": round(processed * facility.minutes_per_order * _noise(rng), 2),
                })

                shipments = processed
                delay_rate = facility.delay_rate * _noise(rng, 0.4)
                if anomalies and facility.facility_id == ANOMALY_DELAY[0] and days_before_end in ANOMALY_DELAY[1]:
                    delay_rate = ANOMALY_DELAY[2]
                delayed = min(shipments, round(shipments * delay_rate))
                rows["analytics_delivery_daily"].append({
                    "stat_date": day,
                    "facility_id": facility.facility_id,
                    "facility_type": facility.facility_type,
                    "region": facility.region,
                    "total_shipments": shipments,
                    "delayed_shipments": delayed,
                    "total_delay_minutes": round(delayed * max(10.0, rng.gauss(45, 15)), 2),
                })

                if is_center:
                    online_demand = outbound * ONLINE_DEMAND_SHARE
                    rows["analytics_demand_daily"].extend(_demand_rows(rng, day, facility, online_demand))

            elif facility.facility_type == "STORE":
                store_demand = STORE_BASE_DEMAND * factor * _noise(rng, 0.12)
                rows["analytics_demand_daily"].extend(_demand_rows(rng, day, facility, store_demand))

                request_count = rng.choices((0, 1, 2), weights=(0.45, 0.4, 0.15))[0]
                requested = sum(rng.randint(50, 150) for _ in range(request_count))
                fill_rate = min(1.0, facility.fill_rate * _noise(rng, 0.1))
                fulfilled = min(requested, round(requested * fill_rate))
                stockouts = rng.choices((0, 1, 2), weights=(0.85, 0.12, 0.03))[0]
                if anomalies and (facility.facility_id, days_before_end) == ANOMALY_STOCKOUT[:2]:
                    stockouts = ANOMALY_STOCKOUT[2]
                if request_count or stockouts:
                    rows["analytics_replenishment_daily"].append({
                        "stat_date": day,
                        "store_facility_id": facility.facility_id,
                        "source_facility_id": facility.source_facility_id,
                        "region": facility.region,
                        "request_count": request_count,
                        "requested_quantity": requested,
                        "fulfilled_quantity": fulfilled,
                        "completed_count": request_count,
                        "total_lead_time_hours": round(request_count * max(4.0, rng.gauss(20, 6)), 2),
                        "stockout_count": stockouts,
                    })
    return rows


def _demand_rows(rng: random.Random, day: date, facility: Facility, total: float) -> Iterable[dict]:
    for sku_id, weight in SKUS:
        yield {
            "stat_date": day,
            "facility_id": facility.facility_id,
            "facility_type": facility.facility_type,
            "region": facility.region,
            "sku_id": sku_id,
            "demand_quantity": max(0, round(total * weight * _noise(rng, 0.15))),
        }


def _sql_literal(value) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, (int, float)):
        return repr(value)
    return "'" + str(value).replace("'", "''") + "'"


def to_sql(rows: dict[str, list[dict]], start_date: date, end_date: date, batch_size: int = 500) -> str:
    """기간 내 기존 데이터를 지우고 다시 넣는 SQL. 여러 번 실행해도 결과가 같다."""
    lines = [
        "-- seed_analytics.py로 생성한 분석 더미 데이터",
        f"-- 기간: {start_date} ~ {end_date}",
    ]
    for table in TABLES:
        lines.append(f"DELETE FROM {table} WHERE stat_date BETWEEN '{start_date}' AND '{end_date}';")
    for table in TABLES:
        table_rows = rows[table]
        if not table_rows:
            continue
        columns = list(table_rows[0])
        for offset in range(0, len(table_rows), batch_size):
            values = ",\n".join(
                "(" + ", ".join(_sql_literal(row[column]) for column in columns) + ")"
                for row in table_rows[offset:offset + batch_size]
            )
            lines.append(f"INSERT INTO {table} ({', '.join(columns)}) VALUES\n{values};")
    return "\n".join(lines) + "\n"


def apply_to_database(rows: dict[str, list[dict]], start_date: date, end_date: date) -> None:
    """backend/.env의 DB에 적재한다. 테이블이 없으면 중단한다(테이블을 만들지 않는다)."""
    from dotenv import load_dotenv
    from sqlalchemy import inspect, text

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    from common.core.config import get_settings
    from common.database.connection import get_engine

    settings = get_settings()
    engine = get_engine()
    missing = [table for table in TABLES if not inspect(engine).has_table(table)]
    if missing:
        raise SystemExit(
            f"분석 테이블이 없습니다: {', '.join(missing)}\n"
            "sql/modules/analytics.sql 적용은 승인 후 진행하세요. 이 스크립트는 테이블을 만들지 않습니다."
        )
    print(f"대상 DB: {settings.db_host}:{settings.db_port}/{settings.db_name}")
    with engine.begin() as conn:
        for table in TABLES:
            conn.execute(
                text(f"DELETE FROM {table} WHERE stat_date BETWEEN :start_date AND :end_date"),
                {"start_date": start_date, "end_date": end_date},
            )
        for table in TABLES:
            if rows[table]:
                columns = list(rows[table][0])
                sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join(':' + c for c in columns)})"
                conn.execute(text(sql), rows[table])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="데이터 분석 일별 집계 테이블 더미 데이터 생성")
    parser.add_argument("--days", type=int, default=90, help="생성 일수 (기본 90)")
    parser.add_argument("--end-date", type=date.fromisoformat, default=date.today(), help="마지막 일자 YYYY-MM-DD")
    parser.add_argument("--seed", type=int, default=42, help="난수 시드 (같으면 같은 데이터)")
    parser.add_argument("--no-anomalies", action="store_true", help="이상 감지 확인용 데이터를 넣지 않음")
    parser.add_argument("--output", type=Path, help="INSERT SQL을 저장할 파일 경로")
    parser.add_argument("--apply", action="store_true", help=".env의 DB에 적재 (기간 내 기존 데이터 삭제 후 삽입)")
    args = parser.parse_args(argv)

    start_date = args.end_date - timedelta(days=args.days - 1)
    rows = generate(args.end_date, args.days, args.seed, anomalies=not args.no_anomalies)

    print(f"기간: {start_date} ~ {args.end_date} ({args.days}일), seed={args.seed}")
    for table in TABLES:
        print(f"  {table}: {len(rows[table])}행")

    if args.output:
        args.output.write_text(to_sql(rows, start_date, args.end_date), encoding="utf-8")
        print(f"SQL 파일 저장: {args.output}")
    if args.apply:
        apply_to_database(rows, start_date, args.end_date)
        print("DB 적재 완료")
    if not args.output and not args.apply:
        print("요약만 출력했습니다. --output 또는 --apply를 지정하세요.")


if __name__ == "__main__":
    sys.exit(main())
