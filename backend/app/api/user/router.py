from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import Engine

from common.response import ok
from common.pagination import Pagination
from common.database.dependencies import get_db_engine
from services.product.services.catalog_service import load_catalog, load_questions, load_reviews, load_stats
from services.inventory.services.product_stock_service import load_stock
from ...services.user import search_service

from .auth import router as auth_router
from .store_stock import router as store_stock_router

router = APIRouter()
router.include_router(auth_router, prefix="/auth")
router.include_router(store_stock_router)


@router.get("/products")
def products(detail: bool = False, engine: Engine = Depends(get_db_engine)):
    return ok(load_catalog(engine, detail))


@router.get("/products/stock")
def product_stock(
    ids: str = Query(max_length=1100, pattern=r"^[1-9][0-9]{0,9}(,[1-9][0-9]{0,9}){0,99}$"),
    engine: Engine = Depends(get_db_engine),
):
    # 주문·취소 직후나 장바구니를 열 때 화면이 담긴 상품의 최신 온라인 재고만 다시 받는다. 최대 100개.
    return ok(load_stock(engine, [int(i) for i in ids.split(",")]))


@router.get("/products/{pid}/stats")
def product_stats(pid: int, engine: Engine = Depends(get_db_engine)):
    return ok(load_stats(engine, pid))


@router.get("/products/{pid}/reviews")
def product_reviews(
    pid: int = Path(gt=0, le=2**63 - 1),
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=100000),
    engine: Engine = Depends(get_db_engine),
):
    # 상품 상세의 회원 리뷰 목록(최신순). 작성자는 이메일 앞 두 글자만 보인다.
    return ok(load_reviews(engine, pid, limit, offset))


@router.get("/products/{pid}/questions")
def product_questions(
    pid: int = Path(gt=0, le=2**63 - 1),
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=100000),
    engine: Engine = Depends(get_db_engine),
):
    # 작성자가 공개를 선택한 상품 Q&A만 돌려준다.
    return ok(load_questions(engine, pid, limit, offset))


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
