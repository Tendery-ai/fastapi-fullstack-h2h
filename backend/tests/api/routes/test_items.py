import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app.core.config import settings
from tests.utils.item import create_random_item
from tests.utils.user import create_random_user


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


def test_archive_and_restore_item(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/archive",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["archived_at"] is not None

    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/restore",
        headers=superuser_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["archived_at"] is None


def test_archive_item_is_idempotent(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    url = f"{settings.API_V1_STR}/items/{item.id}/archive"
    first = client.post(url, headers=superuser_token_headers).json()
    second = client.post(url, headers=superuser_token_headers).json()
    assert first["archived_at"] == second["archived_at"]


def test_archived_items_hidden_by_default(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    count_before = client.get(
        f"{settings.API_V1_STR}/items/", headers=superuser_token_headers
    ).json()["count"]
    client.post(
        f"{settings.API_V1_STR}/items/{item.id}/archive",
        headers=superuser_token_headers,
    )

    default = client.get(
        f"{settings.API_V1_STR}/items/?limit=1000", headers=superuser_token_headers
    ).json()
    assert str(item.id) not in [i["id"] for i in default["data"]]

    included = client.get(
        f"{settings.API_V1_STR}/items/?limit=1000&include_archived=true",
        headers=superuser_token_headers,
    ).json()
    assert str(item.id) in [i["id"] for i in included["data"]]
    assert default["count"] == count_before - 1
    assert included["count"] >= count_before


def test_archived_item_can_still_be_read_by_id(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    client.post(
        f"{settings.API_V1_STR}/items/{item.id}/archive",
        headers=superuser_token_headers,
    )
    response = client.get(
        f"{settings.API_V1_STR}/items/{item.id}", headers=superuser_token_headers
    )
    assert response.status_code == 200
    assert response.json()["archived_at"] is not None


def test_normal_user_can_archive_and_restore_own_item(
    client: TestClient, normal_user_token_headers: dict[str, str]
) -> None:
    created = client.post(
        f"{settings.API_V1_STR}/items/",
        headers=normal_user_token_headers,
        json={"title": "Mine"},
    ).json()
    response = client.post(
        f"{settings.API_V1_STR}/items/{created['id']}/archive",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 200
    listed = client.get(
        f"{settings.API_V1_STR}/items/", headers=normal_user_token_headers
    ).json()
    assert created["id"] not in [i["id"] for i in listed["data"]]
    response = client.post(
        f"{settings.API_V1_STR}/items/{created['id']}/restore",
        headers=normal_user_token_headers,
    )
    assert response.status_code == 200
    assert response.json()["archived_at"] is None


def test_archive_restore_item_not_found(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    for action in ("archive", "restore"):
        response = client.post(
            f"{settings.API_V1_STR}/items/{uuid.uuid4()}/{action}",
            headers=superuser_token_headers,
        )
        assert response.status_code == 404
        assert response.json()["detail"] == "Item not found"


def test_archive_restore_item_not_enough_permissions(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    for action in ("archive", "restore"):
        response = client.post(
            f"{settings.API_V1_STR}/items/{item.id}/{action}",
            headers=normal_user_token_headers,
        )
        assert response.status_code == 403
        assert response.json()["detail"] == "Not enough permissions"


def test_transfer_item(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    new_owner = create_random_user(db)
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(new_owner.id)},
    )
    assert response.status_code == 200
    content = response.json()
    assert content["owner_id"] == str(new_owner.id)
    assert content["id"] == str(item.id)


def test_transfer_archived_item_keeps_it_archived(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    new_owner = create_random_user(db)
    client.post(
        f"{settings.API_V1_STR}/items/{item.id}/archive",
        headers=superuser_token_headers,
    )
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(new_owner.id)},
    )
    assert response.status_code == 200
    assert response.json()["owner_id"] == str(new_owner.id)
    assert response.json()["archived_at"] is not None


def test_transfer_item_requires_superuser(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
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
    assert response.json()["detail"] == "Item not found"


def test_transfer_item_to_unknown_user(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
    response = client.post(
        f"{settings.API_V1_STR}/items/{item.id}/transfer",
        headers=superuser_token_headers,
        json={"new_owner_id": str(uuid.uuid4())},
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "User not found"


def test_transfer_item_to_inactive_user(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    item = create_random_item(db)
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
    assert item.owner_id != inactive.id
