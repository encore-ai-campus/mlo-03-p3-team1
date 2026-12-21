from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from ...common.response import ok
from ...database.dependencies import get_db_engine
from ...services.user.catalog_service import load_catalog, load_stats, search_products

from .auth import router as auth_router

router = APIRouter()
router.include_router(auth_router, prefix="/auth")


@router.get("/products")
def products(engine: Engine = Depends(get_db_engine)):
    return ok(load_catalog(engine))


@router.get("/products/search")
def product_search(q: Annotated[str, Query(max_length=100)] = "", engine: Engine = Depends(get_db_engine)):
    return ok(search_products(engine, q))


@router.get("/products/{pid}/stats")
def product_stats(pid: int, engine: Engine = Depends(get_db_engine)):
    return ok(load_stats(engine, pid))
