from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlmodel import Session

from app import crud
from app.core import security
from app.core.config import settings
from app.core.security import (
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.crud import create_user
from app.models import User, UserCreate, UserUpdate
from app.utils import generate_password_reset_token
from tests.utils.user import user_authentication_headers
from tests.utils.utils import random_email, random_lower_string


def test_get_access_token(client: TestClient) -> None:
    login_data = {
        "username": settings.FIRST_SUPERUSER,
        "password": settings.FIRST_SUPERUSER_PASSWORD,
    }
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    tokens = r.json()
    assert r.status_code == 200
    assert "access_token" in tokens
    assert tokens["access_token"]


def test_get_access_token_incorrect_password(client: TestClient) -> None:
    login_data = {
        "username": settings.FIRST_SUPERUSER,
        "password": "incorrect",
    }
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    assert r.status_code == 400


def test_use_access_token(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    r = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers=superuser_token_headers,
    )
    result = r.json()
    assert r.status_code == 200
    assert "email" in result


def test_recovery_password(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    with (
        patch("app.core.config.settings.SMTP_HOST", "smtp.example.com"),
        patch("app.core.config.settings.SMTP_USER", "admin@example.com"),
    ):
        email = "test@example.com"
        r = client.post(
            f"{settings.API_V1_STR}/password-recovery/{email}",
            headers=normal_user_token_headers,
        )
        assert r.status_code == 200
        assert r.json() == {
            "message": "If that email is registered, we sent a password recovery link"
        }


def test_recovery_password_user_not_exits(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    email = "jVgQr@example.com"
    r = client.post(
        f"{settings.API_V1_STR}/password-recovery/{email}",
        headers=normal_user_token_headers,
    )
    # Should return 200 with generic message to prevent email enumeration attacks
    assert r.status_code == 200
    assert r.json() == {
        "message": "If that email is registered, we sent a password recovery link"
    }


def test_reset_password(client: TestClient, db: Session) -> None:
    email = random_email()
    password = random_lower_string()
    new_password = random_lower_string()

    user_create = UserCreate(
        email=email,
        full_name="Test User",
        password=password,
        is_active=True,
        is_superuser=False,
    )
    user = create_user(session=db, user_create=user_create)
    token = generate_password_reset_token(
        email=email, hashed_password=user.hashed_password
    )
    headers = user_authentication_headers(client=client, email=email, password=password)
    data = {"new_password": new_password, "token": token}

    r = client.post(
        f"{settings.API_V1_STR}/reset-password/",
        headers=headers,
        json=data,
    )

    assert r.status_code == 200
    assert r.json() == {"message": "Password updated successfully"}

    db.refresh(user)
    verified, _ = verify_password(new_password, user.hashed_password)
    assert verified


def test_reset_password_invalid_token(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"new_password": "changethis", "token": "invalid"}
    r = client.post(
        f"{settings.API_V1_STR}/reset-password/",
        headers=superuser_token_headers,
        json=data,
    )
    response = r.json()

    assert "detail" in response
    assert r.status_code == 400
    assert response["detail"] == "Invalid token"


def _create_user(db: Session) -> tuple[User, str]:
    password = random_lower_string()
    user = create_user(
        session=db,
        user_create=UserCreate(email=random_email(), password=password),
    )
    return user, password


def _reset(client: TestClient, token: str, new_password: str = "newpassword123") -> int:
    r = client.post(
        f"{settings.API_V1_STR}/reset-password/",
        json={"new_password": new_password, "token": token},
    )
    if r.status_code == 400:
        assert r.json()["detail"] == "Invalid token"
    status_code: int = r.status_code
    return status_code


def _custom_reset_token(key: str | bytes, **claims: object) -> str:
    now = datetime.now(UTC)
    payload: dict[str, object] = {
        "exp": now + timedelta(hours=1),
        "nbf": now - timedelta(seconds=5),
    }
    payload.update(claims)
    return jwt.encode(payload, key, algorithm=security.ALGORITHM)


def test_reset_password_token_is_single_use(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )

    assert _reset(client, token) == 200
    assert _reset(client, token, "anotherpassword123") == 400

    db.refresh(user)
    verified, _ = verify_password("newpassword123", user.hashed_password)
    assert verified


def test_reset_password_token_voided_after_login_with_new_password(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    assert _reset(client, token) == 200
    r = client.post(
        f"{settings.API_V1_STR}/login/access-token",
        data={"username": user.email, "password": "newpassword123"},
    )
    assert r.status_code == 200
    assert _reset(client, token, "anotherpassword123") == 400


def test_reset_password_token_voided_by_password_change(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    crud.update_user(
        session=db, db_user=user, user_in=UserUpdate(password="changedpassword123")
    )

    assert _reset(client, token) == 400
    db.refresh(user)
    verified, _ = verify_password("changedpassword123", user.hashed_password)
    assert verified


def test_reset_password_token_voided_by_bcrypt_upgrade(
    client: TestClient, db: Session
) -> None:
    password = random_lower_string()
    user = User(
        email=random_email(),
        hashed_password=BcryptHasher().hash(password),
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    # Logging in rewrites the legacy hash, which voids the token (fail-safe)
    r = client.post(
        f"{settings.API_V1_STR}/login/access-token",
        data={"username": user.email, "password": password},
    )
    assert r.status_code == 200
    assert _reset(client, token) == 400


def test_reset_password_rejects_access_token(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    access_token = create_access_token(user.id, expires_delta=timedelta(minutes=5))
    assert _reset(client, access_token) == 400


def test_reset_password_rejects_token_signed_with_secret_key(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    token = _custom_reset_token(
        settings.SECRET_KEY,
        sub=user.email,
        type=security.PASSWORD_RESET_TOKEN_TYPE,
        fp=security.password_hash_fingerprint(user.hashed_password),
    )
    assert _reset(client, token) == 400


def test_reset_password_rejects_wrong_type_or_missing_claims(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    key = security.get_password_reset_signing_key()
    fp = security.password_hash_fingerprint(user.hashed_password)
    valid = {"sub": user.email, "type": "password_reset", "fp": fp}

    assert (
        _reset(client, _custom_reset_token(key, **{**valid, "type": "access"})) == 400
    )
    for claim in ("type", "fp", "sub"):
        claims = {k: v for k, v in valid.items() if k != claim}
        assert _reset(client, _custom_reset_token(key, **claims)) == 400
    assert _reset(client, _custom_reset_token(key, **{**valid, "fp": 1})) == 400
    # Sanity: the same crafted token with all claims is accepted
    assert _reset(client, _custom_reset_token(key, **valid)) == 200


def test_reset_token_cannot_be_used_as_login_token(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    r = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403


def test_reset_type_claim_alone_blocks_login_use(
    client: TestClient, db: Session
) -> None:
    """Signed with SECRET_KEY and subject = user id: only the type check stops it."""
    user, _ = _create_user(db)
    token = _custom_reset_token(
        settings.SECRET_KEY, sub=str(user.id), type=security.PASSWORD_RESET_TOKEN_TYPE
    )
    r = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403
    # Control: the same token without the type claim is accepted (legacy tokens)
    legacy = _custom_reset_token(settings.SECRET_KEY, sub=str(user.id))
    r = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers={"Authorization": f"Bearer {legacy}"},
    )
    assert r.status_code == 200


def test_login_with_bcrypt_password_upgrades_to_argon2(
    client: TestClient, db: Session
) -> None:
    """Test that logging in with a bcrypt password hash upgrades it to argon2."""
    email = random_email()
    password = random_lower_string()

    # Create a bcrypt hash directly (simulating legacy password)
    bcrypt_hasher = BcryptHasher()
    bcrypt_hash = bcrypt_hasher.hash(password)
    assert bcrypt_hash.startswith("$2")  # bcrypt hashes start with $2

    user = User(email=email, hashed_password=bcrypt_hash, is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)

    assert user.hashed_password.startswith("$2")

    login_data = {"username": email, "password": password}
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    assert r.status_code == 200
    tokens = r.json()
    assert "access_token" in tokens

    db.refresh(user)

    # Verify the hash was upgraded to argon2
    assert user.hashed_password.startswith("$argon2")

    verified, updated_hash = verify_password(password, user.hashed_password)
    assert verified
    # Should not need another update since it's already argon2
    assert updated_hash is None


def test_login_with_argon2_password_keeps_hash(client: TestClient, db: Session) -> None:
    """Test that logging in with an argon2 password hash does not update it."""
    email = random_email()
    password = random_lower_string()

    # Create an argon2 hash (current default)
    argon2_hash = get_password_hash(password)
    assert argon2_hash.startswith("$argon2")

    # Create user with argon2 hash
    user = User(email=email, hashed_password=argon2_hash, is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)

    original_hash = user.hashed_password

    login_data = {"username": email, "password": password}
    r = client.post(f"{settings.API_V1_STR}/login/access-token", data=login_data)
    assert r.status_code == 200
    tokens = r.json()
    assert "access_token" in tokens

    db.refresh(user)

    assert user.hashed_password == original_hash
    assert user.hashed_password.startswith("$argon2")
