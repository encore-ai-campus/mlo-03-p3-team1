from fastapi import APIRouter, Depends
from sqlalchemy import Engine

from ...common.response import ok
from ...database.dependencies import get_db_engine
from ...services.user.catalog_service import load_catalog, load_stats

from .auth import router as auth_router
from .store_stock import router as store_stock_router

router = APIRouter()
router.include_router(auth_router, prefix="/auth")
router.include_router(store_stock_router)


@router.get("/products")
def products(engine: Engine = Depends(get_db_engine)):
    return ok(load_catalog(engine))


@router.get("/products/{pid}/stats")
def product_stats(pid: int, engine: Engine = Depends(get_db_engine)):
    return ok(load_stats(engine, pid))
