"""Personal cross-project meeting agenda and work queue, derived from the original rows."""

from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import Boolean, Date, DateTime, Integer, case, cast, func, literal, or_, select, union_all

from app.services.display_names import member_name
from app.database import DBSession
from app.models.group import GroupProject
from app.models.lab import Lab, LabUser
from app.services.project_people import organization_display_name
from app.models.meeting import Meeting, MeetingWorkLink
from app.models.meeting_workspace import (
    MeetingFollowUp,
    MeetingMinutesEdition,
    MeetingMinutesShare,
    MeetingSpace,
    MeetingSpaceProject,
)
from app.services.meeting_workspace import (
    action_sources,
    member,
    participant,
    restricted_tasks,
)
from app.models.project import Project, ProjectUser
from app.services.unit_scope import project_unit_filter
from app.models.project_person import ProjectPerson
from app.models.project_work import ProjectWork
from app.models.research import (
    ResearchAction,
    ResearchApproval,
    ResearchHumanWorkItem,
    ResearchRun,
    ResearchTask,
)
from app.models.research_log import ResearchLogEntry
from app.models.user import User
from app.routers.depends import CurrentUser
from app.routers.personal_events import personal_rows
from app.services.document_browse import date_bounds
from app.services.access_control import (
    LEGACY_ROLE_KEY,
    ROLE_CAPABILITIES,
    organizational_unit_ids_for_user,
    structured_project_ids_for_action,
)
from app.services.browser_paths import project_browser_path
from app.services.meetings import attending_account, meeting_read_condition, work_meetings
from app.services.organization_modules import enabled_for
from app.services.project_work_contracts import PUBLIC_STATES
from app.services.work_dependencies import add_work_dependencies
from app.services.research_runtime import ACTIVE_WORK_ITEM_STATUSES

router = APIRouter(prefix="/my-work", tags=["personal workspace"])
Scope = Literal["mine", "managed", "visible"]
Period = Literal["all", "upcoming", "past", "undated"]


async def readable_projects(db, user, scope, project_id, unit_filter=None):
    query = (
        select(Project, Lab.uid)
        .join(Lab, Lab.id == Project.lab_id)
        .join(LabUser, LabUser.lab_id == Lab.id)
        .where(LabUser.user_id == user.id, Project.deleted_at.is_(None))
        .order_by(Lab.name, Project.name, Project.id)
    )
    if unit_filter is not None:
        query = query.where(unit_filter)
    if project_id:
        query = query.where(Project.id == project_id)
    rows = (await db.execute(query)).all()
    managed_role = "project_manager" if scope == "managed" else None
    allowed = await structured_project_ids_for_action(
        db,
        user.id,
        [project for project, _ in rows],
        "research.read",
        role_key_filter=managed_role,
    )
    legacy_roles = [
        role
        for role, key in LEGACY_ROLE_KEY.items()
        if "research.read" in ROLE_CAPABILITIES[key]
        and (not managed_role or key in {"project_manager", "project_owner"})
    ]
    by_lab = {}
    for project, _ in rows:
        by_lab.setdefault(project.lab_id, []).append(project.id)
    for lab_id, candidates in by_lab.items():
        units = await organizational_unit_ids_for_user(db, user.id, lab_id)
        direct = select(ProjectUser.project_id).where(
            ProjectUser.user_id == user.id,
            ProjectUser.project_id.in_(candidates),
            ProjectUser.role.in_(legacy_roles),
        )
        group = select(GroupProject.project_id).where(
            GroupProject.group_id.in_(units),
            GroupProject.project_id.in_(candidates),
            GroupProject.role.in_(legacy_roles),
        )
        allowed.update(await db.scalars(direct.union(group)))
    return {
        project.id: {
            "id": project.id,
            "name": project.name,
            "path": project_browser_path(lab_uid, project.uid),
        }
        for project, lab_uid in rows
        if project.id in allowed
    }


