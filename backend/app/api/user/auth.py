from fastapi import APIRouter, Depends
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from ...common.response import ApiResponse, ok
from ...database.dependencies import get_db_engine
from ...schemas.user.auth import SignupRequest
from ...services.user.auth_service import signup

class SignupRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def sanitized(request):
            try:
                return await handler(request)
            except RequestValidationError:
                # 기본 검증 오류가 요청 본문이나 비밀번호를 돌려주지 않도록 한다.
                return JSONResponse(status_code=422, content={
                    "success": False,
                    "error": {"code": "INVALID_SIGNUP", "message": "가입 정보를 확인해 주세요."},
                })

        return sanitized


router = APIRouter(route_class=SignupRoute, tags=["회원가입"])


@router.post("/signup", status_code=201)
def create_account(body: SignupRequest, engine: Engine = Depends(get_db_engine)) -> ApiResponse[None]:
    signup(engine, body)
    return ok(message="회원가입이 완료됐어요.")
