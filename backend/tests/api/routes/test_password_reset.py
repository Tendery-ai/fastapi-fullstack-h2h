"""Password reset hardening: reset links are single-use and are their own token type.

These tests drive the flow through the API: the token is read from the reset email
that `/password-recovery/{email}` sends, so they describe behaviour, not internals.
"""

import re
import threading
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import jwt
from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core import security
from app.core.config import settings
from app.core.security import verify_password
from app.models import User, UserCreate, UserUpdate
from tests.utils.user import user_authentication_headers
from tests.utils.utils import random_email, random_lower_string

TOKEN_IN_LINK = re.compile(r"reset-password\?token=([A-Za-z0-9_\-\.]+)")


def _create_user(db: Session) -> tuple[User, str]:
    password = random_lower_string()
    user = crud.create_user(
        session=db,
        user_create=UserCreate(email=random_email(), password=password),
    )
    return user, password


def _reset_link_token(client: TestClient, email: str) -> str:
    """The token inside the reset link the user gets by email."""
    with patch("app.api.routes.login.send_email") as send_email:
        r = client.post(f"{settings.API_V1_STR}/password-recovery/{email}")
    assert r.status_code == 200
    send_email.assert_called_once()
    match = TOKEN_IN_LINK.search(send_email.call_args.kwargs["html_content"])
    assert match, "reset link not found in email body"
    return match.group(1)


def _reset(client: TestClient, token: str, new_password: str) -> tuple[int, str]:
    r = client.post(
        f"{settings.API_V1_STR}/reset-password/",
        json={"token": token, "new_password": new_password},
    )
    return r.status_code, r.json().get("detail") or r.json().get("message")