async def meeting_rows(
    db,
    user,
    projects,
    scope,
    period,
    zone,
    today,
    offset,
    limit,
    planned_only=False,
    project_filter=None,
    future_only=False,
    calendar_window=None,
):
    entry = ResearchLogEntry
    event_at = case(
        (Meeting.status == "held", entry.occurred_at), else_=Meeting.scheduled_at
    )
    precision = Meeting.time_precision
    if calendar_window:
        # Bookings have an exact start even when older clients left date precision at its default.
        precision = case((Meeting.booking.is_not(None), "datetime"), else_=precision)
    date_zone = case((precision == "date", Meeting.time_zone), else_=zone)
    day = cast(func.timezone(date_zone, event_at), Date)
    open_work = (
        select(func.count())
        .select_from(MeetingWorkLink)
        .join(ResearchTask, ResearchTask.id == MeetingWorkLink.task_id)
        .where(
            MeetingWorkLink.meeting_id == entry.id,
            ResearchTask.project_id == entry.project_id,
            ResearchTask.archived_at.is_(None),
            ResearchTask.status.not_in(("completed", "cancelled")),
        )
        .correlate(entry)
        .scalar_subquery()
    )
    restricted_ids = (
        restricted_tasks(user.id).with_only_columns(MeetingFollowUp.id).subquery()
    )

    def followup_count(identity):
        f = MeetingFollowUp
        return (
            select(func.count(f.id))
            .outerjoin(ResearchTask, ResearchTask.id == f.project_work_id)
            .where(
                f.meeting_id == identity,
                ((f.id.in_(select(restricted_ids.c.id))) & (f.state.not_in(("done", "cancelled"))))
                | (
                    (ResearchTask.project_id.in_(projects))
                    & ResearchTask.archived_at.is_(None)
                    & ResearchTask.status.not_in(
                        ("completed", "cancelled", "failed", "archived")
                    )
                ),
            )
            .correlate(identity.class_)
            .scalar_subquery()
        )

    def booking_end(model):
        # Booking details are private to attendees and organizers. Only their
        # own calendar needs the duration, never shared minutes or visible lists.
        if not calendar_window or scope != "mine":
            return literal(None, type_=DateTime(timezone=True))
        return cast(model.booking["ends_at"].as_string(), DateTime(timezone=True))

    def confirmation_due(model, owner, status):
        # Expose a reminder only to the organizer. Actual management permission
        # is rechecked on opening and saving the original reservation.
        return case(
            ((owner == user.id) & (status == "planned"), model.booking["ends_at"].as_string()),
        ).label("confirmation_due_at")

    query = (
        select(
            entry.id,
            entry.title,
            entry.project_id,
            Meeting.status,
            precision.label("time_precision"),
            day.label("day"),
            event_at.label("at"),
            booking_end(Meeting).label("ends_at"),
            confirmation_due(Meeting, entry.created_by_user_id, Meeting.status),
            (open_work + followup_count(entry.id)).label("open_count"),
        )
        .join(Meeting, Meeting.document_id == entry.id)
        .where(
            entry.project_id.in_(projects),
            entry.project_id.in_(select(Project.id).where(enabled_for(Project.lab_id, "meetings"))),
            entry.archived_at.is_(None),
            meeting_read_condition(user.id),
        )
    )
    if scope == "mine":
        query = query.where(
            or_(entry.created_by_user_id == user.id, attending_account(entry.id, user.id, include_walk_ins=True))
        )
    org = MeetingSpace
    is_attendee = participant(org.id, user.id) | (org.owner_id == user.id)
    shared = MeetingMinutesShare
    edition = MeetingMinutesEdition
    at = case((is_attendee, org.occurred_at), else_=edition.occurred_at)
    org_query = (
        select(
            org.id,
            case((is_attendee, org.title), else_=edition.title).label("title"),
            literal(None, type_=entry.project_id.type).label("project_id"),
            case((is_attendee & org.booking_status.is_not(None), org.booking_status), (at > func.now(), "planned"), else_="held").label("status"),
            literal("datetime").label("time_precision"),
            cast(func.timezone(zone, at), Date).label("day"),
            at.label("at"),
            case((is_attendee, booking_end(org))).label("ends_at"),
            confirmation_due(org, org.owner_id, org.booking_status),
            case((is_attendee, followup_count(org.id)), else_=0).label("open_count"),
            Lab.name.label("org_name"),
        )
        .join(Lab, Lab.id == org.lab_id)
        .outerjoin(shared, (shared.meeting_id == org.id) & (shared.user_id == user.id))
        .outerjoin(
            edition,
            (edition.meeting_id == org.id) & (edition.revision == shared.revision),
        )
        .where(
            org.project_meeting_id.is_(None),
            enabled_for(org.lab_id, "meetings"),
            member(org.lab_id, user.id),
            is_attendee | (shared.user_id == user.id),
        )
    )
    if scope == "mine":
        org_query = org_query.where(is_attendee)
    if project_filter or scope == "managed":
        org_query = org_query.where(
            is_attendee,
            org.id.in_(
                select(MeetingSpaceProject.meeting_id).where(
                    MeetingSpaceProject.project_id.in_(projects)
                )
            ),
        )
    if scope == "shared":
        combined = org_query.where(~is_attendee, shared.user_id == user.id).subquery()
    else:
        combined = union_all(
            query.add_columns(literal("").label("org_name")), org_query
        ).subquery()
    c = combined.c
    query = select(combined)
    day, event_at = c.day, c.at
    if calendar_window:
        first, last = calendar_window
        start, _ = date_bounds(first, last, zone)
        query = query.where(
            c.status != "cancelled", day <= last,
            or_(day >= first, (c.time_precision == "datetime") & (c.ends_at > start)),
        )
    if planned_only:
        query = query.where(c.status == "planned")
    if future_only:
        query = query.where(or_(c.time_precision == "date", event_at >= func.now()))
    if period == "upcoming":
        query = query.where(day >= today).order_by(day, event_at, c.id)
    elif period == "all":
        query = query.order_by(day.desc().nulls_last(), event_at.desc().nulls_last(), c.id)
    elif period == "recent":
        query = query.where(c.status == "held", day <= today).order_by(
            day.desc(), event_at.desc(), c.id
        )
    elif period == "past":
        query = query.where(day < today).order_by(day.desc(), event_at.desc(), c.id)
    else:
        query = query.where(event_at.is_(None)).order_by(c.title, c.id)
    return [
        {
            **{k: v for k, v in r.items() if calendar_window or k != "ends_at"},
            "project": projects[r.project_id]["name"] if r.project_id else r.org_name,
            "href": f"{projects[r.project_id]['path']}/meetings?meeting={r.id}"
            if r.project_id
            else f"/my-work?room={r.id}",
        }
        for r in (await db.execute(query.offset(offset).limit(limit))).mappings()
    ]


