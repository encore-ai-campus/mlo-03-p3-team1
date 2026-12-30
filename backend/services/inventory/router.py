# 재고 서비스의 모든 API를 전체 경로로 등록합니다.
from fastapi import APIRouter, Depends

from common.core.permissions import require_admin

from .api.inventory import router as inventory_router
from .api.logistics_network import router as logistics_network_router
from .api.shipments import router as shipments_router
from .api.store_stock import router as store_stock_router
from .api.user import router as user_router
from .api.warehouses import router as warehouses_router

router = APIRouter()
router.include_router(user_router, prefix="/api/v1/user")
router.include_router(store_stock_router, prefix="/api/v1/user")
router.include_router(warehouses_router, prefix="/api/v1/admin/warehouses", tags=["거점별 재고"])
router.include_router(logistics_network_router, prefix="/api/v1/admin/logistics-network",
                      tags=["Level 1. 전국 물류 네트워크"], dependencies=[Depends(require_admin)])
# 재고 원장을 바꾸므로 관리자만 쓸 수 있다.
router.include_router(inventory_router, prefix="/api/v1/admin/inventory", tags=["재고 관리"],
                      dependencies=[Depends(require_admin)])
router.include_router(shipments_router, prefix="/api/v1/admin/shipments", tags=["출고 작업"],
                      dependencies=[Depends(require_admin)])
