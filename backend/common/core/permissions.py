# 관리자 API의 접근 권한을 검증합니다.
# 로그인으로 전환하는 동안에는 기존 토큰(ADMIN_API_TOKEN, WAREHOUSE_ADMIN_KEY)도 함께 허용합니다. 값을 비우면 꺼집니다.
import logging
import os
from secrets import compare_digest
from typing import Annotated
from urllib.parse import quote

from fastapi import Depends, Request, Response
from sqlalchemy import Engine

from ..admin_session import ADMIN_COOKIE, find_admin
from ..database.dependencies import get_db_engine
from .config import get_settings
from .exceptions import AppException, InvalidRequestException

# uvicorn이 INFO까지 출력하는 로거다. 별도 로거는 설정이 없어 INFO가 버려진다.
logger = logging.getLogger("uvicorn.error")


class AdminUnauthorized(AppException):
    status_code = 401
    code = "ADMIN_UNAUTHORIZED"


def _sent_from_our_page(request: Request) -> bool:
    # 다른 사이트의 화면은 이 헤더를 붙일 수 없으므로, 로그인한 관리자 몰래 보낸 변경 요청을 막는다.
    return request.method == "GET" or request.headers.get("X-Omni-Request") == "1"


def admin_cookie(request: Request, response: Response) -> str:
    """로그인·로그아웃 API용. 로그인 여부와 관계없이 쿠키 값을 돌려준다."""
    response.headers["Cache-Control"] = "private, no-store"
    if not _sent_from_our_page(request):
        raise InvalidRequestException("요청을 확인해 주세요.")
    return request.cookies.get(ADMIN_COOKIE, "")


def _same(sent: str | None, expected: str | None) -> bool:
    return bool(sent and expected) and compare_digest(sent.encode(), expected.encode())


def _authorize(request: Request, response: Response, engine: Engine, legacy: str | None) -> None:
    """legacy: 기존 인증을 통과했으면 로그에 남길 이름(token, stock_key), 아니면 None."""
    response.headers["Cache-Control"] = "private, no-store"
    cookie, ours = request.cookies.get(ADMIN_COOKIE, ""), _sent_from_our_page(request)
    admin = find_admin(engine, cookie) if ours else None
    if not admin and not legacy:
        if cookie and not ours:
            raise InvalidRequestException("요청을 확인해 주세요.")
        raise AdminUnauthorized("관리자 토큰을 확인해 주세요." if "x-admin-token" in request.headers
                                else "관리자 로그인이 필요합니다.")
    # 기존 인증은 조회도 남긴다. 토큰과 키를 없애기 전에 아직 쓰는 화면이나 스크립트가 있는지 확인하는 근거다.
    if request.method != "GET" or not admin:
        logger.info("관리자 요청 admin_id=%s %s %s", admin.admin_id if admin else legacy,
                    request.method, quote(request.url.path, safe="/%"))


def _has_admin_token(request: Request) -> bool:
    return _same(request.headers.get("X-Admin-Token"), get_settings().admin_api_token)


def require_admin(request: Request, response: Response, engine: Annotated[Engine, Depends(get_db_engine)]) -> None:
    _authorize(request, response, engine, "token" if _has_admin_token(request) else None)


def require_stock_reader(request: Request, response: Response,
                         engine: Annotated[Engine, Depends(get_db_engine)]) -> None:
    """거점별 재고 조회용. 조회 키로는 재고 조회만 할 수 있고 다른 관리자 API는 쓸 수 없다."""
    key = os.getenv("WAREHOUSE_ADMIN_KEY")
    has_key = _same(request.headers.get("Authorization"), key and f"Bearer {key}")
    _authorize(request, response, engine, "stock_key" if has_key else None)