async def todo_rows(
    db, user, projects, scope, zone, today, offset, limit, project_filter=None, focus="all",
    *, with_total=False, count_only=False, grouped=False, calendar_window=None,
):
    task, work = ResearchTask, ProjectWork
    visible = (task.project_id.in_(projects), task.archived_at.is_(None))
    active = (*visible, task.status.not_in(("completed", "cancelled", "failed", "archived")))
    closed = focus == "closed"
    coordination_scope = (*visible, task.status.in_(("completed", "cancelled"))) if closed else active
    if calendar_window:
        coordination_scope = (*visible, task.status.not_in(("cancelled", "failed", "archived")))
    assignee = func.coalesce(
        organization_display_name(), ProjectPerson.name
    )
    coordination = (
        select(
            task.id,
            task.id.label("task_id"),
            task.project_id,
            task.title,
            work.kind,
            task.status,
            work.planned_end.label("due"),
            assignee.label("assignee"),
            work.plan_week,
            work.long_term,
            task.work_number,
        )
        .join(work, work.task_id == task.id)
        .outerjoin(ProjectPerson, ProjectPerson.id == work.assignee_person_id)
        .outerjoin(User, User.id == func.coalesce(ProjectPerson.user_id, work.assignee_user_id))
        .outerjoin(LabUser, (LabUser.user_id == User.id) & (LabUser.lab_id == task.lab_id))
        .where(
            *coordination_scope,
            task.project_id.in_(select(Project.id).where(enabled_for(Project.lab_id, "work"))),
        )
    )

    def local_day(column):
        return cast(func.timezone(zone, column), Date)

    owner = member_name(task.lab_id)
    research = (
        select(
            task.id,
            task.id,
            task.project_id,
            task.title,
            literal("research"),
            task.status,
            local_day(task.deadline_at),
            owner, literal(None, Date), literal(False, Boolean), literal(None, Integer),
        )
        .join(User, User.id == task.owner_user_id)
        .where(*active, ~select(work.task_id).where(work.task_id == task.id).exists())
    )
    if scope == "mine":
        coordination = coordination.where(
            or_(work.assignee_user_id == user.id, ProjectPerson.user_id == user.id)
        )
        research = research.where(task.owner_user_id == user.id)

    def action_rows(model, kind, who, due, condition):
        return (
            select(
                model.id,
                task.id,
                task.project_id,
                ResearchAction.title,
                literal(kind),
                model.status,
                local_day(due),
                owner, literal(None, Date), literal(False, Boolean), literal(None, Integer),
            )
            .select_from(model)
            .join(ResearchAction, ResearchAction.id == model.action_id)
            .join(ResearchRun, ResearchRun.id == ResearchAction.run_id)
            .join(task, task.id == ResearchRun.task_id)
            .join(User, User.id == who)
            .where(*active, condition)
        )

    manual = action_rows(
        ResearchHumanWorkItem,
        "manual",
        ResearchHumanWorkItem.assignee_user_id,
        ResearchHumanWorkItem.due_at,
        ResearchHumanWorkItem.status.in_(ACTIVE_WORK_ITEM_STATUSES),
    )
    approvals = action_rows(
        ResearchApproval,
        "approval",
        ResearchApproval.approver_user_id,
        ResearchAction.due_at,
        ResearchApproval.status == "pending",
    )
    if calendar_window:
        enabled = enabled_for(task.lab_id, "automation")
        coordination = coordination.add_columns(
            work.planned_start.label("starts_on"), literal(None, DateTime(timezone=True)).label("due_at")
        )
        research = research.where(enabled).add_columns(literal(None, Date), task.deadline_at)
        manual = manual.where(enabled).add_columns(literal(None, Date), ResearchHumanWorkItem.due_at)
        approvals = approvals.where(enabled).add_columns(literal(None, Date), ResearchAction.due_at)
    if scope == "mine":
        manual = manual.where(ResearchHumanWorkItem.assignee_user_id == user.id)
        approvals = approvals.where(ResearchApproval.approver_user_id == user.id)
    f = MeetingFollowUp
    # Older private actions from project meetings may have no explicit project.
    linked_project = func.coalesce(
        f.project_id,
        select(ResearchLogEntry.project_id).where(ResearchLogEntry.id == f.meeting_id)
        .correlate(f).scalar_subquery(),
    ) if calendar_window else f.project_id
    limited = (
        restricted_tasks(user.id)
        .with_only_columns(
            f.id,
            f.id,
            linked_project,
            f.title,
            literal("followup"),
            f.state,
            f.due,
            member_name(select(MeetingSpace.lab_id).where(MeetingSpace.id == f.meeting_id).correlate(f).scalar_subquery()),
            f.plan_week,
            f.long_term,
            literal(None, Integer),
        )
        .outerjoin(User, User.id == f.assignee_id)
        .where(f.meeting_id.in_(select(MeetingSpace.id).where(enabled_for(MeetingSpace.lab_id, "meetings"))))
        .where(f.state != "cancelled" if calendar_window else (
            f.state.in_(("done", "cancelled")) if closed else f.state.not_in(("done", "cancelled"))
        ))
    )
    if calendar_window:
        limited = limited.add_columns(literal(None, Date), literal(None, DateTime(timezone=True)))
    if project_filter or scope == "managed":
        limited = limited.where(linked_project.in_(projects))
    if scope == "mine":
        limited = limited.where((f.owner_id == user.id) | (f.assignee_id == user.id))
    # Closed project and personal tasks can be reopened, even without meeting access.
    items = (union_all(coordination, limited) if closed else
             union_all(coordination, research, manual, approvals, limited)).subquery()
    if count_only:
        return await db.scalar(select(func.count()).select_from(items))
    c = items.c
    start = today - timedelta(days=today.weekday())
    target = func.coalesce(c.plan_week, c.due)
    review = (c.kind == "approval") | c.status.in_(("review_required", "in_review"))
    conditions = {
        "earlier": (~c.long_term) & (target < start),
        "later": (~c.long_term) & (target >= start + timedelta(days=14)),
        "this": (~c.long_term) & target.between(start, start + timedelta(days=6)),
        "next": (~c.long_term) & target.between(start + timedelta(days=7), start + timedelta(days=13)),
        "long": c.long_term,
        "unscheduled": (~c.long_term) & target.is_(None),
        "today": c.due == today,
        "review": review,
        "overdue": c.due < today,
    }
    priority = case(
        (c.status == "on_hold", 4),
        (review & (c.due <= today), -1),
        (c.due < today, 0),
        (c.due == today, 1),
        (c.status == "paused", 2),
        else_=3,
    )
    order = (c.due.desc().nulls_last(),) if closed else (priority, c.due.asc().nulls_last())
    queue = select(items)
    if calendar_window:
        first, last = calendar_window
        queue = queue.where(
            func.coalesce(c.due, c.starts_on) >= first,
            func.coalesce(c.starts_on, c.due) <= last,
        )
    if grouped and focus == "all":
        # Order the whole result set before pagination. Keep the existing
        # priority and deadline order inside each section.
        names = ("urgentReview", "overdue", "today", "thisWeek", "other", "hold")
        rank = case(
            (c.status == "on_hold", names.index("hold")),
            (review & (c.due <= today), names.index("urgentReview")),
            (conditions["overdue"], names.index("overdue")),
            (conditions["today"], names.index("today")),
            (conditions["this"], names.index("thisWeek")),
            else_=names.index("other"),
        )
        queue = queue.add_columns(rank.label("section_rank"))
        order = (rank, *order)
    if with_total:
        queue = queue.add_columns(func.count().over().label("match_count"))
    rows = (
        (
            await db.execute(
                queue
                .where(conditions.get(focus, True))
                .order_by(*order, c.title, c.kind, c.id)
                .offset(offset)
                .limit(limit)
            )
        )
        .mappings()
        .all()
    )
    coordination_ids = [
        r.id for r in rows if r.kind not in ("research", "manual", "approval")
    ]
    meetings = {} if calendar_window else await work_meetings(db, user.id, coordination_ids)
    sources = {} if calendar_window else await action_sources(db, user.id, coordination_ids, projects)
    result = []
    for r in rows:
        source_links = [sources[r.id]] if r.id in sources else []
        if r.kind == "followup":
            result.append(
                {
                    **r,
                    "href": f"/my-work?task={r.id}",
                    "meetings": source_links,
                    "project_id": r.project_id if r.project_id in projects else None,
                    "project": projects.get(r.project_id, {}).get("name", ""),
                }
            )
            continue
        project = projects[r.project_id]
        href = f"/research/tasks/{r.task_id}"
        state = r.status
        if r.kind == "manual":
            href = f"/research/work-items/{r.id}"
        elif r.kind == "approval":
            href += "#research-approvals"
        elif r.kind != "research":
            href = f"{project['path']}/work?item={r.id}"
            state = PUBLIC_STATES.get(state, state)
        result.append(
            {
                **r,
                "status": state,
                "project": project["name"],
                "href": href,
                "meetings": [
                    {
                        **meeting,
                        "href": f"{project['path']}/meetings?meeting={meeting['id']}",
                    }
                    for meeting in meetings.get(r.id, [])
                ]
                + source_links,
            }
        )
    if not calendar_window:
        await add_work_dependencies(db, [
            row for row in result
            if row["kind"] not in ("manual", "research", "approval", "followup")
        ], include_dependents=True)
    if grouped and focus == "all":
        for row in result:
            row["section"] = names[row.pop("section_rank")]
    return result


