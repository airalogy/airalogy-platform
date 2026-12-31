"""Participant-only cross-project meetings, confirmed minutes and scoped follow-up."""

from datetime import UTC, date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator
from sqlalchemy import delete, func, select

from app.services.display_names import member_name
from app.services.aimd_body import stored_body
from app.services.organization_modules import enabled_for, require_module
from app.services.meeting_booking import Booking
from app.services.meeting_rooms import check_scope, reserve, scoped_labs
from app.database import DBSession
from app.models.lab import Lab, LabUser
from app.models.meeting_workspace import (
    MeetingFollowUp,
    MeetingFollowUpEvent,
    MeetingFollowUpReader,
    MeetingMinutesShare,
    MeetingSpace,
)
from app.models.project import Project
from app.models.project_guest import OrganizationGuestProfile
from app.models.research import ResearchTask
from app.models.research_log import ResearchLogEntry
from app.models.user import User
from app.routers.depends import CurrentUser, guest_endpoint
from app.services.knowledge import canonical_digest
from app.services.meetings import lock_meeting_key
from app.services.meeting_workspace import (
    add_minutes_edition,
    guest,
    links,
    member,
    restricted_tasks,
    room_view,
    set_links,
    sources,
    unavailable,
)
from app.services.project_people import organization_accounts
from app.services.project_work import project_context
from app.services.project_work_contracts import OPTIONAL_NOTE_STATES, PUBLIC_STATES, WorkCreate, WorkPlan, WorkState, plan_snapshot

router = APIRouter(prefix="/meeting-workspace", tags=["meetings"])


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)



class Room(Strict):
    id: UUID
    lab_id: UUID
    title: str = Field(min_length=1, max_length=512)
    body: Annotated[str, StringConstraints(strip_whitespace=False, max_length=200000)]
    body_format: Literal["md", "aimd"] = "aimd"
    occurred_at: datetime
    project_ids: list[UUID] = Field(default_factory=list, max_length=50)
    participants: list[UUID] = Field(default_factory=list, max_length=200)
    expected_revision: int = Field(ge=0)
    booking: Booking | None = None
    booking_status: Literal["planned", "cancelled", "held"] | None = None

    @model_validator(mode="after")
    def check_booking(self):
        if self.booking:
            self.booking.validate_start(self.occurred_at)
        if bool(self.booking) != bool(self.booking_status):
            raise ValueError("Include the reservation and its status together")
        return self

    @field_validator("occurred_at")
    @classmethod
    def aware(cls, value):
        if value.tzinfo is None:
            raise ValueError("Include a time zone")
        return value


class Share(Strict):
    revision: int = Field(ge=1)
    users: list[UUID] = Field(max_length=200)


class Action(WorkPlan):
    id: UUID
    expected_revision: int = Field(ge=1)
    audience: Literal["personal", "selected", "project"] = "personal"
    project_id: UUID | None = None
    title: str = Field(min_length=1, max_length=255)
    description: str = Field(default="", max_length=10000)
    due: date | None = None
    assignee_id: UUID | None = None
    readers: list[UUID] = Field(default_factory=list, max_length=100)


class State(WorkPlan):
    expected_revision: int = Field(ge=1)
    request_id: UUID | None = None
    state: WorkState | None = None
    note: str = Field(default="", max_length=4000)
    due: date | None = None

    @model_validator(mode="after")
    def validate_change(self):
        if not self.note.strip():
            self.note = ""
        schedule = {"due", "plan_week", "long_term"} & self.model_fields_set
        if schedule and (len(schedule) != 3 or self.state is not None):
            raise ValueError("Supply a complete plan separately from a status change")
        if not self.note and self.state not in OPTIONAL_NOTE_STATES:
            raise ValueError("Add an explanation")
        return self


@router.get("/organizations")
async def organizations(user: CurrentUser, db: DBSession):
    rows = await db.execute(
        scoped_labs(user)
        .where(enabled_for(Lab.id, "meetings"))
        .order_by(Lab.name, Lab.id)
    )
    return rows.mappings().all()


@router.get("/organizations/{lab_id}/options")
async def room_options(
    lab_id: UUID, user: CurrentUser, db: DBSession, project_id: UUID | None = None
):
    await check_scope(db, user, lab_id)
    from app.routers.my_work import readable_projects

    projects = await readable_projects(db, user, "visible", None)
    org_projects = list(
        await db.scalars(
            select(Project.id).where(Project.lab_id == lab_id, Project.id.in_(projects))
        )
    )
    result = [
        dict(id=u.id, name=name, username=u.username)
        for u, name in await db.execute(organization_accounts(lab_id))
    ]
    if project_id:
        if project_id not in org_projects:
            raise unavailable()
        rows = await db.execute(
            select(User, OrganizationGuestProfile.display_name)
            .outerjoin(
                OrganizationGuestProfile,
                (OrganizationGuestProfile.user_id == User.id)
                & (OrganizationGuestProfile.lab_id == lab_id),
            )
            .where(guest(project_id, User.id))
        )
        result.extend(
            dict(id=u.id, name=name or u.name or u.username, username=u.username)
            for u, name in rows
        )
    return dict(people=result, projects=[projects[pid] for pid in org_projects])


