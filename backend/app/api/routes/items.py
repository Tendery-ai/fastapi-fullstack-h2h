import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from sqlmodel import col, func, select

from app.api.deps import CurrentUser, SessionDep
from app.models import (
    Item,
    ItemCreate,
    ItemPublic,
    ItemsPublic,
    ItemTransfer,
    ItemUpdate,
    Message,
    User,
    get_datetime_utc,
)

router = APIRouter(prefix="/items", tags=["items"])


def get_item_or_error(session: SessionDep, current_user: User, id: uuid.UUID) -> Item:
    """
    Get an item the current user may access (owner or superuser), or raise 404/403.
    """
    item = session.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if not current_user.is_superuser and (item.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return item


@router.get("/", response_model=ItemsPublic)
def read_items(
    session: SessionDep,
    current_user: CurrentUser,
    skip: int = 0,
    limit: int = 100,
    include_archived: bool = False,
) -> Any:
    """
    Retrieve items. Archived items are hidden unless include_archived is true.
    """

    filters = []
    if not current_user.is_superuser:
        filters.append(col(Item.owner_id) == current_user.id)
    if not include_archived:
        filters.append(col(Item.is_archived).is_(False))

    count_statement = select(func.count()).select_from(Item).where(*filters)
    count = session.exec(count_statement).one()
    statement = (
        select(Item)
        .where(*filters)
        .order_by(col(Item.created_at).desc())
        .offset(skip)
        .limit(limit)
    )
    items = session.exec(statement).all()

    items_public = [ItemPublic.model_validate(item) for item in items]
    return ItemsPublic(data=items_public, count=count)


@router.get("/{id}", response_model=ItemPublic)
def read_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Get item by ID.
    """
    return get_item_or_error(session, current_user, id)


@router.post("/", response_model=ItemPublic)
def create_item(
    *, session: SessionDep, current_user: CurrentUser, item_in: ItemCreate
) -> Any:
    """
    Create new item.
    """
    item = Item.model_validate(item_in, update={"owner_id": current_user.id})
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.put("/{id}", response_model=ItemPublic)
def update_item(
    *,
    session: SessionDep,
    current_user: CurrentUser,
    id: uuid.UUID,
    item_in: ItemUpdate,
) -> Any:
    """
    Update an item. Archived items cannot be updated.
    """
    item = get_item_or_error(session, current_user, id)
    if item.is_archived:
        raise HTTPException(status_code=400, detail="Archived items cannot be updated")
    update_dict = item_in.model_dump(exclude_unset=True)
    item.sqlmodel_update(update_dict)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.delete("/{id}")
def delete_item(
    session: SessionDep, current_user: CurrentUser, id: uuid.UUID
) -> Message:
    """
    Delete an item permanently.
    """
    item = get_item_or_error(session, current_user, id)
    session.delete(item)
    session.commit()
    return Message(message="Item deleted successfully")


@router.post("/{id}/archive", response_model=ItemPublic)
def archive_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Archive an item (soft delete). Archiving an archived item is a no-op.
    """
    item = get_item_or_error(session, current_user, id)
    if not item.is_archived:
        item.is_archived = True
        item.archived_at = get_datetime_utc()
        session.add(item)
        session.commit()
        session.refresh(item)
    return item


@router.post("/{id}/restore", response_model=ItemPublic)
def restore_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Restore an archived item. Restoring a non-archived item is a no-op.
    """
    item = get_item_or_error(session, current_user, id)
    if item.is_archived:
        item.is_archived = False
        item.archived_at = None
        session.add(item)
        session.commit()
        session.refresh(item)
    return item


@router.post("/{id}/transfer", response_model=ItemPublic)
def transfer_item(
    session: SessionDep,
    current_user: CurrentUser,
    id: uuid.UUID,
    transfer_in: ItemTransfer,
) -> Any:
    """
    Transfer an item to another active user. Superuser only.
    """
    if not current_user.is_superuser:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    item = session.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    new_owner = session.get(User, transfer_in.new_owner_id)
    if not new_owner:
        raise HTTPException(status_code=404, detail="User not found")
    if not new_owner.is_active:
        raise HTTPException(status_code=400, detail="Target user is inactive")
    item.owner_id = new_owner.id
    session.add(item)
    session.commit()
    session.refresh(item)
    return item
