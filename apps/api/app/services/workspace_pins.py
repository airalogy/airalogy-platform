"""Personal shortcut mutations shared with the recording draft lifecycle."""

from fastapi import HTTPException
from sqlalchemy import select

from app.models.pinned_item import PinnedItem, PinnedResourceType, draft_pin_id
from app.models.record import Record
from app.models.user import User


async def lock_owner(db, user):
    # Serialize limit, duplicate and ordering checks across tabs/devices.
    await db.execute(select(User.id).where(User.id == user.id).with_for_update())


async def retire_draft_pin(db_session, current_user, protocol_id, key, record_id):
    """Keep a submitted pin in place. Discarding a draft removes only its pin."""
    await lock_owner(db_session, current_user)
    pin = await db_session.scalar(
        select(PinnedItem)
        .where(
            PinnedItem.user_id == current_user.id,
            PinnedItem.resource_type == PinnedResourceType.DRAFT,
            PinnedItem.resource_id == draft_pin_id(current_user.id, protocol_id, key),
        )
        .with_for_update()
    )
    if pin:
        if record_id and not await db_session.scalar(
            select(Record.id).where(
                Record.id == record_id,
                Record.protocol_id == protocol_id,
                Record.deleted_at.is_(None),
                Record.user_id == current_user.id,
            )
        ):
            raise HTTPException(404, "Submitted record unavailable")
        if record_id and not await db_session.scalar(
            select(PinnedItem.id).where(
                PinnedItem.user_id == current_user.id,
                PinnedItem.resource_type == PinnedResourceType.RECORD,
                PinnedItem.resource_id == record_id,
            )
        ):
            pin.resource_type = PinnedResourceType.RECORD
            pin.resource_id = record_id
        else:
            await db_session.delete(pin)
