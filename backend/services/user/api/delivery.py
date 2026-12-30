from fastapi import APIRouter, Depends
from sqlalchemy import Engine

from common.database.dependencies import get_db_engine
from common.member.http import MemberRoute, token
from common.response import ok

from ..services import delivery_service

router = APIRouter(route_class=MemberRoute, tags=["배송지"])


@router.get("/delivery-addresses")
def recent_addresses(value: str = Depends(token), engine: Engine = Depends(get_db_engine)):
    return ok(delivery_service.recent_addresses(engine, value))
