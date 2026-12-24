# 문의 조회와 답변 등록·수정 업무 규칙과 트랜잭션을 관리합니다.
from sqlalchemy import Engine

from common.core.exceptions import ConflictException, NotFoundException
from ...repositories import inquiry_repository as repository
from ...schemas.admin.inquiry import AdminInquiryResponse, AnswerResponse


class AdminInquiryService:
    def __init__(self, engine: Engine):
        self._engine = engine

    def list_inquiries(self, answered: bool | None, limit: int, offset: int,
                       before_id: int | None = None) -> list[AdminInquiryResponse]:
        with self._engine.begin() as conn:
            rows = repository.find_inquiries(conn, answered=answered, limit=limit, offset=offset,
                                             before_id=before_id)
        return [AdminInquiryResponse.model_validate(row) for row in rows]

    def get_inquiry(self, inquiry_id: int) -> AdminInquiryResponse:
        with self._engine.begin() as conn:
            row = repository.find_inquiry(conn, inquiry_id)
        if row is None:
            raise NotFoundException("문의를 찾을 수 없습니다.", "INQUIRY_NOT_FOUND")
        return AdminInquiryResponse.model_validate(row)

    def answer(self, inquiry_id: int, answer: str, expected: str | None) -> AnswerResponse:
        with self._engine.begin() as conn:
            if not repository.save_answer(conn, inquiry_id, answer, expected):
                if not repository.inquiry_exists(conn, inquiry_id):
                    raise NotFoundException("문의를 찾을 수 없습니다.", "INQUIRY_NOT_FOUND")
                raise ConflictException("다른 관리자가 먼저 답변을 바꿨습니다. 새로고침해 주세요.", "ANSWER_CHANGED")
            saved = repository.find_inquiry(conn, inquiry_id)
        return AnswerResponse(inquiry_id=inquiry_id, answer=answer, answered_at=saved and saved["answered_at"])
