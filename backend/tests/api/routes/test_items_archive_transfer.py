import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.models import Item, ItemCreate, User, UserCreate
from tests.utils.item import create_random_item
from tests.utils.user import authentication_token_from_email, create_random_user
from tests.utils.utils import random_email, random_lower_string

ITEMS = f"{settings.API_V1_STR}/items"


def _user_with_headers(client: TestClient, db: Session) -> tuple[User, dict[str, str]]:
    email = random_email()
    headers = authentication_token_from_email(client=client, email=email, db=db)
    user = crud.get_user_by_email(session=db, email=email)
    assert user
    return user, headers


def _item_for(db: Session, owner: User) -> Item:
    return crud.create_item(
        session=db,
        item_in=ItemCreate(title=random_lower_string()),
        owner_id=owner.id,
    )


def _listed_ids(
    client: TestClient, headers: dict[str, str], **params: str
) -> tuple[set[str], int]:
    r = client.get(f"{ITEMS}/", headers=headers, params=params)
    assert r.status_code == 200
    body = r.json()
    return {i["id"] for i in body["data"]}, body["count"]


# --- archive / restore -----------------------------------------------------


def test_archived_items_hidden_by_default_and_listed_with_archived_true(
    client: TestClient, db: Session
) -> None:
    owner, headers = _user_with_headers(client, db)
    keep = _item_for(db, owner)
    gone = _item_for(db, owner)

    r = client.post(f"{ITEMS}/{gone.id}/archive", headers=headers)
    assert r.status_code == 200
    assert r.json()["archived_at"] is not None

    ids, count = _listed_ids(client, headers)
    assert ids == {str(keep.id)}
    assert count == 1

    ids, count = _listed_ids(client, headers, archived="true")
    assert ids == {str(gone.id)}
    assert count == 1


def test_restore_puts_item_back_in_default_list(
    client: TestClient, db: Session
) -> None:
    owner, headers = _user_with_headers(client, db)
    item = _item_for(db, owner)
    client.post(f"{ITEMS}/{item.id}/archive", headers=headers)

    r = client.post(f"{ITEMS}/{item.id}/restore", headers=headers)
    assert r.status_code == 200
    assert r.json()["archived_at"] is None

    assert _listed_ids(client, headers) == ({str(item.id)}, 1)
    assert _listed_ids(client, headers, archived="true") == (set(), 0)


def test_archive_is_idempotent_and_keeps_first_timestamp(
    client: TestClient, db: Session
) -> None:
    owner, headers = _user_with_headers(client, db)
    item = _item_for(db, owner)
    first = client.post(f"{ITEMS}/{item.id}/archive", headers=headers).json()
    again = client.post(f"{ITEMS}/{item.id}/archive", headers=headers)
    assert again.status_code == 200
    assert again.json()["archived_at"] == first["archived_at"]

    # restoring an active item is a no-op too
    client.post(f"{ITEMS}/{item.id}/restore", headers=headers)
    r = client.post(f"{ITEMS}/{item.id}/restore", headers=headers)
    assert r.status_code == 200
    assert r.json()["archived_at"] is None


def test_archived_item_still_readable_by_id(client: TestClient, db: Session) -> None:
    owner, headers = _user_with_headers(client, db)
    item = _item_for(db, owner)
    client.post(f"{ITEMS}/{item.id}/archive", headers=headers)
    r = client.get(f"{ITEMS}/{item.id}", headers=headers)
    assert r.status_code == 200
    assert r.json()["archived_at"] is not None


def test_cannot_archive_or_restore_someone_elses_item(
    client: TestClient, db: Session, normal_user_token_headers: dict[str, str]
) -> None:
    item = create_random_item(db)
    for action in ("archive", "restore"):
        r = client.post(
            f"{ITEMS}/{item.id}/{action}", headers=normal_user_token_headers
        )
        assert r.status_code == 403
        assert r.json()["detail"] == "Not enough permissions"
    db.refresh(item)
    assert item.archived_at is None


