from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy import Engine

from common.response import ok
from common.database.dependencies import get_db_engine
from ...services.user import store_stock_service

router = APIRouter(prefix="/store-stock", tags=["store-stock"])


@router.get("/stores")
def stores(engine: Engine = Depends(get_db_engine)):
    return ok(store_stock_service.list_stores(engine))


@router.get("/stores/{store_code}")
def stock_by_store(
    store_code: Annotated[str, Path(pattern=r"^ST-[A-Za-z0-9-]+$", max_length=32)],
    engine: Engine = Depends(get_db_engine),
):
    return ok(store_stock_service.stock_by_store(engine, store_code))


@router.get("/products/{product_id}")
def stock_by_product(
    product_id: Annotated[int, Path(gt=0, le=2**64 - 1)],
    engine: Engine = Depends(get_db_engine),
):
    return ok(store_stock_service.stock_by_product(engine, product_id))
