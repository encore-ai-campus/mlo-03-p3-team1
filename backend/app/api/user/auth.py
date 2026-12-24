from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, Response
from common.core.exceptions import InvalidRequestException
from ...schemas.user.member import Profile, PasswordChange, Withdrawal, Preferences, Inquiry, Claim, Review, Checkout, OrderSearch
from ...services.user import member_service
from ...repositories.member_repository import Members
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from common.response import ApiResponse, ok
from common.database.dependencies import get_db_engine
from ...schemas.user.auth import SignupRequest
from ...services.user.auth_service import signup

class MemberRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def sanitized(request):
            try:
                return await handler(request)
            except RequestValidationError:
                # 기본 검증 오류가 요청 본문이나 비밀번호를 돌려주지 않도록 한다.
                return JSONResponse(status_code=422, content={
                    "success": False,
                    "error": {"code": "INVALID_SIGNUP" if request.url.path.endswith("/signup") else "INVALID_INPUT", "message": "입력 정보를 확인해 주세요."},
                })

        return sanitized


router = APIRouter(route_class=MemberRoute, tags=["회원"])


@router.post("/signup", status_code=201)
def create_account(body: SignupRequest, engine: Engine = Depends(get_db_engine)) -> ApiResponse[None]:
    signup(engine, body)
    return ok(message="회원가입이 완료됐어요.")

COOKIE = "omni_session"


def token(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    if request.method != "GET" and request.headers.get("X-Omni-Request") != "1":
        raise InvalidRequestException("요청을 확인해 주세요.")
    return request.cookies.get(COOKIE, "")


@router.post("/login")
def login(body: SignupRequest, response: Response, old: str = Depends(token),
          engine: Engine = Depends(get_db_engine)):
    value, data = member_service.login(engine, old, body)
    response.set_cookie(COOKIE, value, httponly=True, secure=True, samesite="lax",
                        path="/api/v1/user/auth", max_age=28800)
    return ok(data)


@router.get("/session")
def current(value: str = Depends(token), engine: Engine = Depends(get_db_engine)):
    return ok(member_service.session(engine, value) if value else None)


@router.get("/orders/search")
def search_orders(criteria: Annotated[OrderSearch, Query()], value: str = Depends(token),
                  engine: Engine = Depends(get_db_engine)):
    return ok(member_service.search_orders(engine, value, criteria))


@router.post("/logout")
def logout(response: Response, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.session(engine, value, None, 'logout')
    response.delete_cookie(COOKIE, path="/api/v1/user/auth", secure=True, httponly=True)
    return ok(data)


@router.post("/withdraw")
def withdraw(body: Withdrawal, response: Response, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.session(engine, value, body, 'withdraw')
    response.delete_cookie(COOKIE, path="/api/v1/user/auth", secure=True, httponly=True)
    return ok(data)


@router.post("/preferences")
def preferences(body: Preferences, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.session(engine, value, body, Members.preferences)
    return ok(data)


@router.post("/checkout")
def checkout(body: Checkout, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.session(engine, value, body, Members.checkout)
    return ok(data)


@router.post("/direct-checkout")
def direct_checkout(body: Checkout, value: str = Depends(token),
                    engine: Engine = Depends(get_db_engine)):
    if not body.direct:
        raise InvalidRequestException("바로 주문할 상품을 선택해 주세요.")
    return ok(member_service.session(engine, value, body, Members.checkout))


@router.post("/claim")
def claim(body: Claim, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.session(engine, value, body, Members.claim)
    return ok(data)


@router.post("/review")
def review(body: Review, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.session(engine, value, body, Members.review)
    return ok(data)


@router.post("/inquiry")
def inquiry(body: Inquiry, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    data = member_service.session(engine, value, body, Members.inquiry)
    return ok(data)


@router.post("/profile")
def profile(body: Profile, value: str = Depends(token), engine: Engine = Depends(get_db_engine)):
    return ok(member_service.session(engine, value, body, Members.profile))


@router.post("/password")
def password(body: PasswordChange, response: Response, value: str = Depends(token),
             engine: Engine = Depends(get_db_engine)):
    member_service.session(engine, value, body, "password")
    response.delete_cookie(COOKIE, path="/api/v1/user/auth", secure=True, httponly=True)
    return ok(message="다시 로그인해 주세요.")
