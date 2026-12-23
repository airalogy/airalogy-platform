"""Owner-only personal calendar. Floating all-day dates are encoded as UTC midnight."""

from datetime import UTC, datetime, time, timedelta
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, or_, select

from app.database import DBSession
from app.models.personal_event import PersonalEvent
from app.routers.depends import CurrentUser
from app.services.document_browse import date_bounds

router = APIRouter(prefix="/my-work/calendar/personal", tags=["personal workspace"])


class EventInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: str = Field(min_length=1, max_length=255)
    note: str = Field(default="", max_length=4000)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    all_day: bool = False

    @model_validator(mode="after")
    def check_interval(self):
        if self.ends_at <= self.starts_at:
            raise ValueError("End must follow start")
        if self.all_day and any(
            stamp.astimezone(UTC).time() != time.min for stamp in (self.starts_at, self.ends_at)
        ):
            raise ValueError("All-day entries require UTC date boundaries")
        return self


class EventChange(EventInput):
    expected_revision: int = Field(ge=1)


def event_view(event):
    return {
        "id": event.id, "title": event.title, "note": event.note,
        "starts_at": event.starts_at.astimezone(UTC), "ends_at": event.ends_at.astimezone(UTC),
        "all_day": event.all_day, "revision": event.revision,
    }


async def personal_rows(db, user_id, first, last, zone, offset, limit):
    start, end = date_bounds(first, last, zone)
    day_start = datetime.combine(first, time.min, UTC)
    day_end = datetime.combine(last + timedelta(days=1), time.min, UTC)
    event = PersonalEvent
    rows = await db.scalars(
        select(event)
        .where(
            event.owner_id == user_id,
            or_(
                and_(event.all_day, event.starts_at < day_end, event.ends_at > day_start),
                and_(~event.all_day, event.starts_at < end, event.ends_at > start),
            ),
        )
        .order_by(event.starts_at, event.id).offset(offset).limit(limit)
    )
    return [event_view(row) for row in rows]


async def owned(db, user, identity, revision):
    entry = await db.scalar(select(PersonalEvent).where(
        PersonalEvent.id == identity, PersonalEvent.owner_id == user.id
    ).with_for_update())
    if entry is None:
        raise HTTPException(404, "Event unavailable")
    if revision != entry.revision:
        raise HTTPException(409, "Event changed. Reload before saving.")
    return entry


@router.post("")
async def create_event(data: EventInput, user: CurrentUser, db: DBSession):
    entry = PersonalEvent(owner_id=user.id, **data.model_dump())
    db.add(entry)
    await db.flush()
    result = event_view(entry)
    await db.commit()
    return result


@router.put("/{identity}")
async def update_event(identity: UUID, data: EventChange, user: CurrentUser, db: DBSession):
    entry = await owned(db, user, identity, data.expected_revision)
    for key, value in data.model_dump(exclude={"expected_revision"}).items():
        setattr(entry, key, value)
    entry.revision += 1
    result = event_view(entry)
    await db.commit()
    return result


@router.delete("/{identity}")
async def delete_event(identity: UUID, user: CurrentUser, db: DBSession, expected_revision: int = Query(ge=1)):
    entry = await owned(db, user, identity, expected_revision)
    await db.delete(entry)
    await db.commit()
    return {"id": identity}
