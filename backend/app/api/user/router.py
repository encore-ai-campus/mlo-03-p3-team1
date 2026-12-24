from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from ...common.response import ok
from ...common.pagination import Pagination
from ...database.dependencies import get_db_engine
from ...services.user import search_service

from .auth import router as auth_router
from .store_stock import router as store_stock_router

router = APIRouter()
router.include_router(auth_router, prefix="/auth")
router.include_router(store_stock_router)


@router.get("/search/products")
def search_products(
    pagination: Annotated[Pagination, Depends()],
    q: str = Query(max_length=150),
    include_categories: bool = True,
    sort: Literal["rank", "low", "high", "sale", "new", "id"] = "rank",
    category_id: int | None = Query(default=None, gt=0),
    brand: str | None = Query(default=None, max_length=150),
    engine: Engine = Depends(get_db_engine),
):
    return ok(search_service.products(engine, q, include_categories, pagination, sort, category_id, brand))


@router.get("/search/storefront/products")
def search_storefront_products(
    pagination: Annotated[Pagination, Depends()],
    q: str = Query(max_length=150),
    include_categories: bool = True,
    sort: Literal["rank", "low", "high", "sale", "new", "id"] = "rank",
    category_id: int | None = Query(default=None, gt=0),
    brand: str | None = Query(default=None, max_length=150),
    engine: Engine = Depends(get_db_engine),
):
    return ok(search_service.products(
        engine, q, include_categories, pagination, sort, category_id, brand, storefront=True,
    ))


@router.get("/search/stores")
def search_stores(
    pagination: Annotated[Pagination, Depends()],
    q: str = Query(default="", max_length=100),
    region: str = Query(default="", max_length=20),
    city: str = Query(default="", max_length=20),
    stock_product_id: int | None = Query(default=None, gt=0),
    engine: Engine = Depends(get_db_engine),
):
    ids = search_service.store_ids(engine, q, region, city, stock_product_id)
    return ok(pagination.result(ids[pagination.offset:pagination.offset + pagination.page_size], len(ids)))


@router.get("/search/faq")
def search_faq(q: str = Query(default="", max_length=100)):
    return ok(search_service.faq(q))
