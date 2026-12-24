import os
from secrets import compare_digest
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Path, Query, Response
from sqlalchemy import Engine

from common.response import ApiResponse, ok
from common.core.exceptions import AppException
from common.database.dependencies import get_db_engine
from ...schemas.admin.warehouse import Distribution, Item, Location, Product, Warehouse
from ...services.admin.warehouse_service import WarehouseService


class InventoryAccessError(AppException):
    status_code = 401
    code = "INVENTORY_ACCESS_DENIED"


def authorize(response: Response, authorization: Annotated[str | None, Header()] = None):
    key = os.getenv("WAREHOUSE_ADMIN_KEY")
    if not key or not compare_digest((authorization or "").encode(), f"Bearer {key}".encode()):
        raise InventoryAccessError("관리자 재고 조회 키를 확인하세요.")
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter()
private = APIRouter(dependencies=[Depends(authorize)])


def service(engine: Annotated[Engine, Depends(get_db_engine)]):
    return WarehouseService(engine)


Service = Annotated[WarehouseService, Depends(service)]


@router.get("/locations", response_model=ApiResponse[list[Location]])
def locations(svc: Service):
    return ok(svc.warehouses())


@private.get("/inventory", response_model=ApiResponse[list[Warehouse]])
def warehouses(svc: Service):
    return ok(svc.warehouses())


@private.get("/products", response_model=ApiResponse[list[Product]])
def products(svc: Service, q: Annotated[str, Query(max_length=100)] = ""):
    return ok(svc.products(q))


@private.get("/products/{product_id}", response_model=ApiResponse[Distribution])
def distribution(svc: Service, product_id: Annotated[int, Path(gt=0, le=2**64-1)]):
    return ok(svc.distribution(product_id))


@private.get("/{warehouse_id}/stock", response_model=ApiResponse[list[Item]])
def items(svc: Service, warehouse_id: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{1,32}$")]):
    return ok(svc.items(warehouse_id))


router.include_router(private)
