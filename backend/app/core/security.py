from datetime import UTC, datetime, timedelta

import jwt
from passlib.context import CryptContext

from app.core.config import AuthSettings
from app.core.errors import Unauthorized

auth = AuthSettings()
ALGORITHM = "HS256"
AUDIENCE = f"course-exam-{auth.app_env}"
passwords = CryptContext(schemes=["bcrypt"], bcrypt__truncate_error=True)


def validate_password(password: str) -> None:
    if not password.strip() or "\0" in password or len(password.encode("utf-8")) > 72:
        raise ValueError("密码不能为空白、含空字符或超过 72 个 UTF-8 字节")


def hash_password(password: str) -> str:
    validate_password(password)
    return passwords.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        validate_password(password)
    except ValueError:
        return False
    if password_hash is None:
        # Keep a missing account on the same slow verification path.
        return passwords.dummy_verify()
    return passwords.verify(password, password_hash)


def create_access_token(user_id: int) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user_id),
        "aud": AUDIENCE,
        "iat": now,
        "exp": now + timedelta(minutes=auth.jwt_expire_minutes),
    }
    return jwt.encode(claims, auth.jwt_secret.get_secret_value(), algorithm=ALGORITHM)


def decode_access_token(token: str) -> int:
    try:
        claims = jwt.decode(
            token,
            auth.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            audience=AUDIENCE,
            options={"require": ["sub", "iat", "exp", "aud"]},
        )
        user_id = int(claims["sub"])
        if not 0 < user_id <= 2_147_483_647 or str(user_id) != claims["sub"]:
            raise ValueError("Invalid user id")
        return user_id
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        raise Unauthorized("登录凭证无效或已过期") from None
