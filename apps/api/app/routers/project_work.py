"""Revisioned manual R&D work. No Protocol, AI or execution Run is required."""

import re
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID, uuid4, uuid5

from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.dialects.postgresql import insert

from app.services.organization_modules import require_module
from app.database import DBSession
from app.models.lab import Lab, LabUser
from app.models.project_work import PlannedRecord, ProjectWork, WorkCounter
from app.models.research import ResearchEvent, ResearchTask
from app.models.user import User
from app.routers.depends import CurrentUser
from app.services.knowledge import canonical_digest
from app.services.meetings import work_meetings
from app.services.organization_overview import organization_project_overview
from app.services.project_people import assign_people, organization_accounts, organization_display_name, organization_names, show_current_owners
from app.services.work_dependencies import add_work_dependencies
from app.services.project_work import (
    evidence_view,
    previous_work_state,
    project_context,
    safe_evidence,
    validate_evidence,
    visible_snapshot,
    work_context,
    work_snapshot,
)
from app.services.project_work_contracts import (
    PUBLIC_STATES,
    STORED_STATES,
    ScheduleChange,
    WorkActivity,
    WorkCreate,
    WorkState,
    WorkStateChange,
    WorkUpdate,
    plan_snapshot,
)
from app.services.research_runtime import (
    has_research_capability,
    require_research_capability,
)

router = APIRouter(prefix="/project-work", tags=["project-work"])


@router.get("/organizations/{lab_id}/overview")
async def organization_overview(lab_id: UUID, current_user: CurrentUser, db_session: DBSession):
    return {"projects": await organization_project_overview(db_session, current_user, lab_id)}


@router.get("/sources")
async def sources(
    current_user: CurrentUser,
    db_session: DBSession,
    project_id: UUID,
    kind: str = "document",
    q: str = Query(default="", max_length=255),
):
    from app.models.analysis import AnalysisRun
    from app.models.knowledge import ResearchFile
    from app.models.protocol import Protocol
    from app.models.record import Record
    from app.models.research_document import ResearchDocument
    from app.models.research_log import ResearchLogEntry

    project = await project_context(db_session, current_user, project_id)
    if kind == "document":
        from app.services.meetings import meeting_read_condition

        query = (
            select(ResearchLogEntry)
            .join(ResearchDocument, ResearchDocument.id == ResearchLogEntry.id)
            .where(
                ResearchLogEntry.project_id == project.id,
                meeting_read_condition(current_user.id),
                ResearchLogEntry.archived_at.is_(None),
                ResearchLogEntry.title.icontains(q, autoescape=True),
            )
            .order_by(ResearchLogEntry.updated_at.desc())
        )
    elif kind == "protocol":
        query = (
            select(Protocol)
            .where(
                Protocol.project_id == project.id,
                Protocol.deleted_at.is_(None),
                Protocol.name.icontains(q, autoescape=True),
            )
            .order_by(Protocol.updated_at.desc())
        )
    elif kind == "record":
        query = (
            select(Record)
            .join(Protocol, Protocol.id == Record.protocol_id)
            .where(
                Protocol.project_id == project.id,
                Record.deleted_at.is_(None),
                Protocol.name.icontains(q, autoescape=True),
            )
            .order_by(Record.created_at.desc(), Record.version.desc())
        )
    elif kind == "file":
        query = (
            select(ResearchFile)
            .where(
                ResearchFile.project_id == project.id,
                ResearchFile.archived_at.is_(None),
                ResearchFile.filename.icontains(q, autoescape=True),
            )
            .order_by(ResearchFile.created_at.desc())
        )
    elif kind == "analysis":
        query = (
            select(AnalysisRun)
            .where(AnalysisRun.project_id == project.id)
            .order_by(AnalysisRun.created_at.desc())
        )
    elif kind == "research_task":
        query = (
            select(ResearchTask)
            .where(
                ResearchTask.project_id == project.id,
                ResearchTask.archived_at.is_(None),
                ResearchTask.title.icontains(q, autoescape=True),
            )
            .order_by(ResearchTask.updated_at.desc())
        )
    else:
        raise HTTPException(422, "Unsupported evidence type")
    candidates = (await db_session.scalars(query.limit(100))).all()
    result = []
    for source in candidates:
        version = (
            str(source.revision)
            if kind == "document"
            else source.latest_version
            if kind == "protocol"
            else str(source.version)
            if kind == "record"
            else ""
        )
        try:
            result.append(
                await evidence_view(
                    db_session,
                    current_user,
                    project,
                    {"kind": kind, "id": str(source.id), "version": version},
                )
            )
        except HTTPException as error:
            if error.status_code not in {400, 403, 404, 422}:
                raise
    return {"items": result, "limited": len(candidates) == 100}


