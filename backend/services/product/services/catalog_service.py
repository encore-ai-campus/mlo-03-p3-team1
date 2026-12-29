from ..repositories.catalog_repository import read_catalog, read_disclosure, read_questions, read_reviews, read_stats
from ..repositories.mongo_product_repository import cdc_configured, read_cdc_product, read_cdc_questions, read_cdc_reviews


def load_catalog(engine, detail=False):
    with engine.begin() as connection:
        return read_catalog(connection)


def load_stats(engine, pid):
    if cdc_configured():
        if not 0 < pid < 2**63:
            return None
        result = read_cdc_product(pid)
        if result is None:
            return None
        with engine.begin() as connection:
            result["disclosure"] = read_disclosure(connection, pid)
        return result
    with engine.begin() as connection:
        return read_stats(connection, pid)


def load_reviews(engine, pid, limit, offset):
    if cdc_configured():
        return read_cdc_reviews(pid, limit, offset)
    with engine.begin() as connection:
        return read_reviews(connection, pid, limit, offset)


def load_questions(engine, pid, limit, offset):
    if cdc_configured():
        return read_cdc_questions(pid, limit, offset)
    with engine.begin() as connection:
        return read_questions(connection, pid, limit, offset)
