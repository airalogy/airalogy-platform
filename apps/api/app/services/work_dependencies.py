"""Live, same-project summaries for already authorized work. Never store them in history."""

from uuid import UUID

from sqlalchemy import and_, cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB, array

from app.models.lab import Lab, LabUser
from app.models.project import Project
from app.models.project_person import ProjectPerson
from app.models.project_work import ProjectWork
from app.models.research import ResearchTask
from app.models.user import User
from app.services.browser_paths import project_browser_path
from app.services.project_people import organization_display_name
from app.services.project_work_contracts import PUBLIC_STATES


async def add_work_dependencies(db, items, *, include_dependents=False):
    """Enrich a page, including prerequisites outside the page or assigned to others."""
    if not items:
        return
    # Personal inbox rows do not carry the work detail. Fetch only their edges.
    missing = [UUID(str(item["id"])) for item in items if "dependency_ids" not in item]
    edges = {}
    if missing:
        edges = {
            str(task_id): ids
            for task_id, ids in await db.execute(
                select(ProjectWork.task_id, ProjectWork.dependency_ids)
                .where(ProjectWork.task_id.in_(missing))
            )
        }
    parents = {
        str(item["id"]): item.get("dependency_ids", edges.get(str(item["id"]), []))
        for item in items
    }
    refs = {UUID(parent) for ids in parents.values() for parent in ids}
    if not refs and not include_dependents:
        return
    condition = ResearchTask.id.in_(refs)
    children = {}
    if include_dependents:
        # Fetch a whole inbox page in a single query, even when owners differ.
        children = {(str(item["project_id"]), str(item["id"])): [] for item in items}
        condition = or_(
            condition,
            cast(ProjectWork.dependency_ids, JSONB).has_any(array(list(parents))),
        )
    projects = {UUID(str(item["project_id"])) for item in items}
    query = (
        select(
            ResearchTask.id, ResearchTask.project_id, ResearchTask.title,
            ResearchTask.work_number, ResearchTask.status, ProjectWork.dependency_ids,
            Project.uid, Lab.uid.label("org_uid"),
            func.coalesce(organization_display_name(), ProjectPerson.name).label("owner"),
        )
        .select_from(ResearchTask)
        .join(ProjectWork, ProjectWork.task_id == ResearchTask.id)
        .join(Project, Project.id == ResearchTask.project_id)
        .join(Lab, Lab.id == Project.lab_id)
        .outerjoin(ProjectPerson, and_(
            ProjectPerson.id == ProjectWork.assignee_person_id,
            ProjectPerson.project_id == Project.id,
        ))
        .outerjoin(LabUser, and_(
            LabUser.lab_id == Project.lab_id,
            LabUser.user_id == func.coalesce(ProjectWork.assignee_user_id, ProjectPerson.user_id),
        ))
        .outerjoin(User, User.id == LabUser.user_id)
        .where(
            ResearchTask.project_id.in_(projects), ResearchTask.archived_at.is_(None),
            Project.deleted_at.is_(None), condition,
        )
        .order_by(ResearchTask.work_number, ResearchTask.id)
    )
    summaries = {}
    for row in await db.execute(query):
        summary = {
            "id": str(row.id),
            "work_number": row.work_number,
            "title": row.title,
            "state": PUBLIC_STATES[row.status],
            "assignee_name": row.owner,
            "href": f"{project_browser_path(row.org_uid, row.uid)}/work?item={row.id}",
        }
        summaries[str(row.project_id), str(row.id)] = summary
        if include_dependents:
            for parent in row.dependency_ids:
                targets = children.get((str(row.project_id), parent))
                if targets is not None:
                    targets.append(summary)
    for item in items:
        if include_dependents:
            item["dependents"] = children[str(item["project_id"]), str(item["id"])]
        ids = parents[str(item["id"])]
        if ids:
            # Missing or archived work cannot count as a completed prerequisite.
            item["prerequisites"] = [
                summaries.get((str(item["project_id"]), parent)) for parent in ids
            ]
