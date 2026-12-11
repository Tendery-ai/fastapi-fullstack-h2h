import uuid
from typing import Any

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.models import Item, ItemCreate
from tests.utils.item import create_random_item
from tests.utils.user import create_random_user
from tests.utils.utils import random_lower_string


def test_create_item(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Foo", "description": "Fighters"}
    response = client.post(
        f"{settings.API_V1_STR}/items/",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["title"] == data["title"]
    assert content["description"] == data["description"]
    assert "id" in content
    assert "owner_id" in content


def test_read_item(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.get(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["title"] == item.title
    assert content["description"] == item.description
    assert content["id"] == str(item.id)
    assert content["owner_id"] == str(item.owner_id)


def test_read_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        f"{settings.API_V1_STR}/items/{uuid.uuid4()}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Item not found"


def test_read_item_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.get(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 403
    content = response.json()
    assert content["detail"] == "Not enough permissions"


def test_read_items(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    create_random_item(db)
    create_random_item(db)
    response = client.get(
        f"{settings.API_V1_STR}/items/",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert len(content["data"]) >= 2


def test_update_item(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    data = {"title": "Updated title", "description": "Updated description"}
    response = client.put(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["title"] == data["title"]
    assert content["description"] == data["description"]
    assert content["id"] == str(item.id)
    assert content["owner_id"] == str(item.owner_id)


def test_update_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    data = {"title": "Updated title", "description": "Updated description"}
    response = client.put(
        f"{settings.API_V1_STR}/items/{uuid.uuid4()}",
        headers=superuser_token_headers,
        json=data,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Item not found"


def test_update_item_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    data = {"title": "Updated title", "description": "Updated description"}
    response = client.put(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=normal_user_token_headers,
        json=data,
    )
    assert response.status_code == 403
    content = response.json()
    assert content["detail"] == "Not enough permissions"


def test_delete_item(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.delete(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    content = response.json()
    assert content["message"] == "Item deleted successfully"


def test_delete_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.delete(
        f"{settings.API_V1_STR}/items/{uuid.uuid4()}",
        headers=superuser_token_headers,
    )
    assert response.status_code == 404
    content = response.json()
    assert content["detail"] == "Item not found"


def test_delete_item_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.delete(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 403
    content = response.json()
    assert content["detail"] == "Not enough permissions"


def _archive(client: TestClient, headers: dict[str, str], item_id: uuid.UUID) -> Any:
    return client.post(
        f"{settings.API_V1_STR}/items/{item_id}/archive", headers=headers
    )


def _restore(client: TestClient, headers: dict[str, str], item_id: uuid.UUID) -> Any:
    return client.post(
        f"{settings.API_V1_STR}/items/{item_id}/restore", headers=headers
    )


def _ids(response: Any) -> set[str]:
    return {i["id"] for i in response.json()["data"]}


def _normal_user_item(db: Session) -> Item:
    user = crud.get_user_by_email(session=db, email=settings.EMAIL_TEST_USER)
    assert user
    return crud.create_item(
        session=db,
        item_in=ItemCreate(title=random_lower_string()),
        owner_id=user.id,
    )


def test_new_item_is_not_archived(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.get(
        f"{settings.API_V1_STR}/items/{item.id}", headers=superuser_token_headers
    )
    content = response.json()
    assert content["is_archived"] is False
    assert content["archived_at"] is None


def test_archive_and_restore_item(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = _archive(client, superuser_token_headers, item.id)
    assert response.status_code == 200
    content = response.json()
    assert content["is_archived"] is True
    assert content["archived_at"] is not None
    assert content["title"] == item.title

    # still readable by id, with archive fields exposed
    response = client.get(
        f"{settings.API_V1_STR}/items/{item.id}", headers=superuser_token_headers
    )
    assert response.status_code == 200
    assert response.json()["is_archived"] is True
    assert response.json()["archived_at"] == content["archived_at"]

    response = _restore(client, superuser_token_headers, item.id)
    assert response.status_code == 200
    content = response.json()
    assert content["is_archived"] is False
    assert content["archived_at"] is None


def test_archive_twice_keeps_original_archived_at(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    first = _archive(client, superuser_token_headers, item.id).json()
    second = _archive(client, superuser_token_headers, item.id)
    assert second.status_code == 200
    assert second.json()["archived_at"] == first["archived_at"]


def test_restore_not_archived_item_is_noop(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = _restore(client, superuser_token_headers, item.id)
    assert response.status_code == 200
    assert response.json()["is_archived"] is False
    assert response.json()["archived_at"] is None


def test_archive_restore_owner_allowed(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = _normal_user_item(db)
    response = _archive(client, normal_user_token_headers, item.id)
    assert response.status_code == 200
    assert response.json()["is_archived"] is True
    response = client.get(
        f"{settings.API_V1_STR}/items/{item.id}", headers=normal_user_token_headers
    )
    assert response.status_code == 200
    assert response.json()["is_archived"] is True
    response = _restore(client, normal_user_token_headers, item.id)
    assert response.status_code == 200
    assert response.json()["is_archived"] is False


def test_archive_restore_not_enough_permissions(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    item = create_random_item(db)
    assert _archive(client, normal_user_token_headers, item.id).status_code == 403
    db.refresh(item)
    assert item.is_archived is False

    assert _archive(client, superuser_token_headers, item.id).status_code == 200
    assert _restore(client, normal_user_token_headers, item.id).status_code == 403
    db.refresh(item)
    assert item.is_archived is True


def test_archive_restore_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    assert _archive(client, superuser_token_headers, uuid.uuid4()).status_code == 404
    assert _restore(client, superuser_token_headers, uuid.uuid4()).status_code == 404


def test_read_items_hides_archived_by_default(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    active = create_random_item(db)
    archived = create_random_item(db)
    _archive(client, superuser_token_headers, archived.id)
    url = f"{settings.API_V1_STR}/items/"

    response = client.get(url, headers=superuser_token_headers)
    assert str(active.id) in _ids(response)
    assert str(archived.id) not in _ids(response)
    assert response.json()["count"] == len(response.json()["data"])

    response = client.get(
        url, headers=superuser_token_headers, params={"include_archived": True}
    )
    assert {str(active.id), str(archived.id)} <= _ids(response)
    assert response.json()["count"] == len(response.json()["data"])


def test_read_items_archived_filter_for_normal_user(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    active = _normal_user_item(db)
    archived = _normal_user_item(db)
    other = create_random_item(db)
    _archive(client, normal_user_token_headers, archived.id)
    url = f"{settings.API_V1_STR}/items/"

    response = client.get(url, headers=normal_user_token_headers)
    ids = _ids(response)
    assert str(active.id) in ids
    assert str(archived.id) not in ids
    assert str(other.id) not in ids
    count_default = response.json()["count"]
    assert count_default == len(response.json()["data"])

    response = client.get(
        url, headers=normal_user_token_headers, params={"include_archived": True}
    )
    ids = _ids(response)
    assert {str(active.id), str(archived.id)} <= ids
    assert str(other.id) not in ids
    assert response.json()["count"] == count_default + 1


def test_update_archived_item_rejected(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    _archive(client, superuser_token_headers, item.id)
    url = f"{settings.API_V1_STR}/items/{item.id}"
    response = client.put(url, headers=superuser_token_headers, json={"title": "New"})
    assert response.status_code == 400
    db.refresh(item)
    assert item.title != "New"

    _restore(client, superuser_token_headers, item.id)
    response = client.put(url, headers=superuser_token_headers, json={"title": "New"})
    assert response.status_code == 200
    assert response.json()["title"] == "New"


def test_update_cannot_set_archive_fields(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.put(
        f"{settings.API_V1_STR}/items/{item.id}",
        headers=superuser_token_headers,
        json={"title": "Foo", "is_archived": True},
    )
    assert response.status_code == 200
    assert response.json()["is_archived"] is False


def test_delete_archived_item_is_permanent(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    item_id = item.id
    _archive(client, superuser_token_headers, item_id)
    response = client.delete(
        f"{settings.API_V1_STR}/items/{item_id}", headers=superuser_token_headers
    )
    assert response.status_code == 200
    db.expire_all()
    assert db.get(Item, item_id) is None


def test_transfer_item(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    item = _normal_user_item(db)
    old_owner_id = item.owner_id
    new_owner = create_random_user(db)
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(new_owner.id)},
    )
    assert response.status_code == 200
    assert response.json()["owner_id"] == str(new_owner.id)
    db.refresh(item)
    assert item.owner_id == new_owner.id != old_owner_id
    # previous owner loses access
    response = client.get(
        f"{settings.API_V1_STR}/items/{item.id}", headers=normal_user_token_headers
    )
    assert response.status_code == 403


def test_transfer_archived_item_stays_archived(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    _archive(client, superuser_token_headers, item.id)
    new_owner = create_random_user(db)
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(new_owner.id)},
    )
    assert response.status_code == 200
    assert response.json()["owner_id"] == str(new_owner.id)
    assert response.json()["is_archived"] is True


def test_transfer_item_forbidden_for_normal_user(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = _normal_user_item(db)
    new_owner = create_random_user(db)
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/transfer",
        headers=normal_user_token_headers,
        json={"new_owner_id": str(new_owner.id)},
    )
    assert response.status_code == 403
    db.refresh(item)
    assert item.owner_id != new_owner.id


def test_transfer_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    new_owner = create_random_user(db)
    response = client.post(
        f"{settings.API_V1_STR}/items/{uuid.uuid4()}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(new_owner.id)},
    )
    assert response.status_code == 404


def test_transfer_item_target_user_not_found(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    original_owner_id = item.owner_id
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(uuid.uuid4())},
    )
    assert response.status_code == 404
    db.refresh(item)
    assert item.owner_id == original_owner_id


def test_transfer_item_target_user_inactive(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    original_owner_id = item.owner_id
    inactive = create_random_user(db)
    inactive.is_active = False
    db.add(inactive)
    db.commit()
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(inactive.id)},
    )
    assert response.status_code == 400
    db.refresh(item)
    assert item.owner_id == original_owner_id


def test_transfer_item_invalid_body(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": "not-a-uuid"},
    )
    assert response.status_code == 422
