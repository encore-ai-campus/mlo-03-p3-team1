# 1:1 문의·상품 Q&A 조회와 답변 API를 정의합니다.
# 경로 접두사 /api/v1/admin/inquiries 와 관리자 토큰 검증은 api/admin/router.py에서 등록합니다.
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy import Engine

from ...common.response import ApiResponse, ok
from ...database.dependencies import get_db_engine
from ...schemas.admin.inquiry import AdminInquiryResponse, AnswerRequest, AnswerResponse
from ...services.admin.inquiry_service import AdminInquiryService

router = APIRouter()


def get_inquiry_service(engine: Annotated[Engine, Depends(get_db_engine)]) -> AdminInquiryService:
    return AdminInquiryService(engine)


ServiceDep = Annotated[AdminInquiryService, Depends(get_inquiry_service)]


@router.get("", response_model=ApiResponse[list[AdminInquiryResponse]])
def list_inquiries(
    service: ServiceDep,
    answered: Annotated[bool | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return ok(service.list_inquiries(answered, limit, offset))


@router.post("/{inquiry_id}/answer", response_model=ApiResponse[AnswerResponse])
def answer_inquiry(
    service: ServiceDep,
    body: AnswerRequest,
    inquiry_id: Annotated[int, Path(ge=1)],
):
    return ok(service.answer(inquiry_id, body.answer, body.expected_answer), "답변을 저장했습니다.")
