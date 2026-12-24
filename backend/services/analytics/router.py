# 분석 서비스의 모든 API를 전체 경로로 등록합니다.
from fastapi import APIRouter

from app.api.admin.analytics import router as analytics_router

router = APIRouter()
router.include_router(analytics_router, prefix="/api/v1/admin/analytics", tags=["Level 4. 데이터 분석"])
