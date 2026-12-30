# 출고 작업(피킹·포장·출고) 관리자 API입니다.
# 경로 접두사 /api/v1/admin/shipments 와 관리자 인증은 이 서비스의 router.py에서 등록합니다.
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy import Engine

from common import admin_session
from common.core.permissions import AdminUnauthorized
from common.database.dependencies import get_db_engine
from common.response import ApiResponse, ok

from ..schemas.inventory import WarehouseId
from ..schemas.shipment import (ClaimRequest, EventRequest, EventResult, Shipment, ShipmentSettings, Status,
                                SwitchRequest)
from ..services.shipment_service import ShipmentService

router = APIRouter()
EngineDep = Annotated[Engine, Depends(get_db_engine)]


def get_shipment_service(engine: EngineDep) -> ShipmentService:
    return ShipmentService(engine)


def logged_in_admin(request: Request, engine: EngineDep) -> int:
    """누가 작업했는지 남기는 API용. 공용 토큰으로는 쓸 수 없다."""
    admin = admin_session.find_admin(engine, request.cookies.get(admin_session.ADMIN_COOKIE, ""))
    if admin is None:
        raise AdminUnauthorized("관리자 로그인이 필요합니다.")
    return admin.admin_id


ServiceDep = Annotated[ShipmentService, Depends(get_shipment_service)]
AdminId = Annotated[int, Depends(logged_in_admin)]


@router.get("", response_model=ApiResponse[list[Shipment]])
def shipments(
    service: ServiceDep,
    warehouse_id: Annotated[WarehouseId | None, Query()] = None,
    status: Annotated[Status | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return ok(service.list(warehouse_id=warehouse_id, status=status, limit=limit, offset=offset))


@router.post("/claim", response_model=ApiResponse[Shipment | None])
def claim(service: ServiceDep, admin_id: AdminId, body: ClaimRequest):
    return ok(service.claim(body.warehouse_id, admin_id))


@router.get("/settings", response_model=ApiResponse[ShipmentSettings])
def get_settings(service: ServiceDep):
    return ok(service.settings())


@router.put("/settings", response_model=ApiResponse[ShipmentSettings])
def put_settings(service: ServiceDep, admin_id: AdminId, body: SwitchRequest):
    return ok(service.switch(body.enabled, admin_id), "출고 작업 설정을 바꿨습니다.")


@router.post("/{shipment_id}/events", response_model=ApiResponse[EventResult])
def record_event(service: ServiceDep, admin_id: AdminId, body: EventRequest,
                 shipment_id: Annotated[int, Path(gt=0, le=2**63 - 1)]):
    return ok(service.record(shipment_id, body.event_type, admin_id))
