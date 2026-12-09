import hashlib
import hmac
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib.hashers.bcrypt import BcryptHasher

from app.core.config import settings

password_hash = PasswordHash(
    (
        Argon2Hasher(),
        BcryptHasher(),
    )
)


ALGORITHM = "HS256"

TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_PASSWORD_RESET = "password_reset"


def _derive_key(purpose: str) -> str:
    """Derive a purpose-specific signing key so tokens of different kinds can
    never be validated with each other's key."""
    return hmac.new(
        settings.SECRET_KEY.encode(), f"token-key:{purpose}".encode(), hashlib.sha256
    ).hexdigest()


def create_access_token(subject: str | Any, expires_delta: timedelta) -> str:
    expire = datetime.now(UTC) + expires_delta
    to_encode = {"exp": expire, "sub": str(subject), "type": TOKEN_TYPE_ACCESS}
    encoded_jwt = jwt.encode(
        to_encode, _derive_key(TOKEN_TYPE_ACCESS), algorithm=ALGORITHM
    )
    return encoded_jwt


def decode_access_token(token: str) -> dict[str, Any]:
    payload: dict[str, Any] = jwt.decode(
        token,
        _derive_key(TOKEN_TYPE_ACCESS),
        algorithms=[ALGORITHM],
        options={"require": ["exp", "sub", "type"]},
    )
    if payload.get("type") != TOKEN_TYPE_ACCESS:
        raise jwt.InvalidTokenError("Wrong token type")
    return payload


def password_fingerprint(hashed_password: str) -> str:
    """Non-reversible fingerprint of the current password hash.

    Embedded in reset tokens so they stop working once the password changes.
    """
    return hmac.new(
        _derive_key("password-fingerprint").encode(),
        hashed_password.encode(),
        hashlib.sha256,
    ).hexdigest()[:32]


def create_password_reset_token(
    *, email: str, hashed_password: str, expires_delta: timedelta
) -> str:
    now = datetime.now(UTC)
    to_encode = {
        "exp": now + expires_delta,
        "nbf": now,
        "sub": email,
        "type": TOKEN_TYPE_PASSWORD_RESET,
        "pwd": password_fingerprint(hashed_password),
    }
    return jwt.encode(
        to_encode, _derive_key(TOKEN_TYPE_PASSWORD_RESET), algorithm=ALGORITHM
    )


def decode_password_reset_token(token: str) -> tuple[str, str]:
    """Return (email, password fingerprint) or raise InvalidTokenError."""
    payload = jwt.decode(
        token,
        _derive_key(TOKEN_TYPE_PASSWORD_RESET),
        algorithms=[ALGORITHM],
        options={"require": ["exp", "sub", "type", "pwd"]},
    )
    if payload.get("type") != TOKEN_TYPE_PASSWORD_RESET:
        raise jwt.InvalidTokenError("Wrong token type")
    return str(payload["sub"]), str(payload["pwd"])


def verify_password(
    plain_password: str, hashed_password: str
) -> tuple[bool, str | None]:
    return password_hash.verify_and_update(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return password_hash.hash(password)
