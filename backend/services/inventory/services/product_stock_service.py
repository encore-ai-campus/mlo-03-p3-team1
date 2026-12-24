from common.stock.queries import read_stock


def load_stock(engine, ids):
    with engine.begin() as connection:
        return read_stock(connection, ids)