def test_archive_restore_missing_item_404(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    for action in ("archive", "restore"):
        r = client.post(
            f"{ITEMS}/{uuid.uuid4()}/{action}", headers=superuser_token_headers
        )
        assert r.status_code == 404
        assert r.json()["detail"] == "Item not found"


def test_superuser_can_archive_any_item_and_list_is_filtered(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    item = create_random_item(db)
    r = client.post(f"{ITEMS}/{item.id}/archive", headers=superuser_token_headers)
    assert r.status_code == 200

    active_ids, _ = _listed_ids(client, superuser_token_headers, limit="1000")
    archived_ids, _ = _listed_ids(
        client, superuser_token_headers, archived="true", limit="1000"
    )
    assert str(item.id) not in active_ids
    assert str(item.id) in archived_ids


def test_update_cannot_change_archive_state_or_owner(
    client: TestClient, db: Session
) -> None:
    owner, headers = _user_with_headers(client, db)
    other = create_random_user(db)
    item = _item_for(db, owner)
    client.post(f"{ITEMS}/{item.id}/archive", headers=headers)

    r = client.put(
        f"{ITEMS}/{item.id}",
        headers=headers,
        json={"title": "renamed", "archived_at": None, "owner_id": str(other.id)},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "renamed"
    assert body["archived_at"] is not None
    assert body["owner_id"] == str(owner.id)


# --- transfer --------------------------------------------------------------


def test_superuser_transfers_item_to_active_user(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    old_owner, old_headers = _user_with_headers(client, db)
    new_owner, new_headers = _user_with_headers(client, db)
    item = _item_for(db, old_owner)

    r = client.post(
        f"{ITEMS}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"owner_id": str(new_owner.id)},
    )
    assert r.status_code == 200
    assert r.json()["owner_id"] == str(new_owner.id)

    assert _listed_ids(client, new_headers) == ({str(item.id)}, 1)
    assert _listed_ids(client, old_headers) == (set(), 0)
    assert client.get(f"{ITEMS}/{item.id}", headers=old_headers).status_code == 403
    assert client.get(f"{ITEMS}/{item.id}", headers=new_headers).status_code == 200


def test_transfer_keeps_archived_state(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    old_owner, old_headers = _user_with_headers(client, db)
    new_owner, new_headers = _user_with_headers(client, db)
    item = _item_for(db, old_owner)
    client.post(f"{ITEMS}/{item.id}/archive", headers=old_headers)

    r = client.post(
        f"{ITEMS}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"owner_id": str(new_owner.id)},
    )
    assert r.status_code == 200
    assert r.json()["archived_at"] is not None
    assert _listed_ids(client, new_headers, archived="true") == ({str(item.id)}, 1)


def test_owner_who_is_not_superuser_cannot_transfer(
    client: TestClient, db: Session
) -> None:
    owner, headers = _user_with_headers(client, db)
    other = create_random_user(db)
    item = _item_for(db, owner)

    r = client.post(
        f"{ITEMS}/{item.id}/transfer",
        headers=headers,
        json={"owner_id": str(other.id)},
    )
    assert r.status_code == 403
    assert r.json()["detail"] == "The user doesn't have enough privileges"
    db.refresh(item)
    assert item.owner_id == owner.id


def test_transfer_to_inactive_user_rejected(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    item = create_random_item(db)
    original_owner = item.owner_id
    inactive = crud.create_user(
        session=db,
        user_create=UserCreate(
            email=random_email(), password=random_lower_string(), is_active=False
        ),
    )
    r = client.post(
        f"{ITEMS}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"owner_id": str(inactive.id)},
    )
    assert r.status_code == 400
    assert r.json()["detail"] == "Items can only be transferred to active users"
    db.refresh(item)
    assert item.owner_id == original_owner


def test_transfer_to_missing_user_or_missing_item_404(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    item = create_random_item(db)
    r = client.post(
        f"{ITEMS}/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"owner_id": str(uuid.uuid4())},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Target user not found"

    target = create_random_user(db)
    r = client.post(
        f"{ITEMS}/{uuid.uuid4()}/transfer",
        headers=superuser_token_headers,
        json={"owner_id": str(target.id)},
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "Item not found"


def test_transfer_requires_owner_id(
    client: TestClient, db: Session, superuser_token_headers: dict[str, str]
) -> None:
    item = create_random_item(db)
    r = client.post(
        f"{ITEMS}/{item.id}/transfer", headers=superuser_token_headers, json={}
    )
    assert r.status_code == 422