@router.get("/document-snapshot/{document_id}/{revision}")
async def document_snapshot(
    document_id: UUID,
    revision: int,
    project_id: UUID,
    current_user: CurrentUser,
    db_session: DBSession,
):
    from app.models.research_log import ResearchLogRevision

    project = await project_context(db_session, current_user, project_id)
    await evidence_view(
        db_session,
        current_user,
        project,
        {"kind": "document", "id": str(document_id), "version": str(revision)},
    )
    row = await db_session.scalar(
        select(ResearchLogRevision).where(
            ResearchLogRevision.log_entry_id == document_id,
            ResearchLogRevision.revision == revision,
        )
    )
    # Reuse document attachment authorization, including historical file grants.
    from app.models.research_log import ResearchLogEntry
    from app.routers.research_documents import _files

    entry = await db_session.get(ResearchLogEntry, document_id)
    await _files(
        db_session,
        current_user,
        entry,
        row.snapshot.get("document", {}).get("file_ids", []),
    )
    return {"snapshot": row.snapshot, "revision": revision}


@router.get("/protocol-snapshot/{protocol_id}/{version}")
async def protocol_snapshot(
    protocol_id: UUID,
    version: str,
    project_id: UUID,
    current_user: CurrentUser,
    db_session: DBSession,
):
    from app.models.protocol_version import ProtocolVersion

    project = await project_context(db_session, current_user, project_id)
    link = await evidence_view(
        db_session,
        current_user,
        project,
        {"kind": "protocol", "id": str(protocol_id), "version": version},
    )
    row = await db_session.scalar(
        select(ProtocolVersion).where(
            ProtocolVersion.protocol_id == protocol_id,
            ProtocolVersion.version == version,
        )
    )
    return {"snapshot": {"title": link["label"], "body": row.aimd}, "version": version}


async def validate_content(db, user, project, data, task_id):
    if data.next_work_id:
        target = await db.get(ResearchTask, data.next_work_id)
        if (not target or target.archived_at or target.project_id != project.id
            or data.next_work_id == task_id or not await db.get(ProjectWork, target.id)):
            raise HTTPException(422, "Choose another work item in this project")
        source = await db.get(ProjectWork, task_id)
        if target.status != STORED_STATES["pending"] and (not source or source.next_work_id != target.id):
            raise HTTPException(422, "Choose a work item that has not started")
    if data.planned_protocol:
        if data.planned_protocol.kind != "protocol":
            raise HTTPException(422, "Select a published Protocol for the plan")
        await validate_evidence(db, user, project, [data.planned_protocol])
    await validate_evidence(db, user, project, data.evidence)
    await validate_dependencies(
        db, project.id, task_id, data.state, data.dependency_ids
    )


async def validate_dependencies(db, project_id, task_id, state, dependency_ids):
    rows = (
        await db.execute(
            select(ResearchTask, ProjectWork)
            .join(ProjectWork, ProjectWork.task_id == ResearchTask.id)
            .where(
                ResearchTask.project_id == project_id,
                ResearchTask.archived_at.is_(None),
            )
        )
    ).all()
    graph = {str(t.id): list(d.dependency_ids) for t, d in rows}
    states = {str(t.id): t.status for t, _ in rows}
    dependencies = [str(identity) for identity in dependency_ids]
    if any(identity not in graph for identity in dependencies):
        raise HTTPException(
            422, "Dependencies must be existing work items in this Project"
        )
    if state == "done" and any(
        states[identity] != "completed" for identity in dependencies
    ):
        raise HTTPException(
            409, "Complete dependencies before completing this work item"
        )
    if (
        state != "done"
        and states.get(str(task_id)) == "completed"
        and any(
            states[child] == "completed" and str(task_id) in parents
            for child, parents in graph.items()
        )
    ):
        raise HTTPException(
            409,
            "Reopen completed dependent work before reopening this prerequisite",
        )
    graph[str(task_id)] = dependencies
    visited, active = set(), set()

    def visit(identity):
        if identity in active:
            raise HTTPException(422, "Dependencies cannot form a cycle")
        if identity in visited:
            return
        active.add(identity)
        for parent in graph.get(identity, []):
            visit(parent)
        active.remove(identity)
        visited.add(identity)

    visit(str(task_id))


