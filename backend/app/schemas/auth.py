from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    field_validator,
    model_validator,
)

from app.core.security import validate_password
from app.schemas.courses import ResourceId

Role = Literal["student", "teacher", "admin"]
RealName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^\x00]+$"
    ),
]


class NewPassword(BaseModel):
    model_config = ConfigDict(extra="forbid")
    new_password: SecretStr

    @field_validator("new_password")
    @classmethod
    def strong_password(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        validate_password(password)
        if len(password.strip()) < 8:
            raise ValueError("密码至少需要 8 个字符")
        return value


class PasswordChange(NewPassword):
    current_password: SecretStr


class AccountCreate(NewPassword):
    username: str = Field(min_length=1, max_length=64, pattern=r"^[^\s\x00]+$")
    name: RealName
    role: Literal["student", "teacher"]
    class_id: ResourceId | None = None

    @model_validator(mode="after")
    def check_class(self):
        if (self.role == "student") != (self.class_id is not None):
            raise ValueError("只有学生需要指定班级")
        return self


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: RealName | None = None
    is_active: bool | None = Field(default=None, strict=True)

    @model_validator(mode="after")
    def check_fields(self):
        if not self.model_fields_set or None in self.model_dump(exclude_unset=True).values():
            raise ValueError("请指定姓名或启用状态")
        return self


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
    role: Role
    must_change_password: bool
    class_id: int | None
    class_code: str | None
    class_name: str | None


class AccountInfo(UserProfile):
    is_active: bool


class AccountPage(BaseModel):
    total: int
    items: list[AccountInfo]


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"


class ErrorResponse(BaseModel):
    detail: str
