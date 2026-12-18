# [기능 A 소유] Level 1. 전국 물류 네트워크 관리자 API입니다.
# 경로 접두사 /api/v1/admin/logistics-network 는 api/admin/router.py에서 등록합니다.
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from ...common.response import ApiResponse, ok
from ...database.dependencies import get_db_engine
from ...schemas.admin.logistics_network import CenterResponse
from ...services.admin.logistics_network_service import LogisticsNetworkService

router = APIRouter()


def get_logistics_network_service(engine: Annotated[Engine, Depends(get_db_engine)]) -> LogisticsNetworkService:
    return LogisticsNetworkService(engine)


ServiceDep = Annotated[LogisticsNetworkService, Depends(get_logistics_network_service)]


@router.get("/centers", response_model=ApiResponse[list[CenterResponse]])
def list_centers(service: ServiceDep, region: Annotated[str | None, Query(max_length=50)] = None):
    return ok(service.list_centers(region=region))


@router.get("/centers/{center_id}", response_model=ApiResponse[CenterResponse])
def get_center(center_id: int, service: ServiceDep):
    return ok(service.get_center(center_id))
