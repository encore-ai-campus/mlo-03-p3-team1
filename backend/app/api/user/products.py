from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from ...common.response import ApiResponse, ok
from ...database.dependencies import get_db_engine
from ...schemas.user.product import SearchResults
from ...services.user.product_service import search

router = APIRouter(tags=["상품"])


@router.get("/search")
def search_products(
    q: str = Query(min_length=1, max_length=80),
    engine: Engine = Depends(get_db_engine),
) -> ApiResponse[SearchResults]:
    return ok(SearchResults(product_ids=search(engine, q)))