@router.put("/rooms/{identity}")
async def save_room(identity: UUID, data: Room, user: CurrentUser, db: DBSession):
    if data.id != identity or not await db.scalar(select(member(data.lab_id, user.id))):
        raise unavailable()
    await check_scope(db, user, data.lab_id)
    await require_module(db, data.lab_id, "meetings")
    # Serialize creation/retries and revisions without locking other meetings.
    await lock_meeting_key(db, identity)
    space = await db.get(MeetingSpace, identity, with_for_update=True)
    content = data.model_dump(mode="json")
    if not data.booking:
        content.pop("booking")
        content.pop("booking_status")
    digest = canonical_digest(content)
    if space:
        if (
            space.owner_id != user.id
            or space.lab_id != data.lab_id
            or space.project_meeting_id
        ):
            raise unavailable()
        if space.digest == digest:
            return await room_view(db, user, identity)
        if space.revision != data.expected_revision:
            raise HTTPException(409, "Meeting changed; review the latest version")
    else:
        if data.expected_revision or await db.get(ResearchLogEntry, identity):
            raise HTTPException(409, "Meeting identity or revision conflict")
        space = MeetingSpace(
            id=identity, lab_id=data.lab_id, owner_id=user.id, revision=0
        )
        db.add(space)
    if (
        data.booking_status == "held"
        and (space.booking_status != "held" or space.occurred_at != data.occurred_at)
        and data.occurred_at > datetime.now(UTC)
    ):
        raise HTTPException(422, "A future booking cannot be marked as held")
    source = data.body_format if "body_format" in data.model_fields_set else space.body_format
    space.title, space.body, space.body_format = data.title, stored_body(data.body, source), "aimd"
    space.occurred_at, space.digest = data.occurred_at, digest
    from app.services.feishu_meeting import validate_choice
    await validate_choice(db, identity, space.lab_id, user, space.booking, data.booking, space.booking_status, data.booking_status)
    if data.booking:
        await db.flush()
        space.booking = await reserve(db, identity, data.lab_id, user, data.booking, data.occurred_at, data.booking_status, previous=space.booking)
        space.booking_status = data.booking_status
    elif space.booking:
        raise HTTPException(409, "Reload the reservation before editing")
    space.revision += 1
    await db.flush()
    await set_links(db, space, user, data.project_ids, data.participants)
    add_minutes_edition(db, space)
    await db.commit()
    from app.routers.feishu_meetings import sync_saved_booking

    await sync_saved_booking(identity, data.booking, user, db)
    return await room_view(db, user, identity)


@router.get("/rooms/{identity}")
async def get_room(identity: UUID, user: CurrentUser, db: DBSession):
    return await room_view(db, user, identity)


@router.put("/rooms/{identity}/share")
async def share_minutes(identity: UUID, data: Share, user: CurrentUser, db: DBSession):
    space = await sources(db, user, identity, write=True)
    if space.project_meeting_id or space.revision != data.revision:
        raise HTTPException(
            409, "Check the current organization minutes before sharing"
        )
    users = set(data.users)
    valid = set(
        await db.scalars(
            select(LabUser.user_id).where(
                LabUser.lab_id == space.lab_id, LabUser.user_id.in_(users)
            )
        )
    )
    if users != valid:
        raise HTTPException(422, "Choose current organization members")
    await db.execute(
        delete(MeetingMinutesShare).where(MeetingMinutesShare.meeting_id == identity)
    )
    db.add_all(
        [
            MeetingMinutesShare(
                meeting_id=identity, user_id=uid, revision=data.revision
            )
            for uid in users
        ]
    )
    await db.commit()
    return {"shared": len(users)}


def task_view(task):
    return {
        key: getattr(task, key)
        for key in (
            "id",
            "title",
            "description",
            "due",
            "plan_week",
            "long_term",
            "assignee_id",
            "state",
            "audience",
            "revision",
        )
    }