def test_reset_link_works_once(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    token = _reset_link_token(client, user.email)
    first_password = random_lower_string()

    assert _reset(client, token, first_password) == (
        200,
        "Password updated successfully",
    )
    # Replaying the same link must not reset the password again.
    assert _reset(client, token, random_lower_string()) == (400, "Invalid token")

    db.refresh(user)
    verified, _ = verify_password(first_password, user.hashed_password)
    assert verified


def test_reset_link_dies_after_user_changes_password(
    client: TestClient, db: Session
) -> None:
    user, password = _create_user(db)
    token = _reset_link_token(client, user.email)

    headers = user_authentication_headers(
        client=client, email=user.email, password=password
    )
    r = client.patch(
        f"{settings.API_V1_STR}/users/me/password",
        headers=headers,
        json={"current_password": password, "new_password": random_lower_string()},
    )
    assert r.status_code == 200

    assert _reset(client, token, random_lower_string()) == (400, "Invalid token")


def test_reset_link_dies_after_admin_sets_password(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    token = _reset_link_token(client, user.email)

    crud.update_user(
        session=db, db_user=user, user_in=UserUpdate(password=random_lower_string())
    )

    assert _reset(client, token, random_lower_string()) == (400, "Invalid token")


def test_older_reset_links_die_once_any_link_is_used(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    older = _reset_link_token(client, user.email)
    newer = _reset_link_token(client, user.email)

    assert _reset(client, newer, random_lower_string())[0] == 200
    assert _reset(client, older, random_lower_string()) == (400, "Invalid token")


def test_reset_link_dies_after_email_change(client: TestClient, db: Session) -> None:
    """A link mailed to an address the account no longer uses must not work."""
    user, _ = _create_user(db)
    token = _reset_link_token(client, user.email)

    crud.update_user(session=db, db_user=user, user_in=UserUpdate(email=random_email()))

    assert _reset(client, token, random_lower_string()) == (400, "Invalid token")


def test_unused_reset_link_still_works(client: TestClient, db: Session) -> None:
    user, password = _create_user(db)
    token = _reset_link_token(client, user.email)
    # Logging in with the current password (no rehash needed) keeps the link valid.
    user_authentication_headers(client=client, email=user.email, password=password)

    assert _reset(client, token, random_lower_string())[0] == 200


def test_reset_token_is_not_signed_with_the_login_secret(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    token = _reset_link_token(client, user.email)

    try:
        jwt.decode(token, settings.SECRET_KEY, algorithms=[security.ALGORITHM])
    except jwt.InvalidSignatureError:
        pass
    else:
        raise AssertionError("reset token verifies with the login signing key")


def test_reset_token_cannot_be_used_to_log_in(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    token = _reset_link_token(client, user.email)

    r = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert r.status_code == 403


def test_access_token_cannot_reset_password(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    access_token = normal_user_token_headers["Authorization"].removeprefix("Bearer ")

    assert _reset(client, access_token, random_lower_string()) == (
        400,
        "Invalid token",
    )


def test_old_style_reset_token_signed_with_login_secret_is_rejected(
    client: TestClient, db: Session
) -> None:
    """The pre-hardening format: {sub: email} signed with SECRET_KEY, no type."""
    user, _ = _create_user(db)
    now = datetime.now(UTC)
    legacy = jwt.encode(
        {"exp": now + timedelta(hours=1), "nbf": now, "sub": user.email},
        settings.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )

    assert _reset(client, legacy, random_lower_string()) == (400, "Invalid token")


def test_untyped_access_token_is_rejected(client: TestClient, db: Session) -> None:
    """A login token must say it is an access token; an untyped JWT is not one."""
    user, _ = _create_user(db)
    untyped = jwt.encode(
        {"exp": datetime.now(UTC) + timedelta(minutes=5), "sub": str(user.id)},
        settings.SECRET_KEY,
        algorithm=security.ALGORITHM,
    )

    r = client.post(
        f"{settings.API_V1_STR}/login/test-token",
        headers={"Authorization": f"Bearer {untyped}"},
    )
    assert r.status_code == 403


def test_reset_token_with_wrong_type_is_rejected(
    client: TestClient, db: Session
) -> None:
    """Even signed with the reset key, a token must declare the reset type."""
    user, _ = _create_user(db)
    now = datetime.now(UTC)
    wrong_type = jwt.encode(
        {
            "exp": now + timedelta(hours=1),
            "nbf": now,
            "sub": user.email,
            "type": security.ACCESS_TOKEN_TYPE,
            "pwd": security.password_fingerprint(user.hashed_password),
        },
        security.password_reset_signing_key(),
        algorithm=security.ALGORITHM,
    )

    assert _reset(client, wrong_type, random_lower_string()) == (400, "Invalid token")


def test_same_link_submitted_twice_at_once_resets_only_once(
    client: TestClient, db: Session
) -> None:
    user, _ = _create_user(db)
    token = _reset_link_token(client, user.email)
    start = threading.Barrier(2)
    results: list[int] = []

    def submit() -> None:
        start.wait()
        results.append(_reset(client, token, random_lower_string())[0])

    threads = [threading.Thread(target=submit) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert sorted(results) == [200, 400]


def test_reset_token_without_password_binding_is_rejected(
    client: TestClient, db: Session
) -> None:
    """A reset token must be bound to a password; one without the binding is void."""
    user, _ = _create_user(db)
    now = datetime.now(UTC)
    unbound = jwt.encode(
        {
            "exp": now + timedelta(hours=1),
            "nbf": now,
            "sub": user.email,
            "type": security.PASSWORD_RESET_TOKEN_TYPE,
        },
        security.password_reset_signing_key(),
        algorithm=security.ALGORITHM,
    )

    assert _reset(client, unbound, random_lower_string()) == (400, "Invalid token")


def test_expired_reset_link_is_rejected(client: TestClient, db: Session) -> None:
    user, _ = _create_user(db)
    with patch("app.utils.settings.EMAIL_RESET_TOKEN_EXPIRE_HOURS", -1):
        token = _reset_link_token(client, user.email)

    assert _reset(client, token, random_lower_string()) == (400, "Invalid token")
