# 전체 주문 조회 및 상태 관리 API를 정의합니다.
# 경로 접두사 /api/v1/admin/orders 와 관리자 토큰 검증은 api/admin/router.py에서 등록합니다.
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import Engine

from ...common.response import ApiResponse, ok
from ...database.dependencies import get_db_engine
from ...schemas.admin.order import AdminOrderResponse, StageAdvanceRequest, StageAdvanceResponse
from ...services.admin.order_service import AdminOrderService

router = APIRouter()


def get_order_service(engine: Annotated[Engine, Depends(get_db_engine)]) -> AdminOrderService:
    return AdminOrderService(engine)


ServiceDep = Annotated[AdminOrderService, Depends(get_order_service)]


@router.get("", response_model=ApiResponse[list[AdminOrderResponse]])
def list_orders(
    service: ServiceDep,
    stage: Annotated[int | None, Query(ge=0, le=3)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return ok(service.list_orders(stage, limit, offset))


@router.post("/{order_id}/stage", response_model=ApiResponse[StageAdvanceResponse])
def advance_stage(
    service: ServiceDep,
    body: StageAdvanceRequest,
    order_id: Annotated[int, Path(ge=1)],
):
    return ok(service.advance_stage(order_id, body.expected_stage), "주문 단계를 변경했습니다.")
