from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from pydantic import AfterValidator
from sqlalchemy import Engine

from common.core.permissions import require_stock_reader
from common.database.dependencies import get_db_engine
from common.response import ApiResponse, ok

from ..schemas.warehouse import Distribution, Item, Location, Product, Warehouse
from ..services.warehouse_service import WarehouseService


# 거점 위치는 관리자 첫 화면이 로그인 없이 부르므로, 화면을 로그인 방식으로 바꾼 뒤에 막는다.
router = APIRouter()
private = APIRouter(dependencies=[Depends(require_stock_reader)])


def service(engine: Annotated[Engine, Depends(get_db_engine)]):
    return WarehouseService(engine)


Service = Annotated[WarehouseService, Depends(service)]
MAX_PRODUCT_ID = 2**64-1  # products.product_id가 BIGINT UNSIGNED


def within_product_ids(ids: str):
    if any(int(i) > MAX_PRODUCT_ID for i in ids.split(",")):
        raise ValueError("상품 ID가 허용 범위를 넘었습니다.")
    return ids


@router.get("/locations", response_model=ApiResponse[list[Location]])
def locations(svc: Service):
    return ok(svc.warehouses())


@private.get("/inventory", response_model=ApiResponse[list[Warehouse]])
def warehouses(svc: Service):
    return ok(svc.warehouses())


@private.get("/products", response_model=ApiResponse[list[Product]])
def products(svc: Service, q: Annotated[str, Query(max_length=100)] = ""):
    return ok(svc.products(q))


@private.get("/products/totals", response_model=ApiResponse[dict[int, int]])
def product_totals(
    svc: Service,
    ids: Annotated[str, Query(max_length=2099, pattern=r"^[1-9][0-9]{0,19}(,[1-9][0-9]{0,19}){0,99}$"),
                   AfterValidator(within_product_ids)],
):
    # 관리자 재고 표가 지금 보이는 상품의 전국 재고만 읽는다. 최대 100개. 재고 행이 없는 상품은 빠진다.
    return ok(svc.product_totals([int(i) for i in ids.split(",")]))


@private.get("/products/{product_id}", response_model=ApiResponse[Distribution])
def distribution(svc: Service, product_id: Annotated[int, Path(gt=0, le=MAX_PRODUCT_ID)]):
    return ok(svc.distribution(product_id))


@private.get("/{warehouse_id}/stock", response_model=ApiResponse[list[Item]])
def items(svc: Service, warehouse_id: Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{1,32}$")]):
    return ok(svc.items(warehouse_id))


router.include_router(private)
