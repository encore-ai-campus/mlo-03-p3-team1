from fastapi import APIRouter

from .admin.router import router as admin_router
from .health import router as health_router

router = APIRouter()
router.include_router(health_router)
router.include_router(admin_router, prefix="/api/v1/admin")
