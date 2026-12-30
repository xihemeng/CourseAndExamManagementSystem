from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

from app.core.security import validate_password


class StudentRegistration(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=100)
    password: SecretStr = Field(description="非空密码，UTF-8 编码后最多 72 字节")
    class_code: str = Field(min_length=1, max_length=32, examples=["C01"])

    @field_validator("username", "name", "class_code")
    @classmethod
    def clean_text(cls, value: str) -> str:
        if not value.strip() or "\0" in value:
            raise ValueError("字段不能为空白或含空字符")
        return value.strip()

    @field_validator("password")
    @classmethod
    def check_password(cls, value: SecretStr) -> SecretStr:
        validate_password(value.get_secret_value())
        return value


class UserProfile(BaseModel):
    id: int
    username: str
    name: str
    role: Literal["student", "teacher", "admin"]
    class_id: int | None
    class_code: str | None
    class_name: str | None


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class ErrorResponse(BaseModel):
    detail: str
