from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, PositiveInt, model_validator

from common.member.schemas import Address, Revision
from common.pagination import Pagination


class DirectItem(BaseModel):
    id: PositiveInt
    quantity: int = Field(ge=1, le=20)


class Checkout(Revision):
    direct: DirectItem | None = None
    address: Address
    amount: PositiveInt
    # 모의 결제수단. 배포 전환 중 이전 화면이 보내지 않으면 카드로 처리한다.
    method: Literal["카드", "계좌이체", "간편결제"] = "카드"


class OrderSearch(Pagination):
    start: date | None = None
    end: date | None = None
    keyword: str = Field(default="", max_length=100)
    status: Literal["전체", "주문 완료", "상품 준비 중", "배송 중", "배송 완료",
                    "취소 완료", "반품 신청", "반품 완료", "반품 거절",
                    "교환 신청", "교환 완료", "교환 거절"] = "전체"
    claims: bool = False

    @model_validator(mode="after")
    def validate_period(self):
        if self.start and self.end and self.start > self.end:
            raise ValueError("조회 시작일은 종료일을 넘을 수 없습니다.")
        return self


class Claim(Revision):
    order: PositiveInt
    action: Literal["주문 취소", "교환", "반품"]
