# API 공통 응답 형식을 정의합니다.
# 모든 기능 모듈은 성공 시 ApiResponse, 실패 시 core.exceptions의 ErrorResponse 형식을 사용합니다.
from typing import Generic, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    success: bool = True
    data: T | None = None
    message: str | None = None


def ok(data: T | None = None, message: str | None = None) -> ApiResponse[T]:
    return ApiResponse(data=data, message=message)
