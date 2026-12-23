"""Member activity projections shared by the calendar, drill-down and Aira."""

from dataclasses import dataclass
from datetime import date
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import (
    JSON,
    Date,
    String,
    case,
    cast,
    func,
    literal,
    null,
    or_,
    select,
    union,
    union_all,
    tuple_,
)

from sqlalchemy.orm import aliased

from app.config import config
from app.models.activity_time import activity_instant
from app.models.lab import Lab, LabRole, LabUser
from app.models.meeting import Meeting, MeetingParticipant
from app.models.meeting_workspace import (
    MeetingSpace,
    MeetingSpacePerson,
    MeetingSpaceProject,
)
from app.models.project import Project
from app.models.project_person import ProjectPerson
from app.models.project_work import ProjectWork
from app.models.protocol import Protocol
from app.models.record import Record
from app.models.research import ResearchEvent, ResearchTask
from app.models.research_log import ResearchLogEntry
from app.models.user import User
from app.routers.labs import require_configured_single_lab, require_lab_membership
from app.services.browser_paths import project_browser_path
from app.services.document_browse import date_bounds
from app.services.meeting_workspace import participant
from app.services.project_work import previous_work_state, work_activity_condition
from app.services.meetings import meeting_day, meeting_read_condition
from app.services.project_people import organization_accounts
from app.services.unit_scope import project_unit_filter
from app.services.record_analyses import analysis_scope
from app.services.research_runtime import has_research_capability


class ReviewScope(BaseModel):
    lab_id: UUID
    project_id: UUID | None = None
    unit_id: int | None = Field(default=None, ge=0)
    include_descendants: bool = True


class ReviewWindow(ReviewScope):
    date_from: date
    date_to: date
    time_zone: str
    # None selects everyone available to this viewer; [] explicitly selects nobody.
    members: list[UUID] | None = None

    @model_validator(mode="after")
    def check_dates(self):
        date_bounds(self.date_from, self.date_to, self.time_zone)
        return self


class DetailRequest(ReviewWindow):
    offset: int = Field(default=0, ge=0)


@dataclass
class Context:
    lab: Lab
    projects: dict
    members: dict
    manager: bool


async def organizations(db, user):
    query = (
        select(Lab)
        .join(LabUser)
        .where(LabUser.user_id == user.id)
        .order_by(Lab.name, Lab.id)
    )
    if config.is_single_lab:
        query = query.where(Lab.uid == config.SINGLE_LAB_UID)
    return [
        {"id": row.id, "name": row.name, "uid": row.uid}
        for row in await db.scalars(query)
    ]


async def context(db, user, scope):
    membership = await require_lab_membership(db, scope.lab_id, user.id)
    lab = require_configured_single_lab(await db.get(Lab, scope.lab_id))
    query = (
        select(Project)
        .where(Project.lab_id == lab.id, Project.deleted_at.is_(None))
        .order_by(Project.name, Project.id)
    )
    if scope.unit_id is not None:
        query = query.where(await project_unit_filter(
            db, lab.id, user.id, scope.unit_id, scope.include_descendants
        ))
    if scope.project_id:
        query = query.where(Project.id == scope.project_id)
    projects = {}
    for project in await db.scalars(query):
        if await has_research_capability(
            db, user=user, project=project, capability="research.read"
        ):
            projects[project.id] = project
    manager = membership.role in {LabRole.OWNER, LabRole.MANAGER}
    if scope.project_id:
        if scope.project_id not in projects:
            raise HTTPException(404, "Project unavailable")
        manager = manager or await has_research_capability(
            db,
            user=user,
            project=projects[scope.project_id],
            capability="project.manage",
        )
    accounts = organization_accounts(lab.id)
    if isinstance(scope, ReviewWindow) and scope.members is not None:
        accounts = accounts.where(User.id.in_(scope.members))
    if not manager:
        accounts = accounts.where(User.id == user.id)
    members = {}
    for account, name in await db.execute(accounts):
        if (
            scope.project_id
            and account.id != user.id
            and not await has_research_capability(
                db,
                user=account,
                project=projects[scope.project_id],
                capability="research.read",
            )
        ):
            continue
        members[account.id] = {
            "id": account.id,
            "name": name,
            "username": account.username,
        }
    return Context(lab, projects, members, manager)


