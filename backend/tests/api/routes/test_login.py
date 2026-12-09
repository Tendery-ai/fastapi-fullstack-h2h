from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from pwdlib.hashers.bcrypt import BcryptHasher
from sqlmodel import Session

from app.core import security
from app.core.config import settings
from app.core.security import get_password_hash, verify_password
from app.crud import create_user
from app.models import User, UserCreate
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


def _create_user(db: Session) -> tuple[User, str]:
    password = random_lower_string()
    user = create_user(
        session=db,
        user_create=UserCreate(email=random_email(), password=password),
    )
    return user, password


def _reset(client: TestClient, token: str, new_password: str) -> Any:
    return client.post(
        f"{settings.API_V1_STR}/reset-password/",
        json={"new_password": new_password, "token": token},
    )


def test_reset_password_token_single_use(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    first_password = random_lower_string()

    r = _reset(client, token, first_password)
    assert r.status_code == 200

    r = _reset(client, token, random_lower_string())
    assert r.status_code == 400
    assert r.json()["detail"] == "Invalid token"

    db.refresh(user)
    assert verify_password(first_password, user.hashed_password)[0]


def test_reset_password_token_invalid_after_password_change(
    client: TestClient, db: Session
) -> None:
    user, password = _create_user(db)
    old_token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    headers = user_authentication_headers(
        client=client, email=user.email, password=password
    )
    new_password = random_lower_string()
    r = client.patch(
        f"{settings.API_V1_STR}/users/me/password",
        headers=headers,
        json={"current_password": password, "new_password": new_password},
    )
    assert r.status_code == 200

    r = _reset(client, old_token, random_lower_string())
    assert r.status_code == 400
    assert r.json()["detail"] == "Invalid token"
    db.refresh(user)
    assert verify_password(new_password, user.hashed_password)[0]

    # A token issued after the change works
    db.refresh(user)
    new_token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    assert _reset(client, new_token, random_lower_string()).status_code == 200


def test_reset_password_token_for_other_users_hash_rejected(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    other, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=other.hashed_password
    )
    assert _reset(client, token, random_lower_string()).status_code == 400


def test_access_token_rejected_as_reset_token(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    access_token = security.create_access_token(user.id, timedelta(minutes=5))
    r = _reset(client, access_token, random_lower_string())
    assert r.status_code == 400
    assert r.json()["detail"] == "Invalid token"

    # Even signed with the reset key and carrying the fingerprint, typ must be "reset"
    wrong_typ = jwt.encode(
        {
            "exp": datetime.now(UTC) + timedelta(minutes=5),
            "sub": user.email,
            "typ": security.TOKEN_TYPE_ACCESS,
            "fph": security.password_fingerprint(user.hashed_password),
        },
        security.reset_signing_key(),
        algorithm=security.ALGORITHM,
    )
    assert _reset(client, wrong_typ, random_lower_string()).status_code == 400

    # Signed with the login key, otherwise a valid reset token
    login_key_signed = jwt.encode(
        {
            "exp": datetime.now(UTC) + timedelta(minutes=5),
            "sub": user.email,
            "typ": security.TOKEN_TYPE_RESET,
            "fph": security.password_fingerprint(user.hashed_password),
        },
        settings.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )
    assert _reset(client, login_key_signed, random_lower_string()).status_code == 400


def test_reset_token_rejected_as_access_token(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    token = generate_password_reset_token(
        email=user.email, hashed_password=user.hashed_password
    )
    r = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403


def test_access_token_without_type_rejected(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    token = jwt.encode(
        {"exp": datetime.now(UTC) + timedelta(minutes=5), "sub": str(user.id)},
        settings.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )
    r = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403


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
