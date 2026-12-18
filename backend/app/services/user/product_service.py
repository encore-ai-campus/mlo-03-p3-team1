from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from ...core.exceptions import AppException, InvalidRequestException
from ...repositories.product_repository import find_ids


class SearchUnavailable(AppException):
    status_code = 503
    code = "SEARCH_UNAVAILABLE"


def search(engine: Engine, query: str) -> list[int]:
    keyword = query.strip().lower().replace(" ", "")
    if not keyword:
        raise InvalidRequestException("검색어를 입력해 주세요.")
    try:
        with engine.begin() as connection:
            return find_ids(connection, keyword, 100)
    except SQLAlchemyError:
        raise SearchUnavailable("상품 검색을 일시적으로 사용할 수 없습니다.") from None
