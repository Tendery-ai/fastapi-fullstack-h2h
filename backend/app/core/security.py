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

ACCESS_TOKEN_TYPE = "access"
PASSWORD_RESET_TOKEN_TYPE = "password_reset"
_PASSWORD_RESET_KEY_LABEL = b"password-reset-token-v1"


def get_password_reset_signing_key() -> bytes:
    """Signing key for reset tokens, derived from SECRET_KEY so it differs from
    the key used for access tokens (no extra configuration needed)."""
    return hmac.new(
        settings.SECRET_KEY.encode(), _PASSWORD_RESET_KEY_LABEL, hashlib.sha256
    ).digest()


def password_hash_fingerprint(hashed_password: str) -> str:
    """Keyed fingerprint of the stored password hash, embedded in reset tokens.

    It changes whenever the stored hash changes (password reset/change, or a
    bcrypt -> argon2 upgrade on login), which voids outstanding reset tokens.
    The hash itself is never exposed in the token.
    """
    return hmac.new(
        get_password_reset_signing_key(),
        hashed_password.encode(),
        hashlib.sha256,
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
