import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import col, func, select

from app.api.deps import CurrentUser, SessionDep, get_current_active_superuser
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


def get_item_for_user(session: SessionDep, current_user: User, id: uuid.UUID) -> Item:
    """Load an item the current user may act on (its owner, or a superuser)."""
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
    archived: bool = False,
) -> Any:
    """
    Retrieve items. Archived items are hidden unless `archived=true`, which
    returns only archived items.
    """
    archived_filter = (
        col(Item.archived_at).is_not(None)
        if archived
        else col(Item.archived_at).is_(None)
    )
    count_statement = select(func.count()).select_from(Item).where(archived_filter)
    statement = select(Item).where(archived_filter)
    if not current_user.is_superuser:
        count_statement = count_statement.where(Item.owner_id == current_user.id)
        statement = statement.where(Item.owner_id == current_user.id)

    count = session.exec(count_statement).one()
    items = session.exec(
        statement.order_by(col(Item.created_at).desc()).offset(skip).limit(limit)
    ).all()

    items_public = [ItemPublic.model_validate(item) for item in items]
    return ItemsPublic(data=items_public, count=count)


@router.get("/{id}", response_model=ItemPublic)
def read_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Get item by ID.
    """
    item = session.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if not current_user.is_superuser and (item.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return item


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
    Update an item.
    """
    item = session.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if not current_user.is_superuser and (item.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    update_dict = item_in.model_dump(exclude_unset=True)
    item.sqlmodel_update(update_dict)
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


@router.post("/{id}/archive", response_model=ItemPublic)
def archive_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Archive an item: hide it from the default list without deleting it.
    Archiving an already archived item keeps its original `archived_at`.
    """
    item = get_item_for_user(session, current_user, id)
    if item.archived_at is None:
        item.archived_at = get_datetime_utc()
        session.add(item)
        session.commit()
        session.refresh(item)
    return item


@router.post("/{id}/restore", response_model=ItemPublic)
def restore_item(session: SessionDep, current_user: CurrentUser, id: uuid.UUID) -> Any:
    """
    Restore an archived item back to the default list.
    """
    item = get_item_for_user(session, current_user, id)
    if item.archived_at is not None:
        item.archived_at = None
        session.add(item)
        session.commit()
        session.refresh(item)
    return item


@router.post(
    "/{id}/transfer",
    dependencies=[Depends(get_current_active_superuser)],
    response_model=ItemPublic,
)
def transfer_item(
    *, session: SessionDep, id: uuid.UUID, transfer_in: ItemTransfer
) -> Any:
    """
    Transfer an item to another active user. Superusers only.
    The item keeps its archived state.
    """
    item = session.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    new_owner = session.get(User, transfer_in.owner_id)
    if not new_owner:
        raise HTTPException(status_code=404, detail="Target user not found")
    if not new_owner.is_active:
        raise HTTPException(
            status_code=400, detail="Items can only be transferred to active users"
        )
    if item.owner_id != new_owner.id:
        item.owner_id = new_owner.id
        session.add(item)
        session.commit()
        session.refresh(item)
    return item


@router.delete("/{id}")
def delete_item(
    session: SessionDep, current_user: CurrentUser, id: uuid.UUID
) -> Message:
    """
    Permanently delete an item. Prefer archiving for anything that may be
    needed again.
    """
    item = session.get(Item, id)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if not current_user.is_superuser and (item.owner_id != current_user.id):
        raise HTTPException(status_code=403, detail="Not enough permissions")
    session.delete(item)
    session.commit()
    return Message(message="Item deleted successfully")
