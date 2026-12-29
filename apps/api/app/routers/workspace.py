"""Actor-owned project recency with authorization on both capture and replay."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Text, cast, delete, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB, insert

from app.config import config
from app.database import DBSession
from app.models.knowledge import OwnerScope
from app.models.lab import Lab
from app.models.pinned_item import PinnedItem, PinnedResourceType
from app.models.project import Project
from app.models.project_person import ProjectPerson
from app.models.project_visit import ProjectVisit, WorkspaceNavigationPin
from app.models.project_work import ProjectWork
from app.models.protocol import Protocol
from app.models.protocol_version import ProtocolVersion
from app.models.record import Record
from app.models.research import ResearchEvent, ResearchTask
from app.models.research_log import ResearchLogScope
from app.routers.depends import CurrentUser
from app.routers.permission import check_user_permission
from app.routers.research_documents import _context as document_context
from app.routers.research_log import _scope_context

router = APIRouter(prefix="/workspace", tags=["workspace"])


class NavigationPinChange(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    entry: Literal[
        "my-meetings",
        "work-calendar",
        "work-reports",
        "stock",
        "purchases",
        "knowledge-home",
        "profile-records",
        "hub",
        "lab-finance",
        "lab-knowledge",
        "lab-resources",
        "lab-records",
        "lab-members",
        "lab-access",
        "help",
    ]
    pinned: bool


@router.get("/navigation")
async def workspace_navigation(user: CurrentUser, db: DBSession):
    # Keys carry no destination data. Resolve them against the current allowed
    # menu on each device so changing roles never grants access through a pin.
    entries = await db.scalars(
        select(WorkspaceNavigationPin.entry)
        .where(WorkspaceNavigationPin.user_id == user.id)
        .order_by(WorkspaceNavigationPin.id)
    )
    return {"pinned": list(entries)}


@router.put("/navigation")
async def change_navigation_pin(change: NavigationPinChange, user: CurrentUser, db: DBSession):
    # Mutate just the chosen entry so concurrent changes to other pins survive.
    if change.pinned:
        await db.execute(
            insert(WorkspaceNavigationPin)
            .values(user_id=user.id, entry=change.entry)
            .on_conflict_do_nothing(index_elements=["user_id", "entry"])
        )
    else:
        await db.execute(
            delete(WorkspaceNavigationPin).where(
                WorkspaceNavigationPin.user_id == user.id,
                WorkspaceNavigationPin.entry == change.entry,
            )
        )
    await db.commit()
    return await workspace_navigation(user, db)


class ProjectVisitRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: Literal[
        "project", "protocol", "recording", "record", "document", "editor"
    ] = "project"
    section: Literal[
        "overview",
        "protocols",
        "documents",
        "materials",
        "literature",
        "knowledge",
        "work",
        "meetings",
        "records",
    ] = "overview"
    project_id: UUID | None = None
    lab_uid: str | None = Field(default=None, max_length=128)
    project_uid: str | None = Field(default=None, max_length=128)
    protocol_uid: str | None = Field(default=None, max_length=128)
    protocol_version: str | None = Field(default=None, max_length=64)
    resource_id: UUID | None = None
    record_version: int | None = Field(default=None, ge=1)


def missing():
    return HTTPException(404, "Workspace destination is unavailable")


async def resolve_target(db, user, request, *, follow_successor=True):
    entry = None
    if request.kind == "document":
        if request.resource_id is None:
            raise missing()
        entry, _ = await document_context(db, user, request.resource_id)
        if entry.scope_type != "project":
            return None  # Personal/Lab writing stays in its own space.
        if request.project_id and request.project_id != entry.project_id:
            raise missing()
        project = await db.get(Project, entry.project_id)
    elif request.project_id:
        project = await db.get(Project, request.project_id)
    elif request.lab_uid and request.project_uid:
        project = await db.scalar(
            select(Project)
            .join(Lab, Lab.id == Project.lab_id)
            .where(
                Lab.uid == request.lab_uid,
                Project.uid == request.project_uid,
            )
        )
    else:
        raise missing()
    if project is None or project.deleted_at is not None:
        raise missing()
    lab = await db.get(Lab, project.lab_id)
    if (
        lab is None
        or (request.lab_uid and request.lab_uid != lab.uid)
        or (request.project_uid and request.project_uid != project.uid)
    ):
        raise missing()
    if config.is_single_lab and lab.uid != config.SINGLE_LAB_UID:
        raise missing()
    await check_user_permission(db, project, user, action="read_project")
    params = {"labUid": lab.uid, "projectUid": project.uid}
    target = {
        "kind": request.kind,
        "title": None,
        "route": {"name": "project-overview", "params": params},
    }
    if entry:
        target.update(
            title=entry.title,
            route={
                "name": "research-document-detail",
                "params": {"documentId": str(entry.id)},
            },
        )
    elif request.kind == "project":
        if request.section in {"documents", "materials", "meetings", "records"}:
            await _scope_context(
                db,
                user,
                scope_type=ResearchLogScope.PROJECT,
                lab_id=lab.id,
                project_id=project.id,
                capability="log.read",
            )
        if request.section == "work":
            from app.services.project_work import project_context, work_context

            await project_context(db, user, project.id)
            if request.resource_id:
                task, work, scope = await work_context(db, user, request.resource_id)
                if scope.id != project.id:
                    raise missing()
                if (
                    follow_successor
                    and task.status == "completed"
                    and work.next_work_id
                ):
                    successor = await db.get(ResearchTask, work.next_work_id)
                    if (
                        successor
                        and not successor.archived_at
                        and successor.project_id == project.id
                    ):
                        task = successor
                target["title"] = task.title
                target["finished"] = task.status in {"completed", "cancelled"}
                target["route"]["query"] = {"item": str(task.id)}
        if request.section in {"knowledge", "literature"}:
            # Use the same scope gate as the Knowledge listing.
            from app.services.knowledge import resolve_scope

            await resolve_scope(
                db,
                user,
                scope_type=OwnerScope.PROJECT,
                lab_id=lab.id,
                project_id=project.id,
                capability="knowledge.read",
            )
        target["route"]["name"] = f"project-{request.section}"
        target["section"] = request.section
    else:
        protocol = await db.scalar(
            select(Protocol).where(
                Protocol.project_id == project.id,
                Protocol.uid == request.protocol_uid,
                Protocol.deleted_at.is_(None),
            )
        )
        if protocol is None:
            raise missing()
        await check_user_permission(
            db, project, user, action="read_protocol", protocol=protocol
        )
        target.update(
            title=protocol.name,
            protocol_id=str(protocol.id),
            protocol_version=protocol.latest_version,
        )
        params = {**params, "protocolUid": protocol.uid}
        target["route"] = {"name": "protocol-detail", "params": params}
        if request.kind == "recording":
            await check_user_permission(
                db, project, user, action="create_record", protocol=protocol
            )
            # The browser may attach its own matching draft; never resume someone else's device draft.
        elif request.kind == "editor":
            await check_user_permission(
                db, project, user, action="update_protocol", protocol=protocol
            )
            version = request.protocol_version or protocol.latest_version
            if not await db.scalar(
                select(ProtocolVersion.id).where(
                    ProtocolVersion.protocol_id == protocol.id,
                    ProtocolVersion.version == version,
                )
            ):
                raise missing()
            target["route"] = {
                "name": "protocol-editor",
                "params": {**params, "protocolVersion": version},
            }
        elif request.kind == "record":
            record = await db.scalar(
                select(Record).where(
                    Record.id == request.resource_id,
                    Record.version == request.record_version,
                    Record.protocol_id == protocol.id,
                    Record.deleted_at.is_(None),
                )
            )
            if record is None:
                raise missing()
            await check_user_permission(
                db,
                project,
                user,
                action="read_record",
                protocol=protocol,
                record=record,
            )
            target["record_number"] = record.number
            target["route"] = {
                "name": "protocol-record-report",
                "params": {
                    **params,
                    "protocolVersion": record.protocol_version,
                    "recordId": str(record.id),
                    "recordVersion": str(record.version),
                },
            }
    return project, lab, target


@router.post("/project-visits")
async def capture_project_visit(
    params: ProjectVisitRequest, current_user: CurrentUser, db_session: DBSession
):
    resolved = await resolve_target(db_session, current_user, params)
    if resolved is None:
        return {"recorded": False}
    project, lab, target = resolved
    # Store identifiers only, not names, form data, query strings or authorization decisions.
    stored = params.model_copy(
        update={"project_id": project.id, "lab_uid": None, "project_uid": None}
    ).model_dump(mode="json", exclude_none=True)
    visited_at = await db_session.scalar(
        insert(ProjectVisit)
        .values(
            user_id=current_user.id,
            project_id=project.id,
            target=stored,
            visited_at=func.clock_timestamp(),
        )
        .on_conflict_do_update(
            index_elements=[ProjectVisit.user_id, ProjectVisit.project_id],
            set_={"target": stored, "visited_at": func.clock_timestamp()},
        )
        .returning(ProjectVisit.visited_at)
    )
    keep = (
        select(ProjectVisit.project_id)
        .where(ProjectVisit.user_id == current_user.id)
        .order_by(ProjectVisit.visited_at.desc(), ProjectVisit.project_id)
        .limit(50)
    )
    await db_session.execute(
        delete(ProjectVisit).where(
            ProjectVisit.user_id == current_user.id,
            ProjectVisit.project_id.not_in(keep),
        )
    )
    summary = {
        "id": str(project.id),
        "uid": project.uid,
        "name": project.name,
        "lab_uid": lab.uid,
        "lab_name": lab.name,
        "target": target,
        "visited_at": visited_at,
        "pinned_id": None,
    }
    await db_session.commit()
    return {"recorded": True, "project": summary}


@router.get("/recent-projects")
async def recent_projects(current_user: CurrentUser, db_session: DBSession):
    visits = (
        await db_session.scalars(
            select(ProjectVisit)
            .where(ProjectVisit.user_id == current_user.id)
            .order_by(ProjectVisit.visited_at.desc(), ProjectVisit.project_id)
        )
    ).all()
    pins = (
        await db_session.scalars(
            select(PinnedItem)
            .where(
                PinnedItem.user_id == current_user.id,
                PinnedItem.resource_type == PinnedResourceType.PROJECT,
            )
            .order_by(PinnedItem.sort_order, PinnedItem.id)
        )
    ).all()
    visit_map = {row.project_id: row for row in visits}
    pin_map = {row.resource_id: row for row in pins}
    ids = list(
        dict.fromkeys(
            [row.resource_id for row in pins] + [row.project_id for row in visits]
        )
    )
    items = []
    for project_id in ids:
        try:
            project, lab, _ = await resolve_target(
                db_session, current_user, ProjectVisitRequest(project_id=project_id)
            )
        except HTTPException as exc:
            if exc.status_code not in {400, 403, 404}:
                raise
            continue
        visit = visit_map.get(project_id)
        target = None
        if visit:
            try:
                resolved = await resolve_target(
                    db_session,
                    current_user,
                    ProjectVisitRequest.model_validate(visit.target),
                )
                target = resolved[2] if resolved else None
            except HTTPException as exc:
                if exc.status_code not in {400, 403, 404}:
                    raise
                # Keep the authorized project, but never return revoked asset names or links.
        pin = pin_map.get(project_id)
        items.append(
            {
                "id": str(project.id),
                "uid": project.uid,
                "name": project.name,
                "lab_uid": lab.uid,
                "lab_name": lab.name,
                "visited_at": visit.visited_at if visit else None,
                "pinned_id": pin.id if pin else None,
                "target": target,
            }
        )
    return {"items": items}


def _recent_work(user_id, *, participating=False):
    latest = func.max(ResearchEvent.created_at)
    query = (
        select(ResearchTask.id, ResearchTask.project_id, latest.label("edited_at"))
        .join(ProjectWork, ProjectWork.task_id == ResearchTask.id)
        .join(ResearchEvent, ResearchEvent.task_id == ResearchTask.id)
        .where(
            ResearchEvent.actor_user_id == user_id,
            ResearchEvent.kind.like("work.%"),
            ResearchTask.archived_at.is_(None),
            ResearchTask.status.not_in(["completed", "cancelled"]),
        )
    )
    if participating:
        # Check the current project identity, never the event snapshot or name.
        # Apply before LIMIT so bulk delegation cannot crowd out personal work.
        query = query.outerjoin(
            ProjectPerson,
            (ProjectPerson.project_id == ResearchTask.project_id)
            & (ProjectPerson.user_id == user_id),
        ).where(
            or_(
                ProjectWork.assignee_person_id == ProjectPerson.id,
                func.jsonb_exists(
                    cast(ProjectWork.collaborator_person_ids, JSONB),
                    cast(ProjectPerson.id, Text),
                ),
                # Older rows stored account IDs rather than project people.
                ProjectWork.assignee_person_id.is_(None)
                & (ProjectWork.assignee_user_id == user_id),
                cast(ProjectWork.collaborator_ids, JSONB).contains([str(user_id)]),
            )
        )
    return (
        query.group_by(ResearchTask.id, ResearchTask.project_id)
        .order_by(latest.desc(), ResearchTask.id)
        .limit(12)
    )


@router.get("/unfinished-work")
async def unfinished_work(
    current_user: CurrentUser, db_session: DBSession, include_home: bool = False
):
    """Quick access keeps activity history. Home requires an active role as well."""
    recent = (await db_session.execute(_recent_work(current_user.id))).all()
    home = []
    if include_home:
        home = (await db_session.execute(
            _recent_work(current_user.id, participating=True)
        )).all()
    # Replay authorization only once per distinct issue.
    resolved = {}
    for row in [*home, *recent]:
        if row.id in resolved:
            continue
        try:
            project, lab, target = await resolve_target(
                db_session,
                current_user,
                ProjectVisitRequest(
                    project_id=row.project_id, section="work", resource_id=row.id
                ),
                follow_successor=False,
            )
        except HTTPException as exc:
            if exc.status_code not in {400, 403, 404}:
                raise
            continue
        if not target["finished"]:
            resolved[row.id] = {
                "id": str(project.id),
                "uid": project.uid,
                "name": project.name,
                "lab_uid": lab.uid,
                "lab_name": lab.name,
                "target": target,
                "visited_at": row.edited_at,
                "pinned_id": None,
            }
    result = {"items": [resolved[r.id] for r in recent if r.id in resolved]}
    if include_home:
        result["home_items"] = [resolved[r.id] for r in home if r.id in resolved]
    return result


class DraftDestinationsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    protocol_ids: list[UUID] = Field(max_length=50)


@router.post("/draft-destinations")
async def draft_destinations(
    params: DraftDestinationsRequest, current_user: CurrentUser, db_session: DBSession
):
    items = []
    for protocol_id in dict.fromkeys(params.protocol_ids):
        protocol = await db_session.get(Protocol, protocol_id)
        if protocol is None or protocol.deleted_at is not None:
            continue
        try:
            project, lab, target = await resolve_target(
                db_session,
                current_user,
                ProjectVisitRequest(
                    project_id=protocol.project_id,
                    kind="recording",
                    protocol_uid=protocol.uid,
                ),
            )
        except HTTPException as exc:
            if exc.status_code not in {400, 403, 404}:
                raise
            continue
        items.append(
            {
                "id": str(project.id),
                "uid": project.uid,
                "name": project.name,
                "lab_uid": lab.uid,
                "lab_name": lab.name,
                "visited_at": None,
                "pinned_id": None,
                "target": target,
            }
        )
    return {"items": items}
