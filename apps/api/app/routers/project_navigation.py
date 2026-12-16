from typing import Annotated, Literal, get_args
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator

from app.database import DBSession
from app.models.lab import LabRole, LabUser
from app.models.project import Project, ProjectNavigationDefault, ProjectNavigationPreference
from app.routers.depends import CurrentUser
from app.routers.permission import check_user_permission, conceal_read_denial

router = APIRouter(tags=["projects"])

Tab = Literal[
    "project-overview", "project-protocols", "project-documents", "project-work",
    "project-research", "project-literature",
    "project-meetings", "project-members", "project-materials", "project-knowledge",
    "project-inventory", "project-analysis", "project-operations", "project-workflows",
    "project-scenarios", "project-records",
]
Layout = Annotated[list[Tab], Field(max_length=len(get_args(Tab)))]


class NavigationChange(BaseModel):
    pinned: Layout | None
    previous: Layout | None

    @field_validator("pinned", "previous")
    @classmethod
    def unique_tabs(cls, tabs):
        if tabs is not None and len(tabs) != len(set(tabs)):
            raise ValueError("A navigation tab may only appear once")
        return tabs


async def accessible_project(db, project_id, user, *, lock=False):
    project = await Project.find_by(db, [Project.id == project_id, Project.deleted_at.is_(None)], with_for_update=lock)
    if project is None:
        raise HTTPException(404, "Project not found")
    with conceal_read_denial("Project"):
        await check_user_permission(db, project, user, "read_project")
    return project


async def can_edit_default(db, project, user):
    if await LabUser.exists(db, [
        LabUser.lab_id == project.lab_id, LabUser.user_id == user.id,
        LabUser.role.in_([LabRole.OWNER, LabRole.MANAGER]),
    ]):
        return True
    try:
        await check_user_permission(db, project, user, "set_role_other")
    except HTTPException as exc:
        if exc.status_code in (400, 403):
            return False
        raise
    return True


@router.get("/{project_id}/navigation")
async def get_navigation(project_id: UUID, current_user: CurrentUser, db_session: DBSession):
    project = await accessible_project(db_session, project_id, current_user)
    shared = await db_session.get(ProjectNavigationDefault, project_id)
    personal = await db_session.get(ProjectNavigationPreference, (project_id, current_user.id))
    return {
        "default": shared.pinned if shared else None,
        "personal": personal.pinned if personal else None,
        "can_edit_default": await can_edit_default(db_session, project, current_user),
    }


@router.put("/{project_id}/navigation/{scope}")
async def save_navigation(
    project_id: UUID, scope: Literal["default", "personal"], params: NavigationChange,
    current_user: CurrentUser, db_session: DBSession,
):
    # Serialize inserts as well as updates, including the first preference for this project.
    project = await accessible_project(db_session, project_id, current_user, lock=True)
    if scope == "default":
        if not await can_edit_default(db_session, project, current_user):
            raise HTTPException(403, "Project administrator permission required")
        model = ProjectNavigationDefault
        key = {"project_id": project_id}
    else:
        model = ProjectNavigationPreference
        key = {"project_id": project_id, "user_id": current_user.id}

    row = await db_session.get(model, key)
    current = row.pinned if row else None
    if current != params.previous and current != params.pinned:
        raise HTTPException(409, "Navigation changed since it was opened")
    if params.pinned is None:
        if row:
            await db_session.delete(row)
    elif row:
        row.pinned = params.pinned
    else:
        db_session.add(model(**key, pinned=params.pinned))
    await db_session.commit()
    return {"pinned": params.pinned}
