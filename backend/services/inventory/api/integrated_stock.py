from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query
from pymongo.database import Database

from common.response import ok

from ..repositories.integrated_stock_repository import inventory_database
from ..services import integrated_stock_service as service

router = APIRouter(prefix="/integrated-stock")
DatabaseDep = Annotated[Database, Depends(inventory_database)]
Warehouse = Annotated[str, Path(pattern=r"^[A-Za-z0-9-]{1,32}$")]
Threshold = Annotated[int, Query(ge=1, le=1000)]


@router.get("/warehouses/{warehouse_id}")
def warehouse_stock(database: DatabaseDep, warehouse_id: Warehouse, threshold: Threshold = 10,
                    status: Literal["all", "low", "out"] = "all",
                    q: Annotated[str, Query(max_length=100)] = "",
                    limit: Annotated[int, Query(ge=1, le=100)] = 20,
                    offset: Annotated[int, Query(ge=0, le=100_000)] = 0):
    return ok(service.warehouse_stock(database, warehouse_id, status, threshold, q.strip(), limit, offset))


@router.get("/products/{product_id}")
def product_stock(database: DatabaseDep, product_id: Annotated[int, Path(gt=0, lt=2**63)],
                  threshold: Threshold = 10,
                  warehouse_id: Annotated[str | None, Query(pattern=r"^[A-Za-z0-9-]{1,32}$")] = None):
    return ok(service.product_stock(database, product_id, warehouse_id, threshold))
