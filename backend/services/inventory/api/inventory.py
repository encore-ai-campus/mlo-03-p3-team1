# 관리자 재고 입고·조정·이동과 재고 이동 이력 조회 API입니다.
# 경로 접두사 /api/v1/admin/inventory 와 관리자 토큰 검증은 이 서비스의 router.py에서 등록합니다.
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from common.database.dependencies import get_db_engine
from common.response import ApiResponse, ok

from .integrated_stock import router as integrated_stock_router
from ..schemas.inventory import (AdjustmentRequest, LotOperationRequest, LotOperationResult, Movement, ReceiptRequest, StockChangeResult,
                                        TransferRequest)
from ..schemas.store_scene import (
    StoreCode, StoreRandomVisitorResult, StoreScene, StoreSceneItem, StoreSceneSettings,
    StoreSimulationStatus, StoreSimulationStatusResult, StoreVisitorCount, StoreVisitorCountResult, StoreVisitorRanges,
)
from ..services import store_scene_service
from ..services.inventory_service import AdminInventoryService
from ..services.lot_operations_service import LotOperationsService

router = APIRouter()
router.include_router(integrated_stock_router)


def get_inventory_service(engine: Annotated[Engine, Depends(get_db_engine)]) -> AdminInventoryService:
    return AdminInventoryService(engine)


ServiceDep = Annotated[AdminInventoryService, Depends(get_inventory_service)]
Reason = Literal["입고", "출고", "주문 출고", "취소 복구", "반품 복구", "이동", "조정"]


@router.post("/lot-operations", response_model=ApiResponse[LotOperationResult])
def manage_lot_stock(engine: Annotated[Engine, Depends(get_db_engine)], body: LotOperationRequest):
    return ok(LotOperationsService(engine).apply(body), "LOT 재고를 반영했습니다.")


@router.get("/store-scenes", response_model=ApiResponse[list[StoreSceneItem]])
def list_store_scenes(engine: Annotated[Engine, Depends(get_db_engine)]):
    return ok(store_scene_service.list_store_scenes(engine))


@router.post("/store-scenes/simulation/all", response_model=ApiResponse[StoreSimulationStatusResult])
def save_all_store_simulation_status(body: StoreSimulationStatus, engine: Annotated[Engine, Depends(get_db_engine)]):
    return ok(store_scene_service.update_simulation_status_for_all(engine, body.running))


@router.post("/store-scenes/{store_code}/simulation", response_model=ApiResponse[StoreScene])
def save_store_simulation_status(
    store_code: StoreCode, body: StoreSimulationStatus, engine: Annotated[Engine, Depends(get_db_engine)],
):
    return ok(store_scene_service.update_simulation_status(engine, store_code, body.running))


@router.post("/store-scenes/visitors/all", response_model=ApiResponse[StoreVisitorCountResult])
def save_all_store_visitors(body: StoreVisitorCount, engine: Annotated[Engine, Depends(get_db_engine)]):
    return ok(store_scene_service.update_visitor_count_for_all(engine, body.visitor_count),
              "전국 매장의 가상 방문 고객 수를 저장했습니다.")


@router.post("/store-scenes/visitors/random", response_model=ApiResponse[StoreRandomVisitorResult])
def randomize_store_visitors(body: StoreVisitorRanges, engine: Annotated[Engine, Depends(get_db_engine)]):
    return ok(store_scene_service.randomize_visitor_counts(engine, body))


@router.post("/store-scenes/{store_code}", response_model=ApiResponse[StoreScene])
def save_store_scene(store_code: StoreCode, body: StoreSceneSettings, engine: Annotated[Engine, Depends(get_db_engine)]):
    return ok(store_scene_service.update_store_scene(engine, store_code, body), "3D 매장 설정을 저장했습니다.")


@router.post("/receipts", response_model=ApiResponse[StockChangeResult])
def receive(service: ServiceDep, body: ReceiptRequest):
    return ok(service.receive(body), "입고를 반영했습니다.")


@router.post("/adjustments", response_model=ApiResponse[StockChangeResult])
def adjust(service: ServiceDep, body: AdjustmentRequest):
    return ok(service.adjust(body), "재고를 조정했습니다.")


@router.post("/transfers", response_model=ApiResponse[StockChangeResult])
def transfer(service: ServiceDep, body: TransferRequest):
    return ok(service.transfer(body), "재고를 이동했습니다.")


@router.get("/movements", response_model=ApiResponse[list[Movement]])
def movements(
    service: ServiceDep,
    warehouse_id: Annotated[str | None, Query(pattern=r"^[A-Za-z0-9-]{1,32}$")] = None,
    product_id: Annotated[int | None, Query(gt=0, le=2**63 - 1)] = None,
    reason: Annotated[Reason | None, Query()] = None,
    order_id: Annotated[int | None, Query(gt=0)] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return ok(service.movements(warehouse_id=warehouse_id, product_id=product_id, reason=reason,
                                order_id=order_id, limit=limit, offset=offset))