def apply_state(task, state):
    previous = task.status
    task.status = STORED_STATES[state]
    task.updated_at = datetime.now(UTC)
    if state == "done" and previous != "completed":
        task.completed_at = task.updated_at
    elif state != "done":
        task.completed_at = None


def apply_content(task, detail, data):
    task.title, task.goal = data.title, data.goal
    task.success_criteria = [data.acceptance] if data.acceptance else []
    apply_state(task, data.state)
    for key in (
        "kind",
        "priority",
        "deadline_note",
        "planned_start",
        "planned_end",
        "blocker",
        "next_step",
    ):
        setattr(detail, key, getattr(data, key))
    if {"plan_week", "long_term"} & data.model_fields_set:
        detail.plan_week, detail.long_term = data.plan_week, data.long_term
    if "next_work_id" in data.model_fields_set:
        detail.next_work_id = data.next_work_id
    if "planned_protocol" in data.model_fields_set:
        detail.planned_protocol = data.planned_protocol.model_dump(mode="json") if data.planned_protocol else None
    detail.dependency_ids = [str(x) for x in data.dependency_ids]
    detail.evidence = [x.model_dump(mode="json") for x in data.evidence]


def event_key(user, request_id):
    return f"project-work:{user.id}:{request_id}"


async def replay(db, user, request_id, task_id, digest):
    event = await db.scalar(
        select(ResearchEvent).where(
            ResearchEvent.idempotency_key == event_key(user, request_id)
        )
    )
    if event:
        if event.task_id != task_id or event.payload.get("request_digest") != digest:
            raise HTTPException(409, "Request ID already used for different content")
        return event.id
    return None


async def append_event(db, user, task, kind, payload, request_id, *, external_grant=None):
    if external_grant is not None:
        from app.services.external_access import audit

        if external_grant.user_id != user.id:
            raise HTTPException(403, "Mismatched work author")
        payload = {**payload, "external_connection": external_grant.id.hex[:8]}
        audit(
            db, user.id, "work.activity", external_grant.id, project_id=str(task.project_id),
            task_id=str(task.id), revision=task.revision, kind=kind,
        )
    event = ResearchEvent(
        id=uuid4(),
        task_id=task.id,
        kind=f"work.{kind}",
        actor_user_id=user.id,
        payload=payload,
        idempotency_key=event_key(user, request_id),
    )
    db.add(event)
    await db.flush()
    return event


@router.get("/members")
async def members(current_user: CurrentUser, db_session: DBSession, project_id: UUID):
    project = await project_context(db_session, current_user, project_id)
    candidates = await db_session.execute(organization_accounts(project.lab_id))
    result = []
    for user, display_name in candidates:
        if await has_research_capability(
            db_session, user=user, project=project, capability="log.write"
        ):
            await user.load_avatar_attachment()
            result.append(
                {
                    "id": str(user.id),
                    "avatar_url": user.avatar_url,
                    "name": user.name,
                    "username": user.username,
                    "display_name": display_name,
                }
            )
    return {"members": result}


