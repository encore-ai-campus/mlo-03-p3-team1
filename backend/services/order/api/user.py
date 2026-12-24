from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import Engine

from common.core.exceptions import InvalidRequestException
from common.database.dependencies import get_db_engine
from common.member.http import MemberRoute, token
from common.response import ok

from ..schemas.user import Checkout, Claim, OrderSearch
from ..services import member_order_service

router = APIRouter(route_class=MemberRoute, tags=["회원"])


@router.get("/orders/search")
def search_orders(criteria: Annotated[OrderSearch, Query()], value: str = Depends(token),
                  engine: Engine = Depends(get_db_engine)):
    return ok(member_order_service.search_orders(engine, value, criteria))


@router.post("/checkout")
def checkout(body: Checkout, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_order_service.checkout(engine, value, body)
    return ok(data)


@router.post("/direct-checkout")
def direct_checkout(body: Checkout, value: str = Depends(token),
                    engine: Engine = Depends(get_db_engine)):
    if not body.direct:
        raise InvalidRequestException("바로 주문할 상품을 선택해 주세요.")
    return ok(member_order_service.checkout(engine, value, body))


@router.post("/claim")
def claim(body: Claim, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_order_service.claim(engine, value, body)
    return ok(data)
