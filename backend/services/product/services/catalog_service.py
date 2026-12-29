from ..repositories.catalog_repository import read_catalog, read_questions, read_reviews, read_stats
from ..repositories.mongo_product_repository import read_cdc_reviews, read_product_detail, read_snapshot, review_store_configured, snapshot_enabled


def load_catalog(engine, detail=False):
    if detail and snapshot_enabled():
        return read_snapshot("catalog")
    with engine.begin() as connection:
        return read_catalog(connection)


def load_stats(engine, pid):
    if snapshot_enabled():
        return read_snapshot(pid) if 0 < pid < 2**63 else None
    detail = read_product_detail(pid)
    with engine.begin() as connection:
        return read_stats(connection, pid, detail)


def load_reviews(engine, pid, limit, offset):
    if review_store_configured():
        return read_cdc_reviews(pid, limit, offset)
    with engine.begin() as connection:
        return read_reviews(connection, pid, limit, offset)


def load_questions(engine, pid, limit, offset):
    if snapshot_enabled():
        detail = read_snapshot(pid) if 0 < pid < 2**63 else None
        board = detail["question_board"] if detail else {"total": 0, "items": []}
        return {**board, "items": board["items"][offset:offset + limit]}
    with engine.begin() as connection:
        return read_questions(connection, pid, limit, offset)
