from typing import Literal

from pydantic import Field, PositiveInt, model_validator

from common.member.schemas import Revision


class Review(Revision):
    order: PositiveInt
    id: PositiveInt
    stars: int = Field(ge=1, le=5)
    body: str = Field(min_length=1, max_length=500)
    remove: bool = False
    edit: bool = False

    @model_validator(mode="after")
    def validate_review(self):
        if self.edit and self.remove:
            raise ValueError("리뷰 수정과 삭제는 동시에 요청할 수 없습니다.")
        if not self.remove and not self.body.strip():
            raise ValueError("리뷰 내용을 입력해 주세요.")
        return self


class Inquiry(Revision):
    category: Literal["주문", "배송", "취소", "반품", "교환", "회원", "기타",
                      "상품 정보", "사용법", "성분", "재입고", "옵션"] | None = None
    product: PositiveInt | None
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=1000)
    # 상품 Q&A를 상품 상세에 공개할지. 1:1 문의(상품 없음)는 항상 비공개로 저장한다.
    public: bool = False
