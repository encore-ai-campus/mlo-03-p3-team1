# 사용자 서비스의 모든 API를 전체 경로로 등록합니다.
from fastapi import APIRouter

from .api.admin import router as admin_router
from .api.user import router as user_router
from .api.behavior import router as behavior_router
from .api.delivery import router as delivery_router

router = APIRouter()
router.include_router(user_router, prefix="/api/v1/user/auth")
router.include_router(behavior_router, prefix="/api/v1/user/auth")
router.include_router(delivery_router, prefix="/api/v1/user/auth")
router.include_router(admin_router, prefix="/api/v1/admin/auth", tags=["관리자 로그인"])
