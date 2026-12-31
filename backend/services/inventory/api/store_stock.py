from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response
from sqlalchemy import Engine

from common.database.dependencies import get_db_engine
from common.response import ApiResponse, ok

from ..schemas.store_scene import StoreCode, StoreScene
from ..services import store_scene_service, store_stock_service

router = APIRouter(prefix="/store-stock", tags=["store-stock"])


@router.get("/stores")
def stores(engine: Engine = Depends(get_db_engine)):
    return ok(store_stock_service.list_stores(engine))


@router.get("/stores/{store_code}/scene", response_model=ApiResponse[StoreScene])
def read_store_scene(store_code: StoreCode, response: Response, engine: Engine = Depends(get_db_engine)):
    response.headers["Cache-Control"] = "no-store"
    return ok(store_scene_service.get_store_scene(engine, store_code))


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