@router.get("")
async def list_work(
    current_user: CurrentUser,
    db_session: DBSession,
    project_id: UUID | None = None,
    state: WorkState | None = None,
    mine: bool = False,
    person_id: UUID | None = None,
    assignee_id: UUID | None = None,
    active_only: bool = False,
    overview_order: bool = False,
    sort: Literal["updated_desc", "updated_asc", "created_desc", "created_asc", "due"] = "updated_desc",
    since: datetime | None = None,
    until: datetime | None = None,
    group_hold: bool = False,
    q: str = Query(default="", max_length=255),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=40, ge=1, le=100),
):
    project = (
        await project_context(db_session, current_user, project_id)
        if project_id
        else None
    )
    conditions = [ResearchTask.archived_at.is_(None)]
    if project:
        conditions.append(ResearchTask.project_id == project.id)
    else:
        # Home is only an assignment inbox, never a global asset search.
        mine = True
    from sqlalchemy import or_

    from app.models.project_person import ProjectPerson

    if person_id:
        # A linked person's work includes older assignments to that account
        # in this project only. Keep other projects' account links independent.
        linked = select(ProjectPerson.id).where(
            ProjectPerson.id == person_id,
            ProjectPerson.project_id == ResearchTask.project_id,
            ProjectPerson.user_id == ProjectWork.assignee_user_id,
        ).correlate(ResearchTask, ProjectWork).exists()
        conditions.append(or_(
            ProjectWork.assignee_person_id == person_id,
            ProjectWork.assignee_person_id.is_(None) & linked,
        ))
    if assignee_id:
        conditions.append(
            or_(
                ProjectWork.assignee_user_id == assignee_id,
                ProjectWork.assignee_person_id.in_(
                    select(ProjectPerson.id).where(ProjectPerson.user_id == assignee_id)
                ),
            )
        )
    if mine:
        conditions.append(
            or_(
                ProjectWork.assignee_user_id == current_user.id,
                ProjectWork.assignee_person_id.in_(
                    select(ProjectPerson.id).where(
                        ProjectPerson.user_id == current_user.id
                    )
                ),
            )
        )
    # Local calendar boundaries come from the client, including the offset at
    # each midnight. The upper bound is exclusive, even across DST changes.
    if any(d is not None and d.tzinfo is None for d in (since, until)):
        raise HTTPException(422, "Include the local timezone offset")
    if since and until and since >= until:
        raise HTTPException(422, "Invalid work date range")
    clock = ResearchTask.created_at if sort.startswith("created") else ResearchTask.updated_at
    column = ProjectWork.planned_end if sort == "due" else clock
    if since:
        conditions.append(column >= (since.date() if sort == "due" else since.astimezone(UTC)))
    if until:
        conditions.append(column < (until.date() if sort == "due" else until.astimezone(UTC)))
    if active_only:
        conditions.append(ResearchTask.status.not_in(["completed", "cancelled"]))
    if state:
        conditions.append(ResearchTask.status == STORED_STATES[state])
    reference = re.fullmatch(r"([\w-]+)?#([1-9][0-9]{0,9})", q.strip())
    if reference:
        uid, number = reference.groups()
        conditions.append(ResearchTask.work_number == int(number) if int(number) <= 2147483647 else False)
        if uid:
            from app.models.project import Project

            conditions.append(ResearchTask.project_id.in_(select(Project.id).where(Project.uid == uid)))
    elif q.strip():
        conditions.append(ResearchTask.title.icontains(q.strip(), autoescape=True))
    base_query = (
        select(ResearchTask, ProjectWork)
        .join(ProjectWork, ProjectWork.task_id == ResearchTask.id)
        .where(*conditions)
    )
    contexts = {project.id: project} if project else {}
    if not project:
        identities = (
            await db_session.scalars(
                select(ResearchTask.project_id)
                .join(ProjectWork, ProjectWork.task_id == ResearchTask.id)
                .where(*conditions)
                .distinct()
            )
        ).all()
        for identity in identities:
            try:
                contexts[identity] = await project_context(
                    db_session, current_user, identity
                )
            except HTTPException as error:
                if error.status_code not in {403, 404}:
                    raise
    base_query = base_query.where(ResearchTask.project_id.in_(contexts))
    total = await db_session.scalar(
        select(func.count()).select_from(base_query.subquery())
    )
    order = [column.desc() if sort.endswith("desc") else column.asc().nulls_last(), ResearchTask.id]
    if group_hold:
        order.insert(0, case((ResearchTask.status == STORED_STATES["on_hold"], 1), else_=0))
    if overview_order:
        order = [
            case((ResearchTask.status == STORED_STATES["in_progress"], 0), else_=1),
            ProjectWork.planned_end.asc().nulls_last(),
            *order,
        ]
    rows = (
        await db_session.execute(
            base_query.order_by(*order).offset((page - 1) * page_size).limit(page_size)
        )
    ).all()
    result = []
    for task, detail in rows:
        context = contexts[task.project_id]
        lab = await db_session.get(Lab, context.lab_id)
        data = await visible_snapshot(
            db_session, current_user, context, work_snapshot(task, detail), current_owner=False
        )
        data.update(project_name=context.name, project_uid=context.uid, lab_uid=lab.uid)
        result.append(data)
    await show_current_owners(db_session, result)
    await add_work_dependencies(db_session, result)
    return {
        "items": result,
        "total": total,
        "page": page,
        "can_write": bool(
            project
            and await has_research_capability(
                db_session, user=current_user, project=project, capability="log.write"
            )
        ),
    }


