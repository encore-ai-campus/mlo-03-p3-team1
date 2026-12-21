from typing import Annotated, Literal
from pydantic import BaseModel, Field, PositiveInt, SecretStr, StringConstraints

Store = Annotated[int, Field(ge=1, le=699999)]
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
    favorites: list[Store] = Field(max_length=1360)
    alerts: list[Alert] = Field(max_length=5000)
    addresses: list[Address] = Field(max_length=100)


class Checkout(Revision):
    address: Address
    amount: PositiveInt


class Claim(Revision):
    order: PositiveInt
    action: Literal["주문 취소", "교환", "반품"]


class Review(Revision):
    order: PositiveInt
    id: PositiveInt
    stars: int = Field(ge=1, le=5)
    body: str = Field(min_length=1, max_length=500)
    remove: bool = False


class Inquiry(Revision):
    product: PositiveInt | None
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(min_length=1, max_length=1000)
