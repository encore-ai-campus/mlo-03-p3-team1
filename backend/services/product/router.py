# 상품 서비스의 모든 API를 전체 경로로 등록합니다.
from fastapi import APIRouter, Depends

from app.api.admin.inquiries import router as inquiries_router
from app.api.admin.products import router as products_router
from common.core.permissions import require_admin_token

from .api.user import member_router, router as user_router

router = APIRouter()
router.include_router(user_router, prefix="/api/v1/user")
router.include_router(member_router, prefix="/api/v1/user/auth")
router.include_router(products_router, prefix="/api/v1/admin/products", tags=["상품 등록"],
                      dependencies=[Depends(require_admin_token)])
# 회원 문의 내용을 다루므로 주문 관리와 같은 임시 토큰으로 보호한다.
router.include_router(inquiries_router, prefix="/api/v1/admin/inquiries", tags=["문의 관리"],
                      dependencies=[Depends(require_admin_token)])
