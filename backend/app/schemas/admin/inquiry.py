# 문의 답변 관리 요청과 응답의 Pydantic 모델을 정의합니다.
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, StringConstraints

Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class AdminInquiryResponse(BaseModel):
    inquiry_id: int
    created_at: datetime
    user_id: int
    email: str
    category: str | None = None
    title: str
    body: str
    answer: str | None = None
    answered_at: datetime | None = None
    # 회원이 상품 상세에 공개를 선택한 문의. 답변도 함께 공개된다.
    is_public: bool = False
    product_id: int | None = None
    product_name: str | None = None


class AnswerRequest(BaseModel):
    answer: Answer
    # 화면에서 본 기존 답변. 첫 답변이면 비워 둔다. 서버의 답변과 다르면 저장하지 않는다.
    expected_answer: str | None = None


class AnswerResponse(BaseModel):
    inquiry_id: int
    answer: str
    answered_at: datetime | None = None
