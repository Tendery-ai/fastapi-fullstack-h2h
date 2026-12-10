import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.models import ItemCreate, User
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


def _make_item(
    db: Session, owner: User, title: str, description: str | None = None
) -> None:
    assert owner.id is not None
    crud.create_item(
        session=db,
        item_in=ItemCreate(title=title, description=description),
        owner_id=owner.id,
    )


def _search(
    client: TestClient, headers: dict[str, str], q: str | None, **params: object
) -> dict:
    if q is not None:
        params["q"] = q
    response = client.get(
        f"{settings.API_V1_STR}/items/", headers=headers, params=params
    )
    assert response.status_code == 200
    return response.json()


def test_read_items_search_title(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    token = uuid.uuid4().hex
    _make_item(db, owner, f"title-{token}", "unrelated")
    _make_item(db, owner, "other", "unrelated")
    content = _search(client, superuser_token_headers, token)
    assert content["count"] == 1
    assert [i["title"] for i in content["data"]] == [f"title-{token}"]


def test_read_items_search_description(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    token = uuid.uuid4().hex
    _make_item(db, owner, "plain", f"desc {token} end")
    _make_item(db, owner, "no description")  # null description must not break
    content = _search(client, superuser_token_headers, token)
    assert content["count"] == 1
    assert content["data"][0]["title"] == "plain"


def test_read_items_search_case_insensitive_and_trimmed(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    token = uuid.uuid4().hex
    _make_item(db, owner, f"MiXeD-{token}")
    _make_item(db, owner, "x", f"Desc-{token}")
    content = _search(client, superuser_token_headers, f"  {token.upper()}  ")
    assert content["count"] == 2


def test_read_items_search_count_is_filtered_total(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    token = uuid.uuid4().hex
    for i in range(3):
        _make_item(db, owner, f"{token}-{i}")
    _make_item(db, owner, "nomatch")
    page = _search(client, superuser_token_headers, token, skip=0, limit=2)
    assert len(page["data"]) == 2
    assert page["count"] == 3
    # newest first
    assert [i["title"] for i in page["data"]] == [f"{token}-2", f"{token}-1"]
    rest = _search(client, superuser_token_headers, token, skip=2, limit=2)
    assert [i["title"] for i in rest["data"]] == [f"{token}-0"]
    assert rest["count"] == 3


def test_read_items_search_wildcards_are_literal(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    token = uuid.uuid4().hex
    _make_item(db, owner, f"{token}-100%")
    _make_item(db, owner, f"{token}-100x")
    content = _search(client, superuser_token_headers, f"{token}-100%")
    assert content["count"] == 1


def test_read_items_blank_q_is_no_filter(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    _make_item(db, owner, "blank-q-item")
    baseline = _search(client, superuser_token_headers, None)
    for blank in ("", "   "):
        content = _search(client, superuser_token_headers, blank)
        assert content["count"] == baseline["count"]
        assert content["data"] == baseline["data"]


def test_read_items_search_scoped_to_owner(
    client: TestClient,
    superuser_token_headers: dict[str, str],
    normal_user_token_headers: dict[str, str],
    db: Session,
) -> None:
    me = crud.get_user_by_email(session=db, email=settings.EMAIL_TEST_USER)
    assert me is not None
    other = create_random_user(db)
    token = uuid.uuid4().hex
    _make_item(db, me, f"mine-{token}")
    _make_item(db, other, f"theirs-{token}")
    content = _search(client, normal_user_token_headers, token)
    assert content["count"] == 1
    assert [i["title"] for i in content["data"]] == [f"mine-{token}"]
    assert all(i["owner_id"] == str(me.id) for i in content["data"])
    # superuser sees both
    assert _search(client, superuser_token_headers, token)["count"] == 2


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
