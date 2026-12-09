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

# Every JWT we issue carries a "type" claim, and each type is checked where it is used,
# so a token minted for one purpose can never be accepted for another.
ACCESS_TOKEN_TYPE = "access"
PASSWORD_RESET_TOKEN_TYPE = "password_reset"


def _derive_key(purpose: str) -> str:
    """A signing key for one purpose, derived from SECRET_KEY (HMAC-SHA256)."""
    return hmac.new(
        settings.SECRET_KEY.encode(), f"jwt-key:{purpose}".encode(), hashlib.sha256
    ).hexdigest()


def password_reset_signing_key() -> str:
    """Reset tokens are signed with their own key, never with the login key."""
    return _derive_key(PASSWORD_RESET_TOKEN_TYPE)


def password_fingerprint(hashed_password: str) -> str:
    """A keyed digest of the stored password hash, safe to put inside a token.

    It changes whenever the password changes, so a reset token that embeds it stops
    working once the password has been reset or changed by any route.
    """
    return hmac.new(
        password_reset_signing_key().encode(), hashed_password.encode(), hashlib.sha256
    ).hexdigest()


def create_access_token(subject: str | Any, expires_delta: timedelta) -> str:
    expire = datetime.now(UTC) + expires_delta
    to_encode = {"exp": expire, "sub": str(subject), "type": ACCESS_TOKEN_TYPE}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_password(
    plain_password: str, hashed_password: str
) -> tuple[bool, str | None]:
    return password_hash.verify_and_update(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return password_hash.hash(password)
