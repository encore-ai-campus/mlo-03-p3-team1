# 주문 서비스의 모든 API를 전체 경로로 등록합니다.
from fastapi import APIRouter, Depends

from app.api.admin.orders import router as orders_router
from common.core.permissions import require_admin_token

from .api.user import router as user_router

router = APIRouter()
# 로그인 쿠키의 path가 /api/v1/user/auth라서 회원 주문 API는 /auth 아래에 등록한다.
router.include_router(user_router, prefix="/api/v1/user/auth")
# 고객 주문 상태를 바꾸므로 관리자 인증 구현 전까지 임시 토큰으로 보호한다.
router.include_router(orders_router, prefix="/api/v1/admin/orders", tags=["주문 관리"],
                      dependencies=[Depends(require_admin_token)])
