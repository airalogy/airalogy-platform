"""Shared room occupancy for project and organization bookings."""

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import config
from app.models.lab import Lab, LabRole, LabUser
from app.models.meeting_room import MeetingRoom, RoomReservation


def scoped_labs(user):
    query = (
        select(Lab.id, Lab.name)
        .join(LabUser, LabUser.lab_id == Lab.id)
        .where(LabUser.user_id == user.id)
    )
    if config.is_single_organization:
        query = query.where(Lab.uid == config.SINGLE_LAB_UID)
    return query


async def check_scope(db, user, lab_id, *, manage=False):
    query = scoped_labs(user).where(Lab.id == lab_id)
    if manage:
        query = query.where(LabUser.role.in_([LabRole.OWNER, LabRole.MANAGER]))
    if not await db.scalar(query):
        raise HTTPException(403, "Organization access required")


async def reserve(
    db, identity, lab_id, user, booking, start, status, *, project=False, previous=None
):
    content = booking.model_dump(mode="json") if booking else None
    if not (booking and booking.room_id) and not (previous or {}).get("room_id"):
        return content
    old = await db.get(RoomReservation, identity)
    if status == "cancelled" or not (booking and booking.room_id):
        if old:
            await db.delete(old)
        if content and content.get("room_id"):
            if content["room_id"] != (previous or {}).get("room_id"):
                raise HTTPException(422, "Cannot assign a room to a cancelled meeting")
            content["location"] = previous["location"]
        return content
    await check_scope(db, user, lab_id)
    room = await db.scalar(
        select(MeetingRoom)
        .where(MeetingRoom.id == booking.room_id, MeetingRoom.lab_id == lab_id)
        .with_for_update()
    )
    same = old and old.room_id == booking.room_id
    unchanged = same and old.starts_at == start and old.ends_at == booking.ends_at
    if not room or (not room.active and not unchanged):
        raise HTTPException(409, "Meeting room is unavailable")
    content["location"] = (
        previous["location"]
        if same and previous
        else " · ".join(filter(None, [room.name, room.address]))
    )
    if unchanged:
        return content
    if old is None:
        old = RoomReservation(
            meeting_id=identity,
            project_meeting_id=identity if project else None,
            space_id=None if project else identity,
            owner_id=user.id,
        )
        db.add(old)
    old.room_id, old.starts_at, old.ends_at = room.id, start, booking.ends_at
    try:
        await db.flush()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23P01":
            raise HTTPException(
                409, "Meeting room is already booked for this time"
            ) from exc
        raise
    return content
