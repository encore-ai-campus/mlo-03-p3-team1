# 로그인 쿠키를 쓰는 회원 API가 함께 쓰는 요청 처리입니다.
from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute

from ..core.exceptions import InvalidRequestException

COOKIE = "omni_session"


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


def token(request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    if request.method != "GET" and request.headers.get("X-Omni-Request") != "1":
        raise InvalidRequestException("요청을 확인해 주세요.")
    return request.cookies.get(COOKIE, "")
