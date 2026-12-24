# /api/v1/admin 경로에 관리자 API를 통합합니다. 관리자 권한 검증을 적용합니다.
# 기능 모듈 라우터는 여기서 한 번만 등록합니다. 각 기능의 엔드포인트 추가는 기능 파일 안에서만 합니다.
# TODO: 관리자 인증(core/permissions.py) 구현 후 dependencies=[Depends(...)]로 권한 검증을 적용한다.
from fastapi import APIRouter, Depends

from common.core.permissions import require_admin_token

from .analytics import router as analytics_router
from .inquiries import router as inquiries_router
from .inventory import router as inventory_router
from .logistics_network import router as logistics_network_router
from .orders import router as orders_router
from .products import router as products_router
from .warehouses import router as warehouses_router

router = APIRouter()
router.include_router(products_router, prefix="/products", tags=["상품 등록"],
                      dependencies=[Depends(require_admin_token)])
router.include_router(warehouses_router, prefix="/warehouses", tags=["거점별 재고"])
router.include_router(logistics_network_router, prefix="/logistics-network", tags=["Level 1. 전국 물류 네트워크"])
router.include_router(analytics_router, prefix="/analytics", tags=["Level 4. 데이터 분석"])
# 고객 주문 상태를 바꾸므로 관리자 인증 구현 전까지 임시 토큰으로 보호한다.
router.include_router(orders_router, prefix="/orders", tags=["주문 관리"],
                      dependencies=[Depends(require_admin_token)])
# 회원 문의 내용을 다루므로 주문 관리와 같은 임시 토큰으로 보호한다.
router.include_router(inquiries_router, prefix="/inquiries", tags=["문의 관리"],
                      dependencies=[Depends(require_admin_token)])
# 재고 원장을 바꾸므로 주문 관리와 같은 임시 토큰으로 보호한다.
router.include_router(inventory_router, prefix="/inventory", tags=["재고 관리"],
                      dependencies=[Depends(require_admin_token)])