@router.post("")
async def create_work(
    data: WorkCreate, current_user: CurrentUser, db_session: DBSession
):
    result = await create_work_impl(data, current_user, db_session)
    await db_session.commit()
    return result


@router.get("/{task_id}")
async def get_work(task_id: UUID, current_user: CurrentUser, db_session: DBSession):
    task, detail, project = await work_context(db_session, current_user, task_id)
    result = await visible_snapshot(
        db_session, current_user, project, work_snapshot(task, detail)
    )
    result["project_uid"] = project.uid
    result["lab_uid"] = await db_session.scalar(select(Lab.uid).where(Lab.id == project.lab_id))
    await add_work_dependencies(db_session, [result], include_dependents=True)
    if task.status == STORED_STATES["on_hold"]:
        result["resume_state"] = await db_session.scalar(
            select(previous_work_state(ResearchEvent))
            .where(
                ResearchEvent.task_id == task.id,
                ResearchEvent.kind == "work.updated",
                ResearchEvent.payload["state_changed"].as_boolean().is_(True),
            )
            .order_by(ResearchEvent.created_at.desc(), ResearchEvent.id.desc()).limit(1)
        )
    if detail.assignee_user_id:
        names = await organization_names(db_session, project.lab_id, [detail.assignee_user_id])
        result["assignee_name"] = names.get(detail.assignee_user_id)
    if detail.next_work_id:
        target = await db_session.get(ResearchTask, detail.next_work_id)
        if target and target.project_id == project.id and not target.archived_at:
            result["next_work_title"] = target.title
        else:
            result["next_work_id"] = None
    linked = await db_session.execute(
        select(PlannedRecord.record_id, PlannedRecord.record_version)
        .where(PlannedRecord.task_id == task.id)
        .order_by(PlannedRecord.record_id)
    )
    result["recordings"] = await safe_evidence(db_session, current_user, project, [
        {"kind": "record", "id": str(identity), "version": str(version)} for identity, version in linked
    ])
    result["meetings"] = (await work_meetings(db_session, current_user.id, [task.id])).get(task.id, [])
    from app.services.browser_paths import project_browser_path
    from app.services.meeting_workspace import action_sources
    lab = await db_session.get(Lab, project.lab_id)
    source = (await action_sources(db_session, current_user.id, [task.id], {
        project.id: {"path": project_browser_path(lab.uid, project.uid)}
    })).get(task.id)
    if source:
        result["meetings"].append(source)
    result["can_write"] = await has_research_capability(
        db_session, user=current_user, project=project, capability="log.write"
    )
    result["can_approve"] = await has_research_capability(
        db_session, user=current_user, project=project, capability="research.approve"
    )
    return result


@router.put("/{task_id}")
async def update_work(
    task_id: UUID, data: WorkUpdate, current_user: CurrentUser, db_session: DBSession
):
    result = await update_work_impl(task_id, data, current_user, db_session)
    await db_session.commit()
    return result


@router.patch("/{task_id}/state")
async def move_work(
    task_id: UUID,
    data: WorkStateChange,
    current_user: CurrentUser,
    db_session: DBSession,
):
    result = await move_work_impl(task_id, data, current_user, db_session)
    await db_session.commit()
    return result


