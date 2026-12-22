from datetime import date
from typing import Annotated, Literal
from pydantic import BaseModel, Field, PositiveInt, SecretStr, StringConstraints, model_validator
from ...common.pagination import Pagination

# 매장 ID는 DB 거점 ID(warehouse.warehouse_id)다. 오프라인 매장인지는 저장할 때 Repository가 확인한다.
Store = Annotated[str, StringConstraints(pattern=r"^ST-[A-Za-z0-9]{1,29}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class Withdrawal(BaseModel):
    password: SecretStr = Field(max_length=128)


class Address(BaseModel):
    recipient: Name
    zip: str = Field(pattern=r"^[0-9]{5}$")
    street: str = Field(min_length=1, max_length=120)
    detail: str = Field(max_length=100)


class Alert(BaseModel):
    id: PositiveInt
    store: Store


class Revision(BaseModel):
    revision: int = Field(ge=0)
    user_id: PositiveInt


class Preferences(Revision):
    name: str = Field(max_length=24)
    cart: dict[PositiveInt, Annotated[int, Field(ge=1, le=20)]] = Field(max_length=2500)
    likes: list[PositiveInt] = Field(max_length=2500)
    favorites: list[Store] = Field(max_length=2000)
    alerts: list[Alert] = Field(max_length=5000)
    addresses: list[Address] = Field(max_length=100)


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


class Profile(Revision):
    name: str = Field(max_length=24)
    age: int | None = Field(default=None, ge=1, le=120)
    gender: Literal["여성", "남성", "기타"] | None = None
    preferred_store_id: Store | None = None


class PasswordChange(Revision):
    current: SecretStr = Field(max_length=128)
    new_password: SecretStr = Field(min_length=15, max_length=128)


class Inquiry(Revision):
    category: Literal["주문", "배송", "취소", "반품", "교환", "회원", "기타",
                      "상품 정보", "사용법", "성분", "재입고", "옵션"] | None = None
    product: PositiveInt | None
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=1000)
    # 상품 Q&A를 상품 상세에 공개할지. 1:1 문의(상품 없음)는 항상 비공개로 저장한다.
    public: bool = False
