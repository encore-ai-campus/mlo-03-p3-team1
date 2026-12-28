import re
import string

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from common.core.exceptions import InvalidRequestException


def validate_new_password(password: SecretStr) -> SecretStr:
    value = password.get_secret_value()
    if not (8 <= len(value) <= 128 and re.search(r"[A-Za-z]", value)
            and any(char in string.punctuation for char in value)):
        raise InvalidRequestException("비밀번호는 영문과 특수문자를 포함해 8자 이상으로 입력해 주세요.")
    return password


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr = Field(max_length=254)
    password: SecretStr = Field(max_length=128)


class SignupRequest(LoginRequest):

    @field_validator("password")
    @classmethod
    def validate_password(cls, password: SecretStr) -> SecretStr:
        return validate_new_password(password)
