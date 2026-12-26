from fastapi import APIRouter, Depends, Response
from sqlalchemy import Engine

from common.database.dependencies import get_db_engine
from common.member.http import COOKIE, MemberRoute, token
from common.response import ApiResponse, ok

from ..schemas.auth import LoginRequest, SignupRequest
from ..schemas.member import PasswordChange, Preferences, Profile, Withdrawal
from ..services import member_service
from ..services.auth_service import signup

router = APIRouter(route_class=MemberRoute, tags=["회원"])


@router.post("/signup", status_code=201)
def create_account(body: SignupRequest, engine: Engine = Depends(get_db_engine)) -> ApiResponse[None]:
    signup(engine, body)
    return ok(message="회원가입이 완료됐어요.")


@router.post("/login")
def login(body: LoginRequest, response: Response, old: str = Depends(token),
          engine: Engine = Depends(get_db_engine)):
    value, data = member_service.login(engine, old, body)
    response.set_cookie(COOKIE, value, httponly=True, secure=True, samesite="lax",
                        path="/api/v1/user/auth", max_age=28800)
    return ok(data)


@router.get("/session")
def current(value: str = Depends(token), engine: Engine = Depends(get_db_engine)):
    return ok(member_service.current(engine, value) if value else None)


@router.post("/logout")
def logout(response: Response, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.logout(engine, value)
    response.delete_cookie(COOKIE, path="/api/v1/user/auth", secure=True, httponly=True)
    return ok(data)


@router.post("/withdraw")
def withdraw(body: Withdrawal, response: Response, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.withdraw(engine, value, body)
    response.delete_cookie(COOKIE, path="/api/v1/user/auth", secure=True, httponly=True)
    return ok(data)


@router.post("/preferences")
def preferences(body: Preferences, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.preferences(engine, value, body)
    return ok(data)


@router.post("/profile")
def profile(body: Profile, value: str = Depends(token), engine: Engine = Depends(get_db_engine)):
    return ok(member_service.profile(engine, value, body))


@router.post("/password")
def password(body: PasswordChange, response: Response, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    member_service.change_password(engine, value, body)
    response.delete_cookie(COOKIE, path="/api/v1/user/auth", secure=True, httponly=True)
    return ok(message="다시 로그인해 주세요.")
