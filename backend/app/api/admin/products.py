from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy import Engine

from common.response import ApiResponse, ok
from common.database.dependencies import get_db_engine
from ...schemas.admin.product import ProductCreate, ProductOptions, ProductResult
from ...services.admin import product_service

router = APIRouter()
Database = Annotated[Engine, Depends(get_db_engine)]


@router.get("/options", response_model=ApiResponse[ProductOptions])
def options(engine: Database):
    return ok(product_service.options(engine))


@router.post("", status_code=201, response_model=ApiResponse[ProductResult])
def register(body: ProductCreate, engine: Database):
    return ok(product_service.register(engine, body))


@router.post("/{product_id}/publish", response_model=ApiResponse[ProductResult])
def republish(product_id: Annotated[int, Path(gt=0, le=2**64 - 1)], engine: Database):
    return ok(product_service.notify(engine, product_id))
