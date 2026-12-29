# 관리자 로그인 API입니다. 경로 접두사 /api/v1/admin/auth 는 이 서비스의 router.py에서 등록합니다.
from fastapi import APIRouter, Depends, Response
from sqlalchemy import Engine

from common.admin_session import ADMIN_COOKIE, find_admin
from common.core.config import get_settings
from common.core.permissions import AdminUnauthorized, admin_cookie
from common.database.dependencies import get_db_engine
from common.member.http import MemberRoute
from common.response import ok

from ..schemas.auth import LoginRequest
from ..services import admin_auth_service as service

# MemberRoute는 입력 오류 응답에 비밀번호가 포함되지 않게 한다.
router = APIRouter(route_class=MemberRoute)
COOKIE_OPTIONS = {"path": "/api/v1/admin", "httponly": True, "secure": True, "samesite": "strict"}


@router.post("/login")
def admin_login(body: LoginRequest, response: Response, old: str = Depends(admin_cookie),
                engine: Engine = Depends(get_db_engine)):
    token, data = service.login(engine, old, body)
    response.set_cookie(ADMIN_COOKIE, token, max_age=get_settings().admin_session_seconds, **COOKIE_OPTIONS)
    return ok(data)


@router.get("/session")
def admin_session(token: str = Depends(admin_cookie), engine: Engine = Depends(get_db_engine)):
    admin = find_admin(engine, token)
    if not admin:
        raise AdminUnauthorized("관리자 로그인이 필요합니다.")
    return ok({"name": admin.name})


@router.post("/logout")
def admin_logout(response: Response, token: str = Depends(admin_cookie), engine: Engine = Depends(get_db_engine)):
    service.logout(engine, token)
    response.delete_cookie(ADMIN_COOKIE, **COOKIE_OPTIONS)
    return ok(None)
