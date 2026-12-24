from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from common.database.dependencies import get_db_engine
from common.response import ok

from ..services.product_stock_service import load_stock

router = APIRouter()


@router.get("/products/stock")
def product_stock(
    ids: str = Query(max_length=1100, pattern=r"^[1-9][0-9]{0,9}(,[1-9][0-9]{0,9}){0,99}$"),
    engine: Engine = Depends(get_db_engine),
):
    # 주문·취소 직후나 장바구니를 열 때 화면이 담긴 상품의 최신 온라인 재고만 다시 받는다. 최대 100개.
    return ok(load_stock(engine, [int(i) for i in ids.split(",")]))
