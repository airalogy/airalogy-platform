"""Reusable people, with explicit account association and no ACL side effects."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import and_, func, select

from app.models.lab import LabUser
from app.models.project import ProjectUser
from app.models.project_person import ProjectPerson
from app.models.user import User
from app.services.access_control import resolve_structured_access
from app.services.knowledge import canonical_digest
from app.services.project_work import project_context
from app.services.research_runtime import has_research_capability


class PersonContent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    organization: str = Field(default="", max_length=255)
    user_id: UUID | None = None

    @model_validator(mode="after")
    def meaningful_name(self):
        self.name = self.name.strip()
        self.organization = self.organization.strip()
        if not self.name:
            raise ValueError("A person's name is required")
        return self


class PersonCreate(PersonContent):
    id: UUID
    project_id: UUID


class PersonUpdate(PersonContent):
    expected_revision: int = Field(ge=1)


def organization_display_name():
    return func.coalesce(
        func.nullif(func.trim(LabUser.alias), ""),
        func.nullif(User.name, ""),
        User.username,
    ).label("display_name")


def organization_accounts(lab_id):
    display_name = organization_display_name()
    return (
        select(User, display_name)
        .join(LabUser, LabUser.user_id == User.id)
        .where(LabUser.lab_id == lab_id)
        .order_by(display_name, User.username, User.id)
    )


async def organization_names(db, lab_id, user_ids):
    if not user_ids:
        return {}
    rows = await db.execute(organization_accounts(lab_id).where(User.id.in_(user_ids)))
    return {user.id: display_name for user, display_name in rows}


def person_view(person):
    return {
        key: getattr(person, key)
        for key in ("id", "project_id", "name", "organization", "user_id", "revision")
    }


async def account_people(db, user, project, accounts):
    """Resolve validated accounts under the project write lock, never by name.

    Only materialize a contact when a membership is actually used. In particular,
    listing members and cancelling a draft must not alter the shared directory.
    """
    if not accounts:
        return {}
    rows = await db.scalars(
        select(ProjectPerson).where(
            ProjectPerson.project_id == project.id, ProjectPerson.user_id.in_(accounts)
        ).execution_options(populate_existing=True)
    )
    result = {p.user_id: p for p in rows}
    missing = accounts.keys() - result.keys()
    names = await organization_names(db, project.lab_id, missing)
    for uid in missing:
        member = accounts[uid]
        person = ProjectPerson(
            id=uuid4(),
            project_id=project.id,
            name=names.get(uid) or member.name or member.username,
            organization="",
            user_id=uid,
            created_by_user_id=user.id,
            create_digest=canonical_digest({"member": str(uid), "project": str(project.id)}),
            account_history=[{
                "actor_id": str(user.id), "at": datetime.now(UTC).isoformat(),
                "previous_user_id": None, "user_id": str(uid), "revision": 1,
                "source": "project_member",
            }],
        )
        db.add(person)
        result[uid] = person
    if missing:
        await db.flush()
    return result


async def assign_people(db, user, project, detail, data):
    """Accept old account inputs but store a single person per role."""
    ids = set(data.collaborator_person_ids)
    if data.assignee_person_id:
        ids.add(data.assignee_person_id)
    contacts = {}
    if ids:
        rows = await db.scalars(
            select(ProjectPerson).where(
                ProjectPerson.project_id == project.id, ProjectPerson.id.in_(ids)
            ).execution_options(populate_existing=True)
        )
        contacts = {p.id: p for p in rows}
        if ids != contacts.keys():
            raise HTTPException(422, "Person must belong to this project")
    owner = contacts.get(data.assignee_person_id)
    if owner and data.assignee_user_id and owner.user_id != data.assignee_user_id:
        raise HTTPException(422, "Responsible person and account do not match")
    direct = set(data.collaborator_ids)
    if data.assignee_user_id and not owner:
        direct.add(data.assignee_user_id)
    accounts = {}
    # Preserve former members on unrelated edits, but never bypass the
    # account eligibility check when assigning a linked person to a new role.
    previous = set(detail.collaborator_person_ids or [])
    check = set(direct)
    if owner and owner.user_id and owner.id != detail.assignee_person_id:
        check.add(owner.user_id)
    check.update(contacts[pid].user_id for pid in data.collaborator_person_ids
                 if str(pid) not in previous and contacts[pid].user_id)
    for uid in check:
        member = await db.get(User, uid)
        if not member or not await has_research_capability(
            db, user=member, project=project, capability="log.write"
        ):
            raise HTTPException(422, "Assignees and collaborators need project write access")
        if uid in direct:
            accounts[uid] = member
    resolved = await account_people(db, user, project, accounts)
    owner = owner or resolved.get(data.assignee_user_id)
    others = [resolved[uid] for uid in data.collaborator_ids]
    others.extend(contacts[pid] for pid in data.collaborator_person_ids)
    selected = ([owner] if owner else []) + others
    if len(others) > 50 or len({p.id for p in selected}) != len(selected):
        raise HTTPException(422, "Choose up to 50 distinct collaborators other than the owner")
    detail.assignee_user_id = None
    detail.collaborator_ids = []
    detail.assignee_person_id = owner.id if owner else None
    detail.collaborator_person_ids = [str(p.id) for p in others]
    names = await organization_names(db, project.lab_id, {p.user_id for p in selected if p.user_id})
    detail.people_snapshot = [
        {"id": str(p.id), "name": names.get(p.user_id, p.name), "organization": p.organization}
        for p in selected
    ]


async def show_current_owners(db, items):
    """Batch current names/account projections. Never rewrite event snapshots."""
    keys = {UUID(str(i["assignee_person_id"])) for i in items if i.get("assignee_person_id")}
    if not keys:
        return
    from app.models.project import Project

    rows = await db.execute(
        select(ProjectPerson, organization_display_name())
        .join(Project, Project.id == ProjectPerson.project_id)
        .outerjoin(LabUser, and_(LabUser.user_id == ProjectPerson.user_id, LabUser.lab_id == Project.lab_id))
        .outerjoin(User, User.id == LabUser.user_id)
        .where(ProjectPerson.id.in_(keys))
    )
    owners = {(str(p.project_id), str(p.id)): (p, name or p.name) for p, name in rows}
    for item in items:
        key = (str(item["project_id"]), str(item.get("assignee_person_id")))
        if key in owners:
            person, name = owners[key]
            item["assignee_name"] = name
            item["assignee_user_id"] = str(person.user_id) if person.user_id else None


async def can_manage_accounts(db, user, project):
    from app.routers.permission import check_user_permission

    try:
        await check_user_permission(db, project, user, "update_project")
        return True
    except HTTPException:
        return False


async def require_account_manager(db, user, project):
    if not await can_manage_accounts(db, user, project):
        raise HTTPException(403, "Only project administrators may associate accounts")


async def validate_account(db, project, data, person_id):
    if not data.user_id:
        return
    user = await db.get(User, data.user_id)
    if not user or not await has_research_capability(
        db, user=user, project=project, capability="log.read"
    ):
        raise HTTPException(422, "Account needs current project access")
    existing = await db.scalar(
        select(ProjectPerson).where(
            ProjectPerson.project_id == project.id,
            ProjectPerson.user_id == user.id,
            ProjectPerson.id != person_id,
        )
    )
    if existing:
        raise HTTPException(409, "Account already associated with a project person")


async def list_people(db, user, project_id):
    project = await project_context(db, user, project_id)
    from app.models.project_work import ProjectWork
    from app.models.research import ResearchTask

    # Legacy account-only rows remain readable until their next edit.
    legacy = dict((await db.execute(
        select(ProjectWork.assignee_user_id, func.count())
        .join(ResearchTask, ResearchTask.id == ProjectWork.task_id)
        .where(ResearchTask.project_id == project_id, ResearchTask.archived_at.is_(None),
               ProjectWork.assignee_person_id.is_(None), ProjectWork.assignee_user_id.is_not(None))
        .group_by(ProjectWork.assignee_user_id)
    )).all())
    counts = dict(
        (
            await db.execute(
                select(ProjectWork.assignee_person_id, func.count())
                .join(ResearchTask, ResearchTask.id == ProjectWork.task_id)
                .where(
                    ResearchTask.project_id == project_id,
                    ResearchTask.archived_at.is_(None),
                )
                .group_by(ProjectWork.assignee_person_id)
            )
        ).all()
    )
    # Expand only this project's JSON ID arrays. Keep legacy account IDs and
    # person IDs in separate namespaces even when the UUIDs happen to match.
    def collaborators(column):
        return (
            select(func.json_array_elements_text(column).label("identity"))
            .join_from(ProjectWork, ResearchTask, ResearchTask.id == ProjectWork.task_id)
            .where(ResearchTask.project_id == project_id, ResearchTask.archived_at.is_(None))
            .subquery()
        )

    async def collaborator_counts(column):
        rows = collaborators(column)
        return dict((await db.execute(
            select(rows.c.identity, func.count()).group_by(rows.c.identity)
        )).all())

    involved = await collaborator_counts(ProjectWork.collaborator_person_ids)
    legacy_involved = await collaborator_counts(ProjectWork.collaborator_ids)
    people = (
        await db.scalars(
            select(ProjectPerson)
            .where(ProjectPerson.project_id == project_id)
            .order_by(ProjectPerson.name, ProjectPerson.id)
        )
    ).all()
    linked_ids = [p.user_id for p in people if p.user_id]
    names = await organization_names(db, project.lab_id, linked_ids)
    manage = await can_manage_accounts(db, user, project)
    write = await has_research_capability(db, user=user, project=project, capability="log.write")
    return {
        "can_manage_accounts": manage and write,
        "can_write": write,
        "people": [
            {
                **person_view(p),
                "display_name": names.get(p.user_id, p.name),
                "assigned_count": counts.get(p.id, 0),
                "work_count": counts.get(p.id, 0) + legacy.get(p.user_id, 0),
                "collaboration_count": involved.get(str(p.id), 0) + legacy_involved.get(str(p.user_id), 0),
                "can_edit": write and (manage or (not p.user_id and p.created_by_user_id == user.id)),
            }
            for p in people
        ],
    }


async def team_roster(db, user, project_id):
    project = await project_context(db, user, project_id)
    # Direct project roles have their own paginated, editable list.
    direct_member = (
        select(ProjectUser.id)
        .where(ProjectUser.project_id == project_id, ProjectUser.user_id == User.id)
        .exists()
    )
    candidates = await db.execute(
        organization_accounts(project.lab_id).where(~direct_member)
    )
    additional_members = []
    for account, display_name in candidates.unique():
        access = await resolve_structured_access(
            db, account.id, project.lab_id, project
        )
        if access.allows("read_project") or access.allows("research.read"):
            await account.load_avatar_attachment()
            additional_members.append(
                {
                    "id": account.id,
                    "name": account.name,
                    "username": account.username,
                    "display_name": display_name,
                    "avatar_url": account.avatar_url,
                }
            )
    participants = await db.execute(
        select(ProjectPerson.id, ProjectPerson.name, ProjectPerson.organization)
        .where(ProjectPerson.project_id == project_id, ProjectPerson.user_id.is_(None))
        .order_by(ProjectPerson.name, ProjectPerson.id)
    )
    return {
        "additional_members": additional_members,
        "participants": participants.mappings().all(),
    }


async def create_person(db, user, data):
    project = await project_context(db, user, data.project_id, write=True, lock=True)
    digest = canonical_digest(data.model_dump(mode="json"))
    person = await db.get(ProjectPerson, data.id)
    if person:
        if (
            person.project_id != project.id
            or person.created_by_user_id != user.id
            or person.create_digest != digest
        ):
            raise HTTPException(409, "Person request ID belongs to different content")
        return person_view(person)
    if data.user_id:
        await require_account_manager(db, user, project)
    await validate_account(db, project, data, data.id)
    person = ProjectPerson(
        **data.model_dump(),
        created_by_user_id=user.id,
        create_digest=digest,
        revision=1,
    )
    if data.user_id:
        person.account_history = [
            {
                "actor_id": str(user.id),
                "at": datetime.now(UTC).isoformat(),
                "previous_user_id": None,
                "user_id": str(data.user_id),
                "revision": 1,
            }
        ]
    db.add(person)
    await db.flush()
    return person_view(person)


async def update_person(db, user, identity, data):
    person = await db.get(ProjectPerson, identity)
    if not person:
        raise HTTPException(404, "Person unavailable")
    project = await project_context(db, user, person.project_id, write=True, lock=True)
    await db.refresh(person)
    if person.user_id or data.user_id or user.id != person.created_by_user_id:
        await require_account_manager(db, user, project)
    if person.revision != data.expected_revision:
        # An identical retry does not create another revision.
        if all(
            getattr(person, k) == v
            for k, v in data.model_dump(exclude={"expected_revision"}).items()
        ):
            return person_view(person)
        raise HTTPException(409, "Person changed; refresh before saving")
    if person.user_id != data.user_id:
        person.account_history = [
            *(person.account_history or []),
            {
                "actor_id": str(user.id),
                "at": datetime.now(UTC).isoformat(),
                "previous_user_id": str(person.user_id) if person.user_id else None,
                "user_id": str(data.user_id) if data.user_id else None,
                "revision": person.revision + 1,
            },
        ]
    await validate_account(db, project, data, identity)
    for key, value in data.model_dump(exclude={"expected_revision"}).items():
        setattr(person, key, value)
    person.revision += 1
    await db.flush()
    return person_view(person)
