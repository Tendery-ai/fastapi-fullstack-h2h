import uuid

from fastapi.testclient import TestClient
from sqlmodel import Session

from app import crud
from app.core.config import settings
from app.models import Item, ItemCreate
from tests.utils.user import create_random_user
from tests.utils.utils import random_lower_string

ITEMS_URL = f"{settings.API_V1_STR}/items/"


def _item(
    db: Session, title: str, description: str | None, owner_id: uuid.UUID
) -> Item:
    return crud.create_item(
        session=db,
        item_in=ItemCreate(title=title, description=description),
        owner_id=owner_id,
    )


def test_search_matches_title_or_description(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    marker = random_lower_string()
    in_title = _item(db, f"{marker} apple", "first", owner.id)
    in_description = _item(db, "unrelated", f"has {marker} inside", owner.id)
    _item(db, "nothing here", "nothing here", owner.id)
    _item(db, "no description", None, owner.id)

    response = client.get(
        ITEMS_URL, headers=superuser_token_headers, params={"q": marker}
    )

    assert response.status_code == 200
    content = response.json()
    assert content["count"] == 2
    assert {item["id"] for item in content["data"]} == {
        str(in_title.id),
        str(in_description.id),
    }


def test_search_is_case_insensitive(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    marker = random_lower_string()
    title_hit = _item(db, f"Prefix {marker.upper()}", "x", owner.id)
    description_hit = _item(db, "x", f"MiXeD {marker.upper()} case", owner.id)

    response = client.get(
        ITEMS_URL, headers=superuser_token_headers, params={"q": marker.title()}
    )

    assert response.status_code == 200
    content = response.json()
    assert content["count"] == 2
    assert {item["id"] for item in content["data"]} == {
        str(title_hit.id),
        str(description_hit.id),
    }


def test_search_no_match_returns_empty(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        ITEMS_URL,
        headers=superuser_token_headers,
        params={"q": f"no-such-item-{random_lower_string()}"},
    )

    assert response.status_code == 200
    assert response.json() == {"data": [], "count": 0}


def test_search_count_is_total_matches_not_page_size(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    marker = random_lower_string()
    for i in range(3):
        _item(db, f"{marker} {i}", None, owner.id)

    response = client.get(
        ITEMS_URL,
        headers=superuser_token_headers,
        params={"q": marker, "skip": 0, "limit": 2},
    )

    assert response.status_code == 200
    content = response.json()
    assert content["count"] == 3
    assert len(content["data"]) == 2


def test_search_normal_user_only_sees_own_matches(
    client: TestClient, normal_user_token_headers: dict[str, str], db: Session
) -> None:
    me = crud.get_user_by_email(session=db, email=settings.EMAIL_TEST_USER)
    assert me is not None
    other = create_random_user(db)
    marker = random_lower_string()
    mine = _item(db, f"{marker} mine", None, me.id)
    _item(db, f"{marker} secret", f"{marker} secret", other.id)

    response = client.get(
        ITEMS_URL, headers=normal_user_token_headers, params={"q": marker}
    )

    assert response.status_code == 200
    content = response.json()
    assert content["count"] == 1
    assert [item["id"] for item in content["data"]] == [str(mine.id)]


def test_search_treats_like_wildcards_literally(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    owner = create_random_user(db)
    marker = random_lower_string()
    literal = _item(db, f"{marker} 50%_off", None, owner.id)
    _item(db, f"{marker} 50 and more off", None, owner.id)

    for q in (f"{marker} 50%_", "%", "_"):
        response = client.get(
            ITEMS_URL, headers=superuser_token_headers, params={"q": q}
        )
        assert response.status_code == 200
        ids = {item["id"] for item in response.json()["data"]}
        if q.startswith(marker):
            assert ids == {str(literal.id)}
        else:
            # "%" / "_" alone must not match every item
            assert str(literal.id) in ids
            assert response.json()["count"] < _total(client, superuser_token_headers)


def _total(client: TestClient, headers: dict[str, str]) -> int:
    return int(client.get(ITEMS_URL, headers=headers).json()["count"])


def test_blank_search_returns_everything(
    client: TestClient, superuser_token_headers: dict[str, str], db: Session
) -> None:
    _item(db, random_lower_string(), None, create_random_user(db).id)
    total = _total(client, superuser_token_headers)

    for q in ("", "   "):
        response = client.get(
            ITEMS_URL, headers=superuser_token_headers, params={"q": q}
        )
        assert response.status_code == 200
        assert response.json()["count"] == total


def test_search_term_too_long_is_rejected(
    client: TestClient, superuser_token_headers: dict[str, str]
) -> None:
    response = client.get(
        ITEMS_URL, headers=superuser_token_headers, params={"q": "a" * 256}
    )

    assert response.status_code == 422
