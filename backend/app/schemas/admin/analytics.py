# [기능 B 소유] Level 4. 데이터 분석 요청·응답 스키마를 정의합니다.
# 물류센터별 생산성, 배송 지연, 재고 조달 효율, 수요 예측, 이상 상황 분석을 다룹니다.
# 물류 네트워크(logistics_network) 모듈의 스키마를 import하지 않습니다. 시설은 facility_id 값으로만 참조합니다.
from datetime import date
from typing import Generic, TypeVar

from pydantic import BaseModel

from ...common.enums import FacilityType

ItemT = TypeVar("ItemT")


class AnalyticsFilter(BaseModel):
    # 모든 분석 API에 공통으로 적용하는 조회 조건
    start_date: date
    end_date: date
    facility_id: str | None = None
    facility_type: FacilityType | None = None
    region: str | None = None


class AnalyticsResult(BaseModel, Generic[ItemT]):
    filter: AnalyticsFilter
    items: list[ItemT]


class FacilityProductivityItem(BaseModel):
    facility_id: str
    processed_orders: int
    inbound_quantity: int
    outbound_quantity: int
    work_hours: float  # 투입 작업 인시
    outbound_per_hour: float | None = None  # 생산성 = 출고량 / 작업 인시
    avg_processing_minutes: float | None = None


class DeliveryDelayItem(BaseModel):
    facility_id: str
    total_shipments: int
    delayed_shipments: int
    delay_rate: float
    avg_delay_minutes: float | None = None


class ReplenishmentEfficiencyItem(BaseModel):
    store_facility_id: str
    source_facility_id: str | None = None
    request_count: int
    requested_quantity: int
    fulfilled_quantity: int
    fill_rate: float | None = None  # 충족률 = 충족 수량 / 요청 수량
    avg_lead_time_hours: float | None = None
    stockout_count: int


class DemandForecastItem(BaseModel):
    facility_id: str
    sku_id: str | None = None  # None이면 시설 전체 합계
    forecast_date: date
    actual_quantity: float | None = None  # 조회 기간 일자는 실제 수요, 예측 일자는 None
    forecast_quantity: float | None = None  # 예측 일자에만 값이 있음


class AnomalyItem(BaseModel):
    anomaly_type: str  # THROUGHPUT_SPIKE, THROUGHPUT_DROP, DELIVERY_DELAY, STOCKOUT
    severity: str  # WARNING, CRITICAL
    facility_id: str
    detected_on: date
    metric_value: float  # 판단에 쓴 값 (출고량, 지연율, 결품 수)
    baseline: float | None = None  # 비교 기준 (처리량 급변: 직전 기간 평균)
    description: str


class AnalyticsSummary(BaseModel):
    # 화면 상단 핵심 지표(KPI)와 이상 징후 건수. 값이 없으면 None
    filter: AnalyticsFilter
    outbound_quantity: int
    work_hours: float
    outbound_per_hour: float | None = None  # 처리 생산성 = 출고량 / 작업 인시
    total_shipments: int
    delayed_shipments: int
    delay_rate: float | None = None  # 배송 지연율 = 지연 건수 / 전체 건수
    requested_quantity: int
    fulfilled_quantity: int
    fill_rate: float | None = None  # 재고 보충률 = 충족 수량 / 요청 수량
    forecast_date: date  # end_date 다음 날
    forecast_quantity: float | None = None  # 예상 수요 합계
    critical_anomalies: int
    warning_anomalies: int


class FacilityComparisonItem(BaseModel):
    # 거점별 비교 표 한 행. 거점 이름은 물류 네트워크 API의 facility_id로 매칭한다.
    facility_id: str
    facility_type: str | None = None
    region: str | None = None
    outbound_quantity: int | None = None
    outbound_per_hour: float | None = None
    delay_rate: float | None = None
    fill_rate: float | None = None  # 매장만 값이 있음
    avg_lead_time_hours: float | None = None  # 매장만 값이 있음
    forecast_quantity: float | None = None  # 다음 날 예상 수요
    critical_anomalies: int = 0
    warning_anomalies: int = 0
