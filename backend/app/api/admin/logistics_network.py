# [기능 A 소유] Level 1. 전국 물류 네트워크 관리자 API입니다.
# 경로 접두사 /api/v1/admin/logistics-network 는 api/admin/router.py에서 등록합니다.
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import Engine

from ...common.enums import FacilityType
from ...common.response import ApiResponse, ok
from ...database.dependencies import get_db_engine
from ...schemas.admin.logistics_network import (
    FacilityDetailResponse,
    FacilityMarkerResponse,
    FacilitySummaryResponse,
    NetworkOverviewResponse,
    TransportRouteResponse,
    VehicleResponse,
)
from ...services.admin.logistics_network_service import LogisticsNetworkService

router = APIRouter()


def get_logistics_network_service(engine: Annotated[Engine, Depends(get_db_engine)]) -> LogisticsNetworkService:
    return LogisticsNetworkService(engine)


ServiceDep = Annotated[LogisticsNetworkService, Depends(get_logistics_network_service)]
FacilityIdPath = Annotated[str, Path(max_length=30)]
FacilityIdQuery = Annotated[str | None, Query(max_length=30)]


@router.get("/overview", response_model=ApiResponse[NetworkOverviewResponse])
def get_overview(service: ServiceDep):
    return ok(service.get_overview())


@router.get("/facilities", response_model=ApiResponse[list[FacilityMarkerResponse]])
def list_facilities(
    service: ServiceDep,
    facility_type: FacilityType | None = None,
    region: Annotated[str | None, Query(max_length=50)] = None,
    keyword: Annotated[str | None, Query(max_length=100)] = None,
    include_children: bool = False,
):
    return ok(service.list_facilities(facility_type, region, keyword, include_children))


@router.get("/facilities/{facility_id}", response_model=ApiResponse[FacilityDetailResponse])
def get_facility(facility_id: FacilityIdPath, service: ServiceDep):
    return ok(service.get_facility(facility_id))


@router.get("/facilities/{facility_id}/summary", response_model=ApiResponse[FacilitySummaryResponse])
def get_facility_summary(facility_id: FacilityIdPath, service: ServiceDep):
    return ok(service.get_facility_summary(facility_id))


@router.get("/routes", response_model=ApiResponse[list[TransportRouteResponse]])
def list_routes(
    service: ServiceDep,
    origin_facility_id: FacilityIdQuery = None,
    destination_facility_id: FacilityIdQuery = None,
):
    return ok(service.list_routes(origin_facility_id, destination_facility_id))


@router.get("/vehicles", response_model=ApiResponse[list[VehicleResponse]])
def list_vehicles(service: ServiceDep, status: Annotated[str | None, Query(max_length=20)] = None):
    return ok(service.list_vehicles(status))
