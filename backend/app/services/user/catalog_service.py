from ...repositories.catalog_repository import read_catalog, read_stats, search_product_ids


def load_catalog(engine):
    with engine.begin() as connection:
        return read_catalog(connection)


def load_stats(engine, pid):
    with engine.begin() as connection:
        return read_stats(connection, pid)


def search_products(engine, keyword):
    with engine.begin() as connection:
        return {"ids": search_product_ids(connection, keyword)}
