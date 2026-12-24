# 회원 요청이 함께 쓰는 입력 형식입니다.
from typing import Annotated

from pydantic import BaseModel, Field, PositiveInt, StringConstraints

# 매장 ID는 DB 거점 ID(warehouse.warehouse_id)다. 오프라인 매장인지는 저장할 때 Repository가 확인한다.
Store = Annotated[str, StringConstraints(pattern=r"^ST-[A-Za-z0-9]{1,29}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=30)]


class Address(BaseModel):
    recipient: Name
    zip: str = Field(pattern=r"^[0-9]{5}$")
    street: str = Field(min_length=1, max_length=120)
    detail: str = Field(max_length=100)


class Revision(BaseModel):
    revision: int = Field(ge=0)
    user_id: PositiveInt
