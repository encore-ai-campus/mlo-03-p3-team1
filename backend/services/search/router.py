# 검색 서비스의 모든 API를 전체 경로로 등록합니다.
from fastapi import APIRouter

from app.api.user.search import router as user_router

router = APIRouter()
router.include_router(user_router, prefix="/api/v1/user")