@router.get("/calendar")
async def work_calendar(
    current_user: CurrentUser,
    db: DBSession,
    date_from: date,
    date_to: date,
    time_zone: str = "UTC",
    project_ids: str | None = None,
    page: int = 1,
):
    if not 1 <= page <= 10000 or date_from.year < 2 or date_to.year > 9998 or (date_to - date_from).days > 61:
        raise HTTPException(422, "Invalid calendar window")
    date_bounds(date_from, date_to, time_zone)
    projects = await readable_projects(db, current_user, "mine", None)
    if project_ids is not None:
        try:
            requested = {UUID(value) for value in project_ids.split(",")}
        except ValueError:
            raise HTTPException(422, "Invalid project filter") from None
        if not requested.issubset(projects):
            raise HTTPException(404, "Project unavailable")
        projects = {key: projects[key] for key in requested}

    size = 200
    offset = (page - 1) * size
    today = datetime.now(ZoneInfo(time_zone)).date()
    filters = dict(project_filter=bool(project_ids), calendar_window=(date_from, date_to))
    meetings = await meeting_rows(
        db, current_user, projects, "mine", "all", time_zone, today, offset, size + 1, **filters
    )
    todos = await todo_rows(
        db, current_user, projects, "mine", time_zone, today, offset, size + 1, **filters
    )
    personal = [] if project_ids else await personal_rows(
        db, current_user.id, date_from, date_to, time_zone, offset, size + 1
    )
    return {
        "meetings": meetings[:size], "todos": todos[:size], "personal": personal[:size],
        "has_more": any(len(rows) > size for rows in (meetings, todos, personal)),
    }


