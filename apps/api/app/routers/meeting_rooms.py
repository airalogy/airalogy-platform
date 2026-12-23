from datetime import datetime, timedelta
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.services.organization_modules import require_module
from app.database import DBSession
from app.models.meeting_room import MeetingRoom, RoomReservation
from app.routers.depends import CurrentUser
from app.services.meeting_rooms import check_scope

router = APIRouter(
    prefix="/meeting-workspace/organizations/{lab_id}/meeting-rooms", tags=["meetings"]
)


class Details(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    address: str = Field(default="", max_length=180)
    capacity: int | None = Field(default=None, ge=1, le=100000)
    active: bool = True


def view(row):
    return {
        "id": row.id,
        "name": row.name,
        "address": row.address,
        "capacity": row.capacity,
        "active": row.active,
    }


def occupied(lab_id, user, start, end, meeting):
    query = (
        select(
            RoomReservation.room_id, RoomReservation.starts_at, RoomReservation.ends_at
        )
        .join(MeetingRoom)
        .where(
            MeetingRoom.lab_id == lab_id,
            RoomReservation.starts_at < end,
            RoomReservation.ends_at > start,
        )
    )
    if meeting:
        query = query.where(
            ~(
                (RoomReservation.meeting_id == meeting)
                & (RoomReservation.owner_id == user.id)
            )
        )
    return query


@router.get("/availability")
async def availability(
    lab_id: UUID,
    start: datetime,
    end: datetime,
    user: CurrentUser,
    db: DBSession,
    meeting: UUID | None = None,
):
    await check_scope(db, user, lab_id)
    if (
        not start.tzinfo
        or not end.tzinfo
        or not timedelta(0) < end - start <= timedelta(days=8)
    ):
        raise HTTPException(422, "Invalid availability interval")
    rooms = {
        row.id: {**view(row), "occupied": []}
        for row in await db.scalars(
            select(MeetingRoom)
            .where(MeetingRoom.lab_id == lab_id, MeetingRoom.active.is_(True))
            .order_by(MeetingRoom.name, MeetingRoom.id)
        )
    }
    # Expose only the intersection with the requested window, never meeting identities.
    for room_id, begins, ends in await db.execute(
        occupied(lab_id, user, start, end, meeting).order_by(RoomReservation.starts_at)
    ):
        if room_id in rooms:
            rooms[room_id]["occupied"].append(
                {"start": max(start, begins), "end": min(end, ends)}
            )
    return list(rooms.values())


@router.get("")
async def list_rooms(
    lab_id: UUID,
    user: CurrentUser,
    db: DBSession,
    start: datetime | None = None,
    end: datetime | None = None,
    meeting: UUID | None = None,
    manage: bool = False,
):
    await check_scope(db, user, lab_id, manage=manage)
    if (start is None) != (end is None) or (
        start and (not start.tzinfo or not end.tzinfo or end <= start)
    ):
        raise HTTPException(422, "Invalid booking interval")
    query = select(MeetingRoom).where(MeetingRoom.lab_id == lab_id)
    if not manage:
        query = query.where(MeetingRoom.active.is_(True))
    busy = set()
    if start:
        overlaps = occupied(lab_id, user, start, end, meeting)
        busy = set(await db.scalars(overlaps))
    return [
        dict(**view(r), busy=r.id in busy)
        for r in await db.scalars(query.order_by(MeetingRoom.name, MeetingRoom.id))
    ]


async def persist(db, row, data):
    for k, v in data.model_dump().items():
        setattr(row, k, v)
    try:
        await db.commit()
    except IntegrityError as exc:
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(
                409, "A meeting room with this name already exists"
            ) from exc
        raise
    return view(row)


@router.post("")
async def create_room(lab_id: UUID, data: Details, user: CurrentUser, db: DBSession):
    await check_scope(db, user, lab_id, manage=True)
    await require_module(db, lab_id, "meetings")
    row = MeetingRoom(lab_id=lab_id)
    db.add(row)
    return await persist(db, row, data)


@router.put("/{room_id}")
async def update_room(
    lab_id: UUID, room_id: UUID, data: Details, user: CurrentUser, db: DBSession
):
    await check_scope(db, user, lab_id, manage=True)
    await require_module(db, lab_id, "meetings")
    row = await db.scalar(
        select(MeetingRoom)
        .where(MeetingRoom.lab_id == lab_id, MeetingRoom.id == room_id)
        .with_for_update()
    )
    if row is None:
        raise HTTPException(404, "Meeting room not found")
    return await persist(db, row, data)
