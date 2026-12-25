"""Project scheduling transactions."""

from datetime import UTC, date, datetime
from uuid import UUID, uuid5

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.services.organization_modules import require_module
from app.database import DBSession
from app.models.project_work import ProjectWork
from app.models.research import ResearchTask
from app.routers.depends import CurrentUser
from app.routers.project_work import append_event, replay, validate_dependencies
from app.services.knowledge import canonical_digest
from app.services.project_work import project_context, work_snapshot
from app.services.project_work_contracts import PUBLIC_STATES

router = APIRouter(tags=["work-planning"])


def schedule_query(project_id):
    return (
        select(ResearchTask, ProjectWork)
        .join(ProjectWork, ProjectWork.task_id == ResearchTask.id)
        .where(
            ResearchTask.project_id == project_id, ResearchTask.archived_at.is_(None)
        )
        .order_by(ResearchTask.created_at, ResearchTask.id)
    )


@router.get("/project-work/projects/{project_id}/schedule")
async def schedule(project_id: UUID, current_user: CurrentUser, db_session: DBSession):
    await project_context(db_session, current_user, project_id)
    return {
        "items": [
            {
                "id": t.id,
                "title": t.title,
                "work_number": t.work_number,
                "kind": w.kind,
                "revision": t.revision,
                "state": PUBLIC_STATES[t.status],
                "created_at": t.created_at,
                "updated_at": t.updated_at,
                "assignee_user_id": w.assignee_user_id,
                "assignee_person_id": w.assignee_person_id,
                "collaborator_ids": w.collaborator_ids,
                "collaborator_person_ids": w.collaborator_person_ids,
                "planned_start": w.planned_start,
                "planned_end": w.planned_end,
                "dependency_ids": w.dependency_ids,
            }
            for t, w in await db_session.execute(schedule_query(project_id))
        ]
    }


class ScheduleChange(BaseModel):
    id: UUID
    revision: int = Field(ge=1)
    start: date | None
    end: date | None
    dependencies: list[UUID] = Field(max_length=50)


class ScheduleChanges(BaseModel):
    request_id: UUID
    changes: list[ScheduleChange] = Field(min_length=1, max_length=1000)


@router.patch("/project-work/projects/{project_id}/schedule")
async def reschedule(
    project_id: UUID,
    data: ScheduleChanges,
    current_user: CurrentUser,
    db_session: DBSession,
):
    project = await project_context(db_session, current_user, project_id, write=True, lock=True)
    await require_module(db_session, project.lab_id, "work")
    changes = {x.id: x for x in data.changes}
    if len(changes) != len(data.changes):
        raise HTTPException(422, "Duplicate work item")
    rows = dict(
        (t.id, (t, w))
        for t, w in await db_session.execute(
            schedule_query(project_id).where(ResearchTask.id.in_(changes))
        )
    )
    if rows.keys() != changes.keys():
        raise HTTPException(404, "Work item unavailable in this project")
    digest = canonical_digest(data.model_dump(mode="json"))
    for change in data.changes:
        task, work = rows[change.id]
        receipt = uuid5(data.request_id, str(task.id))
        if await replay(db_session, current_user, receipt, task.id, digest):
            continue
        if change.revision != task.revision:
            raise HTTPException(
                409, "Schedule changed. Refresh the plan and review it again"
            )
        if (change.start and change.end and change.end < change.start) or len(
            set(change.dependencies)
        ) != len(change.dependencies):
            raise HTTPException(422, "Invalid dates or duplicate dependencies")
        dependencies = [str(identity) for identity in change.dependencies]
        if dependencies != work.dependency_ids:
            await validate_dependencies(
                db_session,
                project_id,
                task.id,
                PUBLIC_STATES[task.status],
                change.dependencies,
            )
        work.planned_start, work.planned_end = change.start, change.end
        work.dependency_ids = dependencies
        task.revision += 1
        task.updated_at = datetime.now(UTC)
        await append_event(
            db_session,
            current_user,
            task,
            "updated",
            {
                "snapshot": work_snapshot(task, work),
                "reason": "Schedule updated",
                "state_changed": False,
                "request_digest": digest,
            },
            receipt,
        )
    await db_session.commit()
    return {"count": len(changes)}