async def event_query(db, ctx, viewer, window):
    ids = list(ctx.members) if window.members is None else window.members
    if any(member not in ctx.members for member in ids):
        raise HTTPException(403, "Member unavailable")

    def local_day(instant, zone=window.time_zone):
        return cast(func.timezone(zone, instant), Date)

    # The same columns and joins drive counts and evidence. No client-supplied evidence.
    def event(kind, identity, person, day, project, title, path, relation, excerpt, *, work_event=None):
        return select(
            literal(kind).label("kind"),
            cast(identity, String).label("identity"),
            person.label("member_id"),
            day.label("day"),
            project.label("project_id"),
            title.label("title"),
            path.label("path"),
            relation.label("relation"),
            excerpt.label("excerpt"),
            (work_event.kind if work_event is not None else cast(null(), String)).label("work_event"),
            (work_event.payload["snapshot"]["state"].as_string() if work_event is not None else cast(null(), String)).label("state"),
            (previous_work_state(work_event) if work_event is not None else cast(null(), String)).label("previous_state"),
        )

    start, end = date_bounds(window.date_from, window.date_to, window.time_zone)
    candidates = (
        select(Protocol.id)
        .join(Record, Record.protocol_id == Protocol.id)
        .where(
            Protocol.project_id.in_(ctx.projects),
            Protocol.deleted_at.is_(None),
            Record.deleted_at.is_(None),
            Record.user_id.in_(ids),
            activity_instant(Record) >= start,
            activity_instant(Record) < end,
        )
        .distinct()
    )
    shared, own = [], []
    for protocol_id in await db.scalars(candidates):
        try:
            _, _, own_only = await analysis_scope(db, protocol_id, viewer)
        except HTTPException as exc:
            if exc.status_code in {403, 404}:
                continue
            raise
        (own if own_only else shared).append(protocol_id)

    record = (
        event(
            "record",
            func.concat(Record.id, ":", Record.version),
            Record.user_id,
            local_day(activity_instant(Record)),
            Project.id,
            func.concat(Protocol.name, " #", Record.number, " v", Record.version),
            func.concat(
                "/protocols/",
                Protocol.uid,
                "/v",
                Record.protocol_version,
                "/record/",
                Record.id,
                "/v",
                Record.version,
            ),
            literal("record_author"),
            func.coalesce(func.nullif(Record.report, ""), cast(Record.data, String)),
        )
        .select_from(Record)
        .join(Protocol, Protocol.id == Record.protocol_id)
        .join(Project, Project.id == Protocol.project_id)
        .where(
            Project.id.in_(ctx.projects),
            Record.deleted_at.is_(None),
            Protocol.deleted_at.is_(None),
            or_(
                Record.protocol_id.in_(shared),
                (Record.protocol_id.in_(own)) & (Record.user_id == viewer.id),
            ),
        )
    )
    entry = ResearchLogEntry
    p = MeetingParticipant
    # Attendance explicitly marked "attended". A recorder is credited separately if absent from the roster.
    attendees = (
        select(
            p.meeting_id.label("id"),
            func.coalesce(p.user_id, ProjectPerson.user_id).label("person"),
        )
        .outerjoin(ProjectPerson, ProjectPerson.id == p.person_id)
        .where(p.attendance == "attended")
        .distinct()
        .subquery()
    )
    meeting_people = union_all(
        select(attendees.c.id, attendees.c.person, literal("attended").label("role")),
        select(entry.id, entry.created_by_user_id, literal("meeting_author")).where(
            ~select(attendees.c.id)
            .where(
                attendees.c.id == entry.id,
                attendees.c.person == entry.created_by_user_id,
            )
            .exists()
        ),
    ).subquery()
    meetings = (
        event(
            "meeting",
            entry.id,
            meeting_people.c.person,
            meeting_day(window.time_zone),
            entry.project_id,
            entry.title,
            func.concat("/meetings?meeting=", entry.id),
            meeting_people.c.role,
            entry.body,
        )
        .select_from(entry)
        .join(Meeting, Meeting.document_id == entry.id)
        .join(meeting_people, meeting_people.c.id == entry.id)
        .where(
            entry.project_id.in_(ctx.projects),
            entry.archived_at.is_(None),
            Meeting.status == "held",
            meeting_read_condition(viewer.id),
        )
    )

    e = ResearchEvent
    snap = e.payload["snapshot"]
    # Assignment at the event, rather than today's owner retroactively inheriting past activity.
    previous = aliased(ResearchEvent)
    last_assignment = (
        select(previous.payload["snapshot"])
        .where(
            previous.task_id == e.task_id,
            previous.kind.in_(("work.created", "work.updated")),
            tuple_(previous.created_at, previous.id) <= tuple_(e.created_at, e.id),
        )
        .order_by(previous.created_at.desc(), previous.id.desc())
        .limit(1)
        .correlate(e)
        .scalar_subquery()
    )
    assignment = func.coalesce(snap, last_assignment, type_=JSON)
    assignee = assignment["assignee_user_id"].as_string()
    assignee_person = assignment["assignee_person_id"].as_string()
    who = func.coalesce(assignee, cast(ProjectPerson.user_id, String))
    work_rows = select(
        e.id.label("id"),
        e.actor_user_id.label("person"),
        literal("work_author").label("role"),
    ).where(e.actor_user_id.is_not(None))
    assigned = (
        select(e.id, User.id, literal("work_assignee"))
        .select_from(e)
        .outerjoin(ProjectPerson, cast(ProjectPerson.id, String) == assignee_person)
        .join(User, cast(User.id, String) == who)
        .where(e.actor_user_id.is_distinct_from(User.id))
    )
    work_people = union_all(work_rows, assigned).subquery()
    work = (
        event(
            "work",
            e.id,
            work_people.c.person,
            local_day(e.created_at),
            ResearchTask.project_id,
            func.coalesce(snap["title"].as_string(), ResearchTask.title),
            func.concat("/work?item=", ResearchTask.id),
            work_people.c.role,
            func.concat_ws(
                " · ",
                e.kind,
                snap["state"].as_string(),
                literal("blocker: ") + func.nullif(snap["blocker"].as_string(), ""),
                literal("next_step: ") + func.nullif(snap["next_step"].as_string(), ""),
                e.payload["body"].as_string(),
                e.payload["reason"].as_string(),
            ),
            work_event=e,
        )
        .select_from(e)
        .join(ResearchTask, ResearchTask.id == e.task_id)
        .join(ProjectWork, ProjectWork.task_id == e.task_id)
        .join(work_people, work_people.c.id == e.id)
        .where(
            ResearchTask.project_id.in_(ctx.projects),
            ResearchTask.archived_at.is_(None),
            work_activity_condition(e),
        )
    )

    space = MeetingSpace
    room_people = union(
        select(space.id.label("id"), space.owner_id.label("person")),
        select(MeetingSpacePerson.meeting_id, MeetingSpacePerson.user_id),
    ).subquery()
    rooms = (
        event(
            "organization_meeting",
            space.id,
            room_people.c.person,
            local_day(space.occurred_at),
            cast(null(), Project.id.type),
            space.title,
            func.concat("/my-work?room=", space.id),
            case(
                (space.owner_id == room_people.c.person, "meeting_organizer"),
                else_="listed_participant",
            ),
            space.body,
        )
        .select_from(space)
        .join(room_people, room_people.c.id == space.id)
        .where(
            space.lab_id == ctx.lab.id,
            space.project_meeting_id.is_(None),
            space.occurred_at <= func.now(),
            space.booking_status.is_(None) | (space.booking_status == "held"),
            or_(space.owner_id == viewer.id, participant(space.id, viewer.id)),
        )
    )
    if window.project_id or window.unit_id is not None:
        rooms = rooms.where(
            space.id.in_(
                select(MeetingSpaceProject.meeting_id).where(
                    MeetingSpaceProject.project_id.in_(ctx.projects)
                )
            )
        )
    events = union_all(record, meetings, work, rooms).subquery()
    return (
        select(events)
        .where(
            events.c.member_id.in_(ids),
            events.c.day.between(window.date_from, window.date_to),
        )
        .subquery()
    )


