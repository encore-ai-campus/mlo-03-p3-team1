# 사용자와 관리자의 접근 권한을 검증합니다.
# TODO: 관리자 로그인(api/admin/auth.py) 구현 후 임시 토큰 검증을 관리자 세션 검증으로 교체한다.
from secrets import compare_digest
from typing import Annotated

from fastapi import Header

from .config import get_settings
from .exceptions import AppException


class AdminAuthDisabled(AppException):
    status_code = 503
    code = "ADMIN_AUTH_DISABLED"


class AdminUnauthorized(AppException):
    status_code = 401
    code = "ADMIN_UNAUTHORIZED"


def require_admin_token(x_admin_token: Annotated[str, Header(max_length=256)] = "") -> None:
    expected = get_settings().admin_api_token
    if not expected:
        # 토큰이 설정되지 않은 서버에서는 관리자 변경 API를 열지 않는다.
        raise AdminAuthDisabled("관리자 인증이 설정되지 않았습니다.")
    if not compare_digest(x_admin_token.encode(), expected.encode()):
        raise AdminUnauthorized("관리자 토큰을 확인해 주세요.")
