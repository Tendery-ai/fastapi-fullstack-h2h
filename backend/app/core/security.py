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

# Values of the `typ` claim, so tokens minted for one purpose can't be used for another
TOKEN_TYPE_ACCESS = "access"
TOKEN_TYPE_RESET = "reset"


def reset_signing_key() -> str:
    """Signing key for password reset tokens, derived from SECRET_KEY.

    Kept separate from the key used for login access tokens.
    """
    return hmac.new(
        settings.SECRET_KEY.encode(), b"password-reset-v1", hashlib.sha256
    ).hexdigest()


def password_fingerprint(hashed_password: str) -> str:
    """Keyed, truncated fingerprint of the current password hash.

    Embedded in reset tokens so they stop working once the password changes (a
    reset, a password change, or a hash upgrade on login), which makes them
    effectively single-use. It doesn't reveal the stored hash.
    """
    return hmac.new(
        reset_signing_key().encode(), hashed_password.encode(), hashlib.sha256
    ).hexdigest()[:32]


def verify_password_fingerprint(fingerprint: str, hashed_password: str) -> bool:
    return hmac.compare_digest(fingerprint, password_fingerprint(hashed_password))


def create_access_token(subject: str | Any, expires_delta: timedelta) -> str:
    expire = datetime.now(UTC) + expires_delta
    to_encode = {"exp": expire, "sub": str(subject), "typ": TOKEN_TYPE_ACCESS}
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_password(
    plain_password: str, hashed_password: str
) -> tuple[bool, str | None]:
    return password_hash.verify_and_update(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return password_hash.hash(password)
