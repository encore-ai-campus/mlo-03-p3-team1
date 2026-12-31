from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import Field
from sqlalchemy import Engine

from common.database.dependencies import get_db_engine
from common.member.http import MemberRoute, token
from common.response import ok

from ..schemas.user import Inquiry, Review
from ..services import review_service
from ..services.catalog_service import load_card_page, load_catalog, load_questions, load_reviews, load_stats

router = APIRouter()
# 로그인 쿠키의 path가 /api/v1/user/auth라서 리뷰·문의 작성은 /auth 아래에 등록한다.
member_router = APIRouter(route_class=MemberRoute, tags=["회원"])


@router.get("/products")
def products(
    detail: bool = False,
    page: Annotated[int | None, Query(ge=1, le=100000)] = None,
    page_size: Annotated[int, Query(ge=1, le=20)] = 20,
    sort: Literal["source_reviews", "low", "high", "sale"] = "source_reviews",
    category_id: Annotated[list[Annotated[int, Field(gt=0, le=2**32 - 1)]], Query(max_length=32)] = [],
    brand: Annotated[list[Annotated[str, Field(min_length=1, max_length=100)]], Query(max_length=100)] = [],
    theme: Literal["", "립", "메이크업", "패치", "스킨케어", "헤어케어", "향수"] = "",
    tool: Literal["", "퍼프", "브러시", "스펀지", "툴 클렌징"] = "",
    engine: Engine = Depends(get_db_engine),
):
    if page is not None:
        return ok(load_card_page(engine, page, page_size, sort, category_id, brand, theme, tool))
    return ok(load_catalog(engine, detail))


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


@member_router.post("/review")
def review(body: Review, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = review_service.review(engine, value, body)
    return ok(data)


@member_router.post("/inquiry")
def inquiry(body: Inquiry, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = review_service.inquiry(engine, value, body)
    return ok(data)
