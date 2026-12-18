from fastapi import APIRouter

from .admin.router import router as admin_router
from .user.router import router as user_router
from .health import router as health_router

router = APIRouter()
router.include_router(health_router)
router.include_router(admin_router, prefix="/api/v1/admin")
router.include_router(user_router, prefix="/api/v1/user")
