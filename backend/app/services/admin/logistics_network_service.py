# [기능 A 소유] Level 1. 전국 물류 네트워크 업무 규칙과 트랜잭션을 처리합니다.
# 데이터 분석(analytics) 모듈의 서비스·Repository를 import하지 않습니다.
from sqlalchemy import Engine

from common.enums import FacilityType

# 회의록 결정: 상세 화면 진입은 중앙·지역 물류센터에 한정한다.
DETAIL_VIEW_FACILITY_TYPES = {FacilityType.CENTRAL_DC, FacilityType.REGIONAL_DC}
from common.core.exceptions import InvalidRequestException, NotFoundException
from ...repositories import logistics_network_repository as repository
from ...schemas.admin.logistics_network import (
    FacilityDetailResponse,
    FacilityMarkerResponse,
    FacilitySummaryResponse,
    NetworkOverviewResponse,
    TransportRouteResponse,
    VehicleResponse,
)


class LogisticsNetworkService:
    def __init__(self, engine: Engine):
        self._engine = engine

    def get_overview(self) -> NetworkOverviewResponse:
        with self._engine.begin() as conn:
            row = repository.count_overview(conn)
        return NetworkOverviewResponse.model_validate(row)

    def list_facilities(
        self,
        facility_type: FacilityType | None = None,
        region: str | None = None,
        keyword: str | None = None,
    ) -> list[FacilityMarkerResponse]:
        with self._engine.begin() as conn:
            rows = repository.find_facilities(
                conn,
                facility_type=facility_type.value if facility_type else None,
                region=region,
                keyword=keyword,
            )
        return [FacilityMarkerResponse.model_validate(row) for row in rows]

    def get_facility(self, facility_id: str) -> FacilityDetailResponse:
        with self._engine.begin() as conn:
            row = repository.find_facility_by_id(conn, facility_id)
        if row is None:
            raise self._facility_not_found(facility_id)
        detail = FacilityDetailResponse.model_validate(row)
        detail.has_detail_view = detail.facility_type in DETAIL_VIEW_FACILITY_TYPES
        return detail

    def get_facility_summary(self, facility_id: str) -> FacilitySummaryResponse:
        with self._engine.begin() as conn:
            if repository.find_facility_by_id(conn, facility_id) is None:
                raise self._facility_not_found(facility_id)
            row = repository.find_facility_summary(conn, facility_id)
        if row is None:
            return FacilitySummaryResponse(facility_id=facility_id, on_hand_quantity=0, inbound_today=0, outbound_today=0)
        return FacilitySummaryResponse.model_validate(row)

    def list_routes(
        self,
        origin_facility_id: str | None = None,
        destination_facility_id: str | None = None,
    ) -> list[TransportRouteResponse]:
        if origin_facility_id and origin_facility_id == destination_facility_id:
            raise InvalidRequestException("출발 시설과 도착 시설이 같습니다.", code="SAME_ORIGIN_DESTINATION")
        with self._engine.begin() as conn:
            rows = repository.find_routes(conn, origin_facility_id, destination_facility_id)
        return [TransportRouteResponse.model_validate(row) for row in rows]

    def list_vehicles(self, status: str | None = None) -> list[VehicleResponse]:
        with self._engine.begin() as conn:
            rows = repository.find_vehicles(conn, status=status)
        return [VehicleResponse.model_validate(row) for row in rows]

    @staticmethod
    def _facility_not_found(facility_id: str) -> NotFoundException:
        return NotFoundException(f"물류 시설을 찾을 수 없습니다. facility_id={facility_id}", code="FACILITY_NOT_FOUND")