async def move_work_impl(
    task_id: UUID, data: WorkStateChange, current_user: CurrentUser, db_session: DBSession,
    *, external_grant=None,
):
    task, detail, project = await work_context(
        db_session, current_user, task_id, write=True
    )
    digest = canonical_digest({"operation": "move", **data.model_dump(mode="json")})
    if await replay(db_session, current_user, data.request_id, task_id, digest):
        return await visible_snapshot(
            db_session, current_user, project, work_snapshot(task, detail)
        )
    if task.revision != data.expected_revision:
        raise HTTPException(
            409, "Work changed in another window. Reload before moving it."
        )
    if task.status == STORED_STATES[data.state]:
        return await visible_snapshot(
            db_session, current_user, project, work_snapshot(task, detail)
        )
    blocker = detail.blocker if data.blocker is None else data.blocker
    acceptance = (
        "\n".join(task.success_criteria) if data.acceptance is None else data.acceptance
    )
    if data.state == "blocked" and not blocker.strip():
        raise HTTPException(422, "Explain the blocker and what is needed next")
    if data.state == "done" and not acceptance.strip():
        raise HTTPException(
            422, "Record the acceptance conditions before completing work"
        )
    await validate_dependencies(
        db_session, project.id, task_id, data.state, detail.dependency_ids
    )
    if data.blocker is not None:
        detail.blocker = data.blocker.strip()
    if data.acceptance is not None:
        task.success_criteria = [data.acceptance.strip()]
    previous_state = PUBLIC_STATES[task.status]
    apply_state(task, data.state)
    return await finish_update(
        db_session, current_user, project, task, detail, data, digest, True, previous_state=previous_state,
        external_grant=external_grant,
    )


@router.patch("/{task_id}/schedule")
async def schedule_work(
    task_id: UUID, data: ScheduleChange, current_user: CurrentUser, db_session: DBSession
):
    task, detail, project = await work_context(db_session, current_user, task_id, write=True)
    digest = canonical_digest({"operation": "schedule", **data.model_dump(mode="json")})
    if await replay(db_session, current_user, data.request_id, task_id, digest):
        return await visible_snapshot(db_session, current_user, project, work_snapshot(task, detail))
    if task.revision != data.expected_revision:
        raise HTTPException(409, "Work changed. Reload the current version.")
    if task.status in ("completed", "cancelled"):
        raise HTTPException(422, "Reopen the work before scheduling it")
    if detail.planned_start and data.planned_end and data.planned_end < detail.planned_start:
        raise HTTPException(422, "End precedes planned start")
    previous_plan = plan_snapshot(detail.plan_week, detail.long_term, detail.planned_end)
    detail.plan_week, detail.long_term = data.plan_week, data.long_term
    detail.planned_end = data.planned_end
    task.updated_at = datetime.now(UTC)
    result = await finish_update(
        db_session, current_user, project, task, detail, data, digest, False, previous_plan=previous_plan
    )
    await db_session.commit()
    return result


@router.get("/{task_id}/activity")
async def activity(
    task_id: UUID,
    current_user: CurrentUser,
    db_session: DBSession,
    page: int = Query(default=1, ge=1),
):
    task, _, project = await work_context(db_session, current_user, task_id)
    conditions = [ResearchEvent.task_id == task.id, ResearchEvent.kind.like("work.%")]
    total = await db_session.scalar(
        select(func.count()).select_from(ResearchEvent).where(*conditions)
    )
    events = (
        await db_session.execute(
            select(ResearchEvent, previous_work_state(ResearchEvent))
            .where(*conditions)
            .order_by(ResearchEvent.created_at.desc(), ResearchEvent.id.desc())
            .offset((page - 1) * 30)
            .limit(30)
        )
    ).all()
    # Resolve the authenticated actors, never assignees or free-text contacts.
    # A parent may be older than the current page. Only quote notes from this
    # authorized task, without copying bodies or evidence into the reply event.
    parent_rows = []
    parent_ids = {UUID(e.payload["reply_to"]) for e, _ in events if e.payload.get("reply_to")}
    if parent_ids:
        parent_rows = (await db_session.execute(
            select(ResearchEvent.id, ResearchEvent.actor_user_id, ResearchEvent.payload["body"].as_string())
            .where(
                ResearchEvent.task_id == task.id,
                ResearchEvent.id.in_(parent_ids),
                ResearchEvent.kind.in_(("work.comment", "work.progress")),
            )
        )).all()
    actor_ids = {e.actor_user_id for e, _ in events} | {actor for _, actor, _ in parent_rows}
    actors = {
        identity: (name, {"id": str(identity), "username": username} if member else None)
        for identity, name, username, member in await db_session.execute(
            select(User.id, organization_display_name(), User.username, LabUser.user_id)
            .outerjoin(LabUser, (LabUser.lab_id == project.lab_id) & (LabUser.user_id == User.id))
            .where(User.id.in_(actor_ids - {None}))
        )
    }
    parents = {
        str(identity): {"actor": actors.get(actor, (None, None))[0], "body": (body or "")[:120]}
        for identity, actor, body in parent_rows
    }
    result = []
    for event, previous_state in events:
        payload = dict(event.payload)
        if payload.get("reply_to") in parents:
            payload["reply_preview"] = parents[payload["reply_to"]]
        if previous_state:
            payload["previous_state"] = previous_state
        payload.pop("request_digest", None)
        if "snapshot" in payload:
            payload["snapshot"] = await visible_snapshot(
                db_session, current_user, project, payload["snapshot"], current_owner=False
            )
        if "evidence" in payload:
            payload["evidence"] = await safe_evidence(
                db_session, current_user, project, payload["evidence"]
            )
        actor, account = actors.get(event.actor_user_id, (None, None))
        result.append(
            {
                "id": str(event.id),
                "kind": event.kind.removeprefix("work."),
                "actor": actor,
                "actor_account": account,
                "created_at": event.created_at,
                "payload": payload,
            }
        )
    return {"events": result, "total": total}


