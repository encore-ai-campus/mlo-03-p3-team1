from sqlalchemy import Engine

from common.core.exceptions import NotFoundException
from ...repositories.store_stock_repository import (
    read_stock_by_product,
    read_stock_by_store,
    read_stores,
)


def list_stores(engine: Engine):
    with engine.begin() as connection:
        return read_stores(connection)


def stock_by_store(engine: Engine, store_code: str):
    with engine.begin() as connection:
        stock = read_stock_by_store(connection, store_code)
    if stock is None:
        raise NotFoundException("등록된 매장이 없습니다.")
    return stock


def stock_by_product(engine: Engine, product_id: int):
    with engine.begin() as connection:
        return read_stock_by_product(connection, product_id)