@router.post("/rooms/{identity}/actions")
async def add_action(identity: UUID, data: Action, user: CurrentUser, db: DBSession):
    space = await sources(db, user, identity, write=True)
    await lock_meeting_key(db, data.id, "meeting-action")
    digest = canonical_digest(data.model_dump(mode="json"))
    previous = await db.get(MeetingFollowUp, data.id)
    if previous:
        if (
            previous.meeting_id != identity
            or previous.owner_id != user.id
            or previous.digest != digest
        ):
            raise HTTPException(409, "Task identity is already in use")
        return {"id": previous.id}
    revision = (
        (await db.get(ResearchLogEntry, identity)).revision
        if space.project_meeting_id
        else space.revision
    )
    if revision != data.expected_revision:
        raise HTTPException(409, "Review the current minutes")
    if data.project_id:
        if data.project_id not in await links(db, space):
            raise HTTPException(422, "Choose a linked project")
        await project_context(db, user, data.project_id)
    assignee = data.assignee_id
    if data.audience == "personal":
        if (assignee and assignee != user.id) or data.readers:
            raise HTTPException(422, "A personal task is visible only to its creator")
        assignee = user.id
    readers = set(data.readers)
    if data.audience == "project":
        if not data.project_id or readers:
            raise HTTPException(422, "Choose the project audience")
        from app.routers.project_work import create_work_impl

        await project_context(db, user, data.project_id, write=True, lock=True)
        await require_module(db, space.lab_id, "work")
        # Prevent adopting a pre-existing task with a coincidentally identical create digest.
        if await db.get(ResearchTask, data.id):
            raise HTTPException(409, "Task identity is already in use")
        await create_work_impl(
            WorkCreate(
                id=data.id,
                project_id=data.project_id,
                title=data.title,
                goal=data.description,
                assignee_user_id=assignee,
                planned_end=data.due,
                plan_week=data.plan_week,
                long_term=data.long_term,
            ),
            user,
            db,
        )
    else:
        for uid in readers | ({assignee} if assignee else set()):
            eligible = member(space.lab_id, uid)
            if data.project_id:
                eligible = eligible | guest(data.project_id, uid)
            if not await db.scalar(select(eligible)):
                raise HTTPException(
                    422,
                    "Recipient needs organization membership or an active project invitation",
                )
    project_wide = data.audience == "project"
    task = MeetingFollowUp(
        id=data.id,
        meeting_id=identity,
        source_revision=revision,
        owner_id=user.id,
        project_id=data.project_id,
        project_work_id=data.id if project_wide else None,
        assignee_id=assignee,
        title="" if project_wide else data.title,
        description="" if project_wide else data.description,
        due=None if project_wide else data.due,
        plan_week=None if project_wide else data.plan_week,
        long_term=False if project_wide else data.long_term,
        state="pending",
        audience=data.audience,
        revision=1,
        digest=digest,
    )
    db.add(task)
    await db.flush()
    db.add_all([MeetingFollowUpReader(task_id=data.id, user_id=uid) for uid in readers])
    await db.commit()
    return {"id": task.id}


async def display_assignees(db, items):
    ids = {item["id"] for item in items if item["assignee_id"] and not item.get("assignee_name")}
    if ids:
        # A single person may have different names in two meetings in this list.
        names = dict((await db.execute(
            select(MeetingFollowUp.id, member_name(MeetingSpace.lab_id))
            .join(MeetingSpace, MeetingSpace.id == MeetingFollowUp.meeting_id)
            .join(User, User.id == MeetingFollowUp.assignee_id)
            .where(MeetingFollowUp.id.in_(ids))
        )).all())
        for item in items:
            if item["id"] in names:
                item["assignee_name"] = names[item["id"]]
    return items


@router.get("/rooms/{identity}/actions")
async def list_actions(identity: UUID, user: CurrentUser, db: DBSession):
    await sources(db, user, identity)
    rows = await db.scalars(
        restricted_tasks(user.id)
        .where(MeetingFollowUp.meeting_id == identity)
        .order_by(MeetingFollowUp.id)
    )
    result = [task_view(row) for row in rows]
    from app.models.project_work import ProjectWork
    from app.routers.my_work import readable_projects
    from app.services.project_people import show_current_owners

    projects = await readable_projects(db, user, "visible", None)
    shared = await db.execute(
        select(ResearchTask, ProjectWork)
        .join(ProjectWork, ProjectWork.task_id == ResearchTask.id)
        .join(MeetingFollowUp, MeetingFollowUp.project_work_id == ResearchTask.id)
        .where(
            MeetingFollowUp.meeting_id == identity,
            ResearchTask.project_id.in_(projects),
            ResearchTask.archived_at.is_(None),
        )
    )
    for task, detail in shared:
        result.append(
            dict(
                id=task.id,
                title=task.title,
                state=PUBLIC_STATES.get(task.status, task.status),
                audience="project",
                work_number=task.work_number,
                project_id=task.project_id,
                assignee_person_id=detail.assignee_person_id,
                assignee_id=detail.assignee_user_id,
                due=detail.planned_end,
                plan_week=detail.plan_week,
                long_term=detail.long_term,
                href=f"{projects[task.project_id]['path']}/work?item={task.id}",
            )
        )
    await show_current_owners(db, result)
    for row in result:
        if row.get("assignee_user_id"):
            row["assignee_id"] = UUID(row.pop("assignee_user_id"))
    return await display_assignees(db, result)


