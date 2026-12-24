from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

from common.core.exceptions import InvalidRequestException


class SignupRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr = Field(max_length=254)
    password: SecretStr

    @field_validator("password")
    @classmethod
    def validate_password(cls, password: SecretStr) -> SecretStr:
        value = password.get_secret_value()
        if not 15 <= len(value) <= 128 or not value.strip():
            raise InvalidRequestException("비밀번호는 15~128자로 입력해 주세요.")
        return password