@router.post("/{task_id}/activity")
async def add_activity(
    task_id: UUID, data: WorkActivity, current_user: CurrentUser, db_session: DBSession
):
    result = await add_activity_impl(task_id, data, current_user, db_session)
    await db_session.commit()
    return result


async def add_activity_impl(
    task_id: UUID, data: WorkActivity, current_user: CurrentUser, db_session: DBSession,
    *, external_grant=None,
):
    task, _detail, project = await work_context(
        db_session, current_user, task_id, write=True
    )
    # Keep the original request digest for pre-reply clients and their retries.
    fields = data.model_dump(mode="json", exclude={"reply_to"} if data.reply_to is None else set())
    digest = canonical_digest(fields)
    event_id = await replay(db_session, current_user, data.request_id, task_id, digest)
    if event_id:
        return {"id": str(event_id), "revision": task.revision, "replayed": True}
    if data.reply_to:
        parent = await db_session.get(ResearchEvent, data.reply_to)
        if not parent or parent.task_id != task.id or parent.kind not in {"work.comment", "work.progress"}:
            raise HTTPException(404, "Reply target unavailable")
    if task.revision != data.expected_revision:
        raise HTTPException(
            409, "Work changed. Reload the current version; your text is retained."
        )
    if data.kind == "acceptance" or data.outcome == "adopted":
        await require_research_capability(
            db_session,
            user=current_user,
            project=project,
            capability="research.approve",
        )
    await validate_evidence(db_session, current_user, project, data.evidence)
    if data.supersedes:
        old = await db_session.get(ResearchEvent, data.supersedes)
        if not old or old.task_id != task_id or old.kind != "work.decision":
            raise HTTPException(
                422, "Only a decision in this work item can be superseded"
            )
        if old.payload.get("outcome") == "adopted" and data.outcome != "adopted":
            raise HTTPException(
                422, "Replacing an adopted decision requires a new adopted decision"
            )
        superseding = await db_session.scalar(
            select(ResearchEvent.id).where(
                ResearchEvent.task_id == task_id,
                ResearchEvent.kind == "work.decision",
                ResearchEvent.payload["supersedes"].as_string() == str(data.supersedes),
            )
        )
        if superseding:
            raise HTTPException(409, "This decision has already been superseded")
    payload = {k: v for k, v in fields.items() if k not in {"request_id", "expected_revision", "kind"}}
    payload.update(request_digest=digest, source_revision=task.revision)
    task.revision += 1
    task.updated_at = datetime.now(UTC)
    event = await append_event(
        db_session, current_user, task, data.kind, payload, data.request_id, external_grant=external_grant
    )
    return {"id": str(event.id), "revision": task.revision, "replayed": False}


