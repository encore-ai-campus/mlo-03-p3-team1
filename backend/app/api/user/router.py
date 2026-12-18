from fastapi import APIRouter

from .auth import router as auth_router
from .products import router as products_router

router = APIRouter()
router.include_router(auth_router, prefix="/auth")
router.include_router(products_router, prefix="/products")
