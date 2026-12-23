from ...repositories.catalog_repository import read_catalog, read_questions, read_reviews, read_stats, read_stock
from ...repositories.mongo_product_repository import read_product_detail, read_snapshot, snapshot_enabled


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


def load_stock(engine, ids):
    with engine.begin() as connection:
        return read_stock(connection, ids)


def load_reviews(engine, pid, limit, offset):
    if snapshot_enabled():
        return _board(pid, "review_board", limit, offset)
    with engine.begin() as connection:
        return read_reviews(connection, pid, limit, offset)


def load_questions(engine, pid, limit, offset):
    if snapshot_enabled():
        return _board(pid, "question_board", limit, offset)
    with engine.begin() as connection:
        return read_questions(connection, pid, limit, offset)


def _board(pid, key, limit, offset):
    snapshot = read_snapshot(pid)
    if snapshot is None:
        return {"total": 0, "items": [], **({"average": None} if key == "review_board" else {})}
    board = snapshot[key]
    return {**board, "items": board["items"][offset:offset + limit]}