@router.get("")
async def my_work(
    current_user: CurrentUser,
    db: DBSession,
    view: Literal["meetings", "shared", "todos", "summary", "home", "badge", "projects"] = "meetings",
    scope: Scope = "mine",
    period: Period = "upcoming",
    focus: Literal["all", "earlier", "this", "next", "later", "long", "unscheduled", "overdue", "closed", "today", "review"] = "all",
    project_id: UUID | None = None,
    unit_lab_id: UUID | None = None,
    unit_id: int | None = None,
    include_descendants: bool = True,
    include_shared: bool = False,
    time_zone: str = "UTC",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    try:
        today = datetime.now(UTC).astimezone(ZoneInfo(time_zone)).date()
    except (ZoneInfoNotFoundError, ValueError):
        raise HTTPException(422, "Unknown time zone") from None
    unit_filter = None
    if unit_id is not None:
        if unit_lab_id is None or view not in ("meetings", "projects"):
            raise HTTPException(422, "Select an institution and a supported unit view")
        unit_filter = await project_unit_filter(
            db, unit_lab_id, current_user.id, unit_id, include_descendants, include_shared
        )
    projects = {} if view == "shared" else await readable_projects(db, current_user, scope, project_id, unit_filter)
    if view == "projects":
        return {"projects": list(projects.values())}
    if view == "badge":
        if scope != "mine" or project_id or focus != "all":
            raise HTTPException(422, "Only the personal queue has a badge")
        total = await todo_rows(
            db, current_user, projects, "mine", time_zone, today, 0, 0, count_only=True,
        )
        return {"total": total}
    if view == "home":
        if scope != "mine" or project_id or focus not in {"all", "today", "review", "overdue"}:
            raise HTTPException(422, "Personal home only supports an individual queue")
        # Apply the filter before limiting rows, even for large cross-project queues.
        todos = await todo_rows(
            db, current_user, projects, "mine", time_zone, today, 0, 5,
            focus=focus, with_total=True,
        )
        total = todos[0]["match_count"] if todos else 0
        for todo in todos:
            todo.pop("match_count")
        meetings = []
        if focus == "all":
            meetings = await meeting_rows(
                db, current_user, projects, "mine", "upcoming", time_zone,
                today, 0, 6, planned_only=True, future_only=True,
            )
        response = {"todos": todos, "total": total, "meetings": meetings}
        if focus == "all":
            events = await personal_rows(db, current_user.id, today, today, time_zone, 0, 6)
            if events:
                response["personal"] = [
                    {k: row[k] for k in ("id", "title", "starts_at", "all_day")} for row in events
                ]
        return response
    if view == "summary":
        meetings = await meeting_rows(
            db,
            current_user,
            projects,
            "mine",
            "upcoming",
            time_zone,
            today,
            0,
            1,
            planned_only=True,
        )
        if not meetings:
            meetings = await meeting_rows(
                db, current_user, projects, "mine", "recent", time_zone, today, 0, 1
            )
        todos = await todo_rows(
            db, current_user, projects, "mine", time_zone, today, 0, 1
        )
        return {"meeting": next(iter(meetings), None), "todo": next(iter(todos), None)}
    offset = (page - 1) * page_size
    if view in {"meetings", "shared"}:
        items = await meeting_rows(
            db,
            current_user,
            projects,
            "shared" if view == "shared" else scope,
            period,
            time_zone,
            today,
            offset,
            page_size + 1,
            project_filter=project_id or unit_id is not None,
        )
    else:
        items = await todo_rows(
            db,
            current_user,
            projects,
            scope,
            time_zone,
            today,
            offset,
            page_size + 1,
            project_filter=project_id,
            focus=focus,
            grouped=True,
        )
    return {"items": items[:page_size], "has_more": len(items) > page_size}
