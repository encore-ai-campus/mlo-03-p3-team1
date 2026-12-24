# 재고 서비스의 모든 API를 전체 경로로 등록합니다.
from fastapi import APIRouter, Depends

from app.api.admin.inventory import router as inventory_router
from app.api.admin.logistics_network import router as logistics_network_router
from app.api.admin.warehouses import router as warehouses_router
from app.api.user.store_stock import router as store_stock_router
from common.core.permissions import require_admin_token

from .api.user import router as user_router

router = APIRouter()
router.include_router(user_router, prefix="/api/v1/user")
router.include_router(store_stock_router, prefix="/api/v1/user")
router.include_router(warehouses_router, prefix="/api/v1/admin/warehouses", tags=["거점별 재고"])
router.include_router(logistics_network_router, prefix="/api/v1/admin/logistics-network",
                      tags=["Level 1. 전국 물류 네트워크"])
# 재고 원장을 바꾸므로 주문 관리와 같은 임시 토큰으로 보호한다.
router.include_router(inventory_router, prefix="/api/v1/admin/inventory", tags=["재고 관리"],
                      dependencies=[Depends(require_admin_token)])
