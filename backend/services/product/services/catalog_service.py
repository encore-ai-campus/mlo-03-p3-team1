from ..repositories.catalog_page import read_card_page, read_local_card_page
from ..repositories.catalog_repository import linked_product_ids, read_catalog, read_questions, read_reviews, read_stats
from ..repositories.mongo_product_repository import cdc_configured, read_cdc_product, read_cdc_questions, read_cdc_reviews


def load_catalog(engine, detail=False):
    with engine.begin() as connection:
        return read_catalog(connection)


def load_card_page(engine, page, page_size, sort, category_ids, brands, theme, tool):
    # CDC 설정이 있는 환경의 조회 오류는 503으로 전달하고 MariaDB로 우회하지 않는다.
    filters = dict(category_ids=category_ids, theme=theme, tool=tool, brands=brands)
    if not cdc_configured():
        with engine.begin() as connection:
            return read_local_card_page(connection, page, page_size, sort, **filters)
    linked_ids = []
    if category_ids:
        with engine.begin() as connection:
            linked_ids = linked_product_ids(connection, category_ids)
    return read_card_page(page, page_size, sort, linked_ids=linked_ids, **filters)


def load_stats(engine, pid):
    if cdc_configured():
        return read_cdc_product(pid) if 0 < pid < 2**63 else None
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
