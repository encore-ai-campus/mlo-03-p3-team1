from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import Engine

from ....common.response import ok
from ....database.dependencies import get_db_engine
from ....services.user.catalog_service import load_catalog, load_questions, load_reviews, load_stats, load_stock

router = APIRouter()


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
