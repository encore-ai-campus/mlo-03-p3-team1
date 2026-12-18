# [기능 A 소유] Level 1. 전국 물류 네트워크 요청·응답 스키마를 정의합니다.
# 지도에서 물류 거점, 재고 상태, 운송 경로, 이동 중인 차량을 확인하는 데 사용합니다.
# 데이터 분석(analytics) 모듈의 스키마를 import하지 않습니다.
from datetime import datetime

from pydantic import BaseModel, ConfigDict

from ...common.enums import AlertLevel, FacilityType


class NetworkOverviewResponse(BaseModel):
    # 지도 상단 요약: 물류 거점 수, 운행 중 차량, 처리 지연 건수
    facility_count: int
    vehicles_in_transit: int
    delayed_count: int


class FacilityMarkerResponse(BaseModel):
    # 지도 마커 표시용 최소 정보
    model_config = ConfigDict(from_attributes=True)

    facility_id: str
    facility_name: str
    facility_type: FacilityType
    latitude: float
    longitude: float
    region: str | None = None
    status: str  # 운영 상태 (ACTIVE, INACTIVE 등)
    alert_level: AlertLevel = AlertLevel.NORMAL  # 재고 부족·배송 지연 기준 정상·주의·위험


class FacilityDetailResponse(FacilityMarkerResponse):
    address: str | None = None
    capacity: int | None = None
    parent_facility_id: str | None = None  # 물류센터 내부 창고이면 상위 시설 ID, 독립 시설이면 None


class FacilitySummaryResponse(BaseModel):
    # 시설 선택 시 패널에 보여줄 간략 현황
    facility_id: str
    on_hand_quantity: int
    inbound_today: int
    outbound_today: int


class RoutePoint(BaseModel):
    sequence: int
    latitude: float
    longitude: float


class TransportRouteResponse(BaseModel):
    route_id: str
    origin_facility_id: str
    destination_facility_id: str
    distance_m: int
    estimated_duration_sec: int
    source: str  # SIMULATION, HAVERSINE, ROUTING_API 등 경로 데이터 출처
    points: list[RoutePoint] = []


class VehicleResponse(BaseModel):
    vehicle_id: str
    vehicle_number: str
    vehicle_type: str
    status: str  # 대기, 운행, 정차, 정비
    current_facility_id: str | None = None
    trip_id: str | None = None
    latitude: float | None = None  # 최신 위치 이벤트 기준
    longitude: float | None = None
    recorded_at: datetime | None = None
