# [기능 B 소유] Level 4. 데이터 분석 업무 규칙(조회 조건 검증, 지표 계산, 예측, 이상 감지)을 처리합니다.
# 물류 네트워크(logistics_network) 모듈의 서비스·Repository를 import하지 않습니다.
from collections import defaultdict
from datetime import date, timedelta
from typing import Any

from sqlalchemy import Engine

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
from . import analytics_calculator as calc

MAX_PERIOD_DAYS = 366
MAX_FORECAST_HISTORY_DAYS = 90
MAX_FORECAST_HORIZON_DAYS = 30
SEVERITY_ORDER = {"CRITICAL": 0, "WARNING": 1}


def _to_date(value: Any) -> date:
    # MariaDB는 date, SQLite는 'YYYY-MM-DD' 문자열로 돌려준다.
    return value if isinstance(value, date) else date.fromisoformat(str(value))


class AnalyticsService:
    def __init__(self, engine: Engine):
        self._engine = engine

    def get_facility_productivity(self, condition: AnalyticsFilter) -> AnalyticsResult[FacilityProductivityItem]:
        self._validate_period(condition, MAX_PERIOD_DAYS)
        with self._engine.begin() as conn:
            rows = repository.fetch_facility_productivity(conn, condition)
        items = [
            FacilityProductivityItem(
                facility_id=row["facility_id"],
                processed_orders=int(row["processed_orders"]),
                inbound_quantity=int(row["inbound_quantity"]),
                outbound_quantity=int(row["outbound_quantity"]),
                work_hours=float(row["work_hours"]),
                outbound_per_hour=calc.safe_ratio(row["outbound_quantity"], row["work_hours"], digits=2),
                avg_processing_minutes=calc.safe_ratio(
                    row["total_processing_minutes"], row["processed_orders"], digits=2
                ),
            )
            for row in rows
        ]
        items.sort(key=lambda item: (item.outbound_per_hour is None, -(item.outbound_per_hour or 0)))
        return AnalyticsResult(filter=condition, items=items)

    def get_delivery_delays(self, condition: AnalyticsFilter) -> AnalyticsResult[DeliveryDelayItem]:
        self._validate_period(condition, MAX_PERIOD_DAYS)
        with self._engine.begin() as conn:
            rows = repository.fetch_delivery_delays(conn, condition)
        items = [
            DeliveryDelayItem(
                facility_id=row["facility_id"],
                total_shipments=int(row["total_shipments"]),
                delayed_shipments=int(row["delayed_shipments"]),
                delay_rate=calc.safe_ratio(row["delayed_shipments"], row["total_shipments"]) or 0.0,
                avg_delay_minutes=calc.safe_ratio(row["total_delay_minutes"], row["delayed_shipments"], digits=2),
            )
            for row in rows
        ]
        items.sort(key=lambda item: -item.delay_rate)
        return AnalyticsResult(filter=condition, items=items)

    def get_replenishment_efficiency(self, condition: AnalyticsFilter) -> AnalyticsResult[ReplenishmentEfficiencyItem]:
        self._validate_period(condition, MAX_PERIOD_DAYS)
        with self._engine.begin() as conn:
            rows = repository.fetch_replenishment_efficiency(conn, condition)
        items = [
            ReplenishmentEfficiencyItem(
                store_facility_id=row["store_facility_id"],
                source_facility_id=row["source_facility_id"],
                request_count=int(row["request_count"]),
                requested_quantity=int(row["requested_quantity"]),
                fulfilled_quantity=int(row["fulfilled_quantity"]),
                fill_rate=calc.safe_ratio(row["fulfilled_quantity"], row["requested_quantity"]),
                avg_lead_time_hours=calc.safe_ratio(row["total_lead_time_hours"], row["completed_count"], digits=2),
                stockout_count=int(row["stockout_count"]),
            )
            for row in rows
        ]
        items.sort(key=lambda item: (item.fill_rate is None, item.fill_rate or 0))
        return AnalyticsResult(filter=condition, items=items)

    def get_demand_forecast(
        self,
        condition: AnalyticsFilter,
        horizon_days: int = 7,
        sku_id: str | None = None,
    ) -> AnalyticsResult[DemandForecastItem]:
        # start_date~end_date는 예측에 쓰는 과거 실적 기간이다. 예측은 end_date 다음 날부터 horizon_days일.
        self._validate_period(condition, MAX_FORECAST_HISTORY_DAYS)
        if not 1 <= horizon_days <= MAX_FORECAST_HORIZON_DAYS:
            raise InvalidRequestException(
                f"예측 기간은 1~{MAX_FORECAST_HORIZON_DAYS}일입니다.", code="INVALID_HORIZON"
            )
        with self._engine.begin() as conn:
            rows = repository.fetch_daily_demand(conn, condition, sku_id)

        by_facility: dict[str, dict[date, float]] = defaultdict(dict)
        for row in rows:
            by_facility[row["facility_id"]][_to_date(row["stat_date"])] = float(row["demand_quantity"])

        items: list[DemandForecastItem] = []
        for facility_id in sorted(by_facility):
            series = calc.fill_daily_series(by_facility[facility_id], condition.start_date, condition.end_date)
            items.extend(
                DemandForecastItem(facility_id=facility_id, sku_id=sku_id, forecast_date=day, actual_quantity=value)
                for day, value in series
            )
            forecasts = calc.moving_average_forecast([value for _, value in series], horizon_days)
            items.extend(
                DemandForecastItem(
                    facility_id=facility_id,
                    sku_id=sku_id,
                    forecast_date=condition.end_date + timedelta(days=offset + 1),
                    forecast_quantity=value,
                )
                for offset, value in enumerate(forecasts)
            )
        return AnalyticsResult(filter=condition, items=items)

    def get_anomalies(self, condition: AnalyticsFilter) -> AnalyticsResult[AnomalyItem]:
        self._validate_period(condition, MAX_PERIOD_DAYS)
        baseline_start = condition.start_date - timedelta(days=calc.SPIKE_WINDOW_DAYS)
        with self._engine.begin() as conn:
            outbound_rows = repository.fetch_daily_outbound(conn, condition, baseline_start)
            delivery_rows = repository.fetch_daily_delivery(conn, condition)
            stockout_rows = repository.fetch_daily_stockouts(conn, condition)

        items = (
            self._throughput_anomalies(outbound_rows, baseline_start, condition)
            + self._delay_anomalies(delivery_rows)
            + self._stockout_anomalies(stockout_rows)
        )
        items.sort(key=lambda item: (SEVERITY_ORDER[item.severity], -item.detected_on.toordinal(), item.facility_id))
        return AnalyticsResult(filter=condition, items=items)

    @staticmethod
    def _throughput_anomalies(rows, baseline_start: date, condition: AnalyticsFilter) -> list[AnomalyItem]:
        by_facility: dict[str, dict[date, float]] = defaultdict(dict)
        for row in rows:
            by_facility[row["facility_id"]][_to_date(row["stat_date"])] = float(row["outbound_quantity"])
        items = []
        for facility_id, values in by_facility.items():
            series = calc.fill_daily_series(values, baseline_start, condition.end_date)
            for found in calc.detect_throughput_spikes(series):
                if found["detected_on"] < condition.start_date:
                    continue
                direction = "급증" if found["anomaly_type"] == "THROUGHPUT_SPIKE" else "급감"
                items.append(
                    AnomalyItem(
                        facility_id=facility_id,
                        description=f"출고량 {direction}: {found['metric_value']:.0f} (직전 평균 {found['baseline']:.0f})",
                        **found,
                    )
                )
        return items

    @staticmethod
    def _delay_anomalies(rows) -> list[AnomalyItem]:
        items = []
        for row in rows:
            total, delayed = int(row["total_shipments"]), int(row["delayed_shipments"])
            severity = calc.classify_delay(total, delayed)
            if severity is None:
                continue
            rate = delayed / total
            items.append(
                AnomalyItem(
                    anomaly_type="DELIVERY_DELAY",
                    severity=severity,
                    facility_id=row["facility_id"],
                    detected_on=_to_date(row["stat_date"]),
                    metric_value=round(rate, 4),
                    description=f"배송 지연 집중: {delayed}/{total}건 ({rate:.0%})",
                )
            )
        return items

    @staticmethod
    def _stockout_anomalies(rows) -> list[AnomalyItem]:
        items = []
        for row in rows:
            count = int(row["stockout_count"])
            severity = calc.classify_stockout(count)
            if severity is None:
                continue
            items.append(
                AnomalyItem(
                    anomaly_type="STOCKOUT",
                    severity=severity,
                    facility_id=row["facility_id"],
                    detected_on=_to_date(row["stat_date"]),
                    metric_value=count,
                    description=f"매장 결품 {count}건",
                )
            )
        return items

    @staticmethod
    def _validate_period(condition: AnalyticsFilter, max_days: int) -> None:
        if condition.start_date > condition.end_date:
            raise InvalidRequestException("start_date는 end_date보다 늦을 수 없습니다.", code="INVALID_PERIOD")
        if (condition.end_date - condition.start_date).days >= max_days:
            raise InvalidRequestException(f"조회 기간은 최대 {max_days}일입니다.", code="PERIOD_TOO_LONG")
