from typing import Annotated, Literal

from pydantic import BaseModel, Field, PositiveInt, SecretStr, field_validator

from common.member.schemas import Address, Revision, Store

from .auth import validate_new_password


class Withdrawal(BaseModel):
    password: SecretStr = Field(max_length=128)


class Alert(BaseModel):
    id: PositiveInt
    store: Store


class Preferences(Revision):
    name: str = Field(max_length=24)
    cart: dict[PositiveInt, Annotated[int, Field(ge=1, le=20)]] = Field(max_length=2500)
    likes: list[PositiveInt] = Field(max_length=2500)
    favorites: list[Store] = Field(max_length=2000)
    alerts: list[Alert] = Field(max_length=5000)
    addresses: list[Address] = Field(max_length=100)


class Profile(Revision):
    name: str = Field(max_length=24)
    age: int | None = Field(default=None, ge=1, le=120)
    gender: Literal["여성", "남성", "기타"] | None = None
    preferred_store_id: Store | None = None


class PasswordChange(Revision):
    current: SecretStr = Field(max_length=128)
    new_password: SecretStr

    @field_validator("new_password")
    @classmethod
    def validate_password(cls, password: SecretStr) -> SecretStr:
        return validate_new_password(password)
