from datetime import UTC, datetime, timedelta

import jwt
from passlib.context import CryptContext

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"
password_context = CryptContext(schemes=["bcrypt"], bcrypt__truncate_error=True)


def hash_password(password: str) -> str:
    return password_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    if len(password.encode("utf-8")) > 72:
        return False
    return password_context.verify(password, password_hash)


def _signing_key() -> str:
    secret = get_settings().jwt_secret_key
    if secret is None or len(secret.get_secret_value().encode("utf-8")) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 bytes")
    return secret.get_secret_value()


def create_access_token(subject: str | int) -> str:
    issued_at = datetime.now(UTC)
    expires_at = issued_at + timedelta(
        minutes=get_settings().access_token_expire_minutes
    )
    return jwt.encode(
        {"sub": str(subject), "iat": issued_at, "exp": expires_at},
        _signing_key(),
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token(token: str) -> str:
    payload = jwt.decode(
        token,
        _signing_key(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "iat", "exp"]},
    )
    return payload["sub"]