@router.get("/tasks")
@guest_endpoint
async def assigned_tasks(user: CurrentUser, db: DBSession):
    rows = await db.scalars(
        restricted_tasks(user.id).order_by(
            MeetingFollowUp.due.asc().nulls_last(), MeetingFollowUp.id
        )
    )
    return await display_assignees(db, [
        {**task_view(row), "can_update": user.id in {row.owner_id, row.assignee_id}}
        for row in rows
    ])


@router.get("/tasks/{identity}")
@guest_endpoint
async def one_task(identity: UUID, user: CurrentUser, db: DBSession):
    row = await db.scalar(
        restricted_tasks(user.id).where(MeetingFollowUp.id == identity)
    )
    if not row:
        raise unavailable()
    item = {**task_view(row), "can_update": user.id in {row.owner_id, row.assignee_id}}
    await display_assignees(db, [item])
    if row.state == "on_hold":
        event = MeetingFollowUpEvent
        item["resume_state"] = await db.scalar(
            select(event.payload["previous_state"].as_string())
            .where(event.task_id == row.id, event.payload["state_changed"].as_boolean().is_(True))
            .order_by(event.revision.desc()).limit(1)
        )
    return item


@router.get("/tasks/{identity}/activity")
@guest_endpoint
async def task_activity(identity: UUID, user: CurrentUser, db: DBSession, page: int = Query(1, ge=1)):
    task = await db.scalar(restricted_tasks(user.id).where(MeetingFollowUp.id == identity))
    if not task:
        raise unavailable()
    event = MeetingFollowUpEvent
    rows = await db.execute(
        select(event, member_name(MeetingSpace.lab_id), User.username)
        .select_from(event)
        .join(MeetingSpace, MeetingSpace.id == task.meeting_id)
        .join(User, User.id == event.actor_id)
        .where(event.task_id == task.id)
        .order_by(event.revision.desc()).offset((page - 1) * 30).limit(30)
    )
    return {
        "total": await db.scalar(select(func.count()).select_from(event).where(event.task_id == task.id)),
        "events": [
            dict(id=str(e.revision), actor=name or username, created_at=e.created_at,
                 kind=e.payload["kind"], payload=e.payload)
            for e, name, username in rows
        ],
    }


@router.patch("/tasks/{identity}")
@guest_endpoint
async def change_state(identity: UUID, data: State, user: CurrentUser, db: DBSession):
    row = await db.scalar(
        restricted_tasks(user.id)
        .where(MeetingFollowUp.id == identity)
        .with_for_update(of=MeetingFollowUp)
    )
    if not row or user.id not in {row.owner_id, row.assignee_id}:
        raise unavailable()
    space = await db.get(MeetingSpace, row.meeting_id)
    await require_module(db, space.lab_id, "meetings")
    digest = canonical_digest({
        "operation": "schedule" if "due" in data.model_fields_set else "feedback",
        **data.model_dump(mode="json"),
    })
    if data.request_id:
        previous = await db.scalar(select(MeetingFollowUpEvent).where(
            MeetingFollowUpEvent.task_id == identity,
            MeetingFollowUpEvent.request_id == data.request_id,
        ))
        if previous:
            if previous.digest != digest or previous.actor_id != user.id:
                raise HTTPException(409, "Request already used")
            return task_view(row)
    if row.revision != data.expected_revision:
        raise HTTPException(409, "Task changed")
    previous_state = row.state
    previous_plan = None
    if "due" in data.model_fields_set:
        if row.state in ("done", "cancelled"):
            raise HTTPException(422, "Reopen the task before scheduling")
        previous_plan = plan_snapshot(row.plan_week, row.long_term, row.due)
        row.due, row.plan_week, row.long_term = data.due, data.plan_week, data.long_term
    elif data.state:
        row.state = data.state
    row.revision += 1
    db.add(MeetingFollowUpEvent(
        task_id=row.id, actor_id=user.id, created_at=datetime.now(UTC),
        revision=row.revision, request_id=data.request_id, digest=digest,
        payload=dict(
            kind="updated" if data.state or "due" in data.model_fields_set else "comment",
            body=data.note, state_changed=previous_state != row.state,
            schedule_changed="due" in data.model_fields_set,
            state=row.state, previous_state=previous_state,
            previous_plan=previous_plan,
            **plan_snapshot(row.plan_week, row.long_term, row.due),
        ),
    ))
    await db.commit()
    return task_view(row)