async def heatmap(db, user, window, ctx):
    events = await event_query(db, ctx, user, window)
    rows = await db.execute(
        select(events.c.member_id, events.c.day, func.count().label("count")).group_by(
            events.c.member_id, events.c.day
        )
    )
    return [dict(row) for row in rows.mappings()]


async def evidence(db, user, window, ctx, limit, offset=0, *, include_text=False, project_kinds=None):
    events = await event_query(db, ctx, user, window)
    columns = [c for c in events.c if include_text or c.key != "excerpt"]
    if project_kinds is not None:
        # External clients get project events only. Never select raw Record values.
        columns = [c for c in columns if c.key != "excerpt"]
        columns.append(case(
            (events.c.kind.in_(("work", "meeting")), func.left(events.c.excerpt, 2000)),
            else_=None,
        ).label("excerpt"))
    query = select(*columns)
    if project_kinds is not None:
        query = query.where(events.c.project_id.in_(ctx.projects), events.c.kind.in_(project_kinds))
    rows = await db.execute(
        query
        .order_by(
            events.c.day.desc(), events.c.kind, events.c.identity, events.c.member_id
        )
        .offset(offset)
        .limit(limit)
    )
    items = []
    for row in rows.mappings():
        project = ctx.projects.get(row.project_id)
        prefix = project_browser_path(ctx.lab.uid, project.uid) if project else ""
        items.append(
            {
                **row,
                "project": project.name if project else ctx.lab.name,
                "member": ctx.members[row.member_id]["name"],
                "href": prefix + row.path,
            }
        )
    return items