async def create_work_impl(
    data: WorkCreate, current_user: CurrentUser, db_session: DBSession,
    *, external_grant=None,
):
    project = await project_context(
        db_session, current_user, data.project_id, write=True, lock=True
    )
    await require_module(db_session, project.lab_id, "work")
    digest = canonical_digest(data.model_dump(mode="json"))
    existing = await db_session.get(ResearchTask, data.id)
    if existing:
        detail = await db_session.get(ProjectWork, data.id)
        if (
            not detail
            or existing.project_id != project.id
            or existing.created_by_user_id != current_user.id
            or detail.create_digest != digest
        ):
            raise HTTPException(409, "Work item ID is already in use")
        return await visible_snapshot(
            db_session, current_user, project, work_snapshot(existing, detail)
        )
    if data.follow_from:
        parent = await db_session.get(ResearchTask, data.follow_from)
        parent_work = await db_session.get(ProjectWork, data.follow_from)
        if not parent or not parent_work or parent.project_id != project.id or parent.archived_at:
            raise HTTPException(404, "Source work unavailable")
        if parent_work.next_work_id or parent.revision != data.source_revision or data.state != "pending":
            raise HTTPException(409, "Reopen the source before linking a pending follow-up")
    await validate_content(db_session, current_user, project, data, data.id)
    # Allocate only after authorization and replay detection, in the creation transaction.
    number = await db_session.scalar(
        insert(WorkCounter)
        .values(project_id=project.id, last_number=1)
        .on_conflict_do_update(
            index_elements=[WorkCounter.project_id],
            set_={"last_number": WorkCounter.last_number + 1},
        )
        .returning(WorkCounter.last_number)
    )
    task = ResearchTask(
        work_number=number,
        id=data.id,
        lab_id=project.lab_id,
        project_id=project.id,
        title=data.title,
        goal=data.goal,
        owner_user_id=current_user.id,
        created_by_user_id=current_user.id,
        revision=1,
    )
    detail = ProjectWork(task_id=data.id, create_digest=digest)
    apply_content(task, detail, data)
    await assign_people(db_session, current_user, project, detail, data)
    db_session.add(task)
    await db_session.flush()
    db_session.add(detail)
    await db_session.flush()
    if data.follow_from:
        parent_work.next_work_id = task.id
        parent.revision += 1
        parent.updated_at = datetime.now(UTC)
        await append_event(db_session, current_user, parent, "updated", {
            "snapshot": work_snapshot(parent, parent_work), "reason": "Follow-up created", "state_changed": False,
        }, uuid5(data.id, "follow-up"), external_grant=external_grant)
    snapshot = work_snapshot(task, detail)
    await append_event(
        db_session,
        current_user,
        task,
        "created",
        {"snapshot": snapshot, "request_digest": digest},
        data.id, external_grant=external_grant,
    )
    await db_session.flush()
    return await visible_snapshot(db_session, current_user, project, snapshot)


async def update_work_impl(
    task_id: UUID, data: WorkUpdate, current_user: CurrentUser, db_session: DBSession,
    *, external_grant=None,
):
    task, detail, project = await work_context(
        db_session, current_user, task_id, write=True
    )
    payload = data.model_dump(mode="json")
    for field in ("planned_protocol", "next_work_id", "plan_week", "long_term"):
        if field in data.model_fields_set:
            payload[field] = payload.get(field)
    digest = canonical_digest(payload)
    if await replay(db_session, current_user, data.request_id, task_id, digest):
        return await visible_snapshot(
            db_session, current_user, project, work_snapshot(task, detail)
        )
    if task.revision != data.expected_revision:
        raise HTTPException(
            409,
            "Work changed in another window. Your edits were not saved; compare the current version before retrying.",
        )
    await validate_content(db_session, current_user, project, data, task_id)
    previous_state = PUBLIC_STATES[task.status]
    state_changed = previous_state != data.state
    apply_content(task, detail, data)
    await assign_people(db_session, current_user, project, detail, data)
    return await finish_update(
        db_session, current_user, project, task, detail, data, digest, state_changed, previous_state=previous_state,
        external_grant=external_grant,
    )


async def finish_update(
    db_session, current_user, project, task, detail, data, digest, state_changed, *,
    previous_plan=None, previous_state=None, external_grant=None,
):
    task.revision += 1
    await db_session.flush()
    snapshot = work_snapshot(task, detail)
    await append_event(
        db_session,
        current_user,
        task,
        "updated",
        {
            "snapshot": snapshot,
            "reason": data.change_reason,
            "state_changed": state_changed,
            **({"previous_state": previous_state} if state_changed else {}),
            **({"schedule_changed": True, "previous_plan": previous_plan} if previous_plan else {}),
            "request_digest": digest,
        },
        data.request_id, external_grant=external_grant,
    )
    await db_session.flush()
    return await visible_snapshot(db_session, current_user, project, snapshot)
