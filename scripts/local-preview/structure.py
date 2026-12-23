"""A small closed schema, never a general database dump or arbitrary SQL."""
from collections import Counter
from datetime import date
from secrets import token_hex
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Index = Annotated[int, Field(gt=0)]
UnitKind = Literal["department", "research_group", "core_facility", "project_team", "committee", "other"]
State = Literal["draft", "active", "paused", "on_hold", "review_required", "completed", "cancelled"]
Kind = Literal["requirement", "task", "bug", "milestone"]
Priority = Literal["low", "normal", "high", "urgent"]


class Structure(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, hide_input_in_errors=True)
    version: Literal[1]
    day: date
    members: list[int] = Field(max_length=5000)
    units: list[tuple[Index | None, UnitKind]] = Field(max_length=2000)
    unit_members: list[tuple[Index, Index, bool]]
    projects: list[tuple[Index | None, Index | None, int, bool, bool]] = Field(max_length=5000)
    project_members: list[tuple[Index, Index, int]]
    unit_projects: list[tuple[Index, Index, int]]
    items: list[tuple[Index, Index | None, State, Kind, Priority, AwareDatetime, AwareDatetime, date | None, date | None]] = Field(max_length=50000)

    def check(self):
        # Validate positional references before starting any services.
        if any(role not in (1, 2, 3) for role in self.members) or any(
            project[2] not in (1, 2) for project in self.projects
        ):
            raise ValueError("invalid role or project type")
        if any(role not in (1,20,30,35,37,40,45,50,55,60,65,68,69,70,71)
               for _, _, role in self.project_members + self.unit_projects):
            raise ValueError("invalid project role")
        for rows in (self.units, self.projects):
            for index in range(1, len(rows) + 1):
                seen = set()
                while index:
                    if index in seen or index > len(rows) or len(seen) >= 32:
                        raise ValueError("invalid hierarchy")
                    seen.add(index)
                    index = rows[index - 1][0]
        if any(unit and unit > len(self.units) for _, unit, *_ in self.projects):
            raise ValueError("invalid project unit")
        for edges, left, right in (
            (self.unit_members, self.units, self.members),
            (self.project_members, self.projects, self.members),
            (self.unit_projects, self.units, self.projects),
        ):
            if any(a > len(left) or b > len(right) for a, b, _ in edges):
                raise ValueError("invalid membership")
        for project, member, *_ in self.items:
            if project > len(self.projects) or (member and member > len(self.members)):
                raise ValueError("invalid assignment")


async def populate(data: Structure, private=None, password=None):
    from app.config import config
    from app.database import sessionmanager
    from app.models.group import Group, GroupProject, GroupUser
    from app.models.lab import Lab, LabRole, LabUser
    from app.models.project import Project, ProjectRole, ProjectType, ProjectUser
    from app.models.project_work import ProjectWork, WorkCounter
    from app.models.research import ResearchEvent, ResearchTask
    from app.models.user import User
    from app.routers.dev_fixtures import DEV_ACCOUNTS, DEV_LAB_UID, get_or_create_user
    from app.services.project_work import work_snapshot
    from app.services.project_work_contracts import PUBLIC_STATES

    if not config.LOCAL_PREVIEW:
        raise ValueError("local preview required")
    async with sessionmanager.session() as db, db.begin():
        # The development owner is extra. It never impersonates a real member.
        if private:
            if not config.private_preview or not password:
                raise ValueError("private database and local password required")
            owner = User(username="dev_owner", name="Local Preview", email="preview@example.invalid",
                         password=password, api_key_iv=token_hex(16))
            db.add(owner)
            await db.flush()
        else:
            owner = await get_or_create_user(db, DEV_ACCOUNTS[0])
        name, kind, description = private.organization if private else (config.SINGLE_ORGANIZATION_NAME, "company", "")
        lab = Lab(uid=DEV_LAB_UID, name=name, description=description,
                  organization_type=kind, create_user_id=owner.id,
                  users_count=len(data.members) + 1, projects_count=len(data.projects),
                  groups_count=len(data.units))
        db.add(lab)
        await db.flush()
        db.add(LabUser(lab_id=lab.id, user_id=owner.id, role=LabRole.OWNER, create_user_id=owner.id))
        users = {}
        # No imported account can log in. Only local quick-start accounts can.
        disabled = User(password=token_hex(24)).password_hash
        for i in range(1, len(data.members) + 1):
            users[i] = uuid4()
            db.add(User(id=users[i], username=f"sample_{i}", name=private.names[i-1][0] if private else f"成员 {i:03}",
                        email=f"sample{i}@example.invalid", password_hash=disabled, api_key_iv=token_hex(16)))
        await db.flush()
        for i, role in enumerate(data.members, 1):
            db.add(LabUser(lab_id=lab.id, user_id=users[i], role=LabRole(role),
                           alias=private.names[i-1][1] if private else None, create_user_id=owner.id))

        units = {}
        for i, (_, kind) in enumerate(data.units, 1):
            units[i] = Group(uid=f"unit_{i}", name=private.unit_names[i-1] if private else f"部门 {i:02}", lab_id=lab.id,
                             unit_type=kind, create_user_id=owner.id, users_count=0, projects_count=0)
            db.add(units[i])
        await db.flush()
        for i, (parent, _) in enumerate(data.units, 1):
            if parent:
                units[i].parent_group_id = units[parent].id
        for unit, member, manager in data.unit_members:
            units[unit].users_count += 1
            db.add(GroupUser(group_id=units[unit].id, user_id=users[member],
                             membership_role="manager" if manager else "member", create_user_id=owner.id))

        projects = {}
        for i, (_, unit, kind, readable, inherit) in enumerate(data.projects, 1):
            projects[i] = Project(id=uuid4(), uid=f"sample_{i}", name=f"示例项目 {i:03}", lab_id=lab.id,
                                  responsible_unit_id=units[unit].id if unit else None, type=ProjectType(kind),
                                  organization_readable=readable, inherit_permissions=inherit,
                                  create_user_id=owner.id)
            if private:
                p = projects[i]
                p.uid = f"local_{i}"
                p.name, p.description, p.created_at, p.updated_at, _ = private.project_info[i-1]
            db.add(projects[i])
        await db.flush()
        for i, (parent, *_) in enumerate(data.projects, 1):
            if parent:
                projects[i].parent_project_id = projects[parent].id
            db.add(ProjectUser(project_id=projects[i].id, user_id=owner.id, role=ProjectRole.OWNER, create_user_id=owner.id))
        for project, member, role in data.project_members:
            db.add(ProjectUser(project_id=projects[project].id, user_id=users[member],
                               role=ProjectRole(role), create_user_id=owner.id))
        for unit, project, role in data.unit_projects:
            units[unit].projects_count += 1
            db.add(GroupProject(group_id=units[unit].id, project_id=projects[project].id,
                                role=ProjectRole(role), create_user_id=owner.id))

        counts = Counter()
        if private:
            counts.update({i: info[-1] for i, info in enumerate(private.project_info, 1) if info[-1]})
        details = []
        for project, member, state, kind, priority, created, updated, start, end in data.items:
            if state not in PUBLIC_STATES:
                raise ValueError("unsupported state on this branch")
            row = private.content[len(details)] if private else None
            number = row.number if row else counts[project] + 1
            counts[project] = max(counts[project], number)
            task = ResearchTask(id=uuid4(), project_id=projects[project].id, lab_id=lab.id, work_number=number,
                                title=f"示例事项 {number:03}", goal="本地预览内容", success_criteria=["完成示例检查"],
                                owner_user_id=owner.id, created_by_user_id=owner.id, revision=1, status=state,
                                created_at=created, updated_at=updated, completed_at=updated if state == "completed" else None)
            detail = ProjectWork(task_id=task.id, kind=kind, priority=priority, evidence=[],
                                 assignee_user_id=users.get(member), planned_start=start, planned_end=end,
                                 blocker="等待确认" if state == "paused" else "", create_digest=token_hex(32))
            if row:
                task.title, task.goal, task.success_criteria = row.title, row.goal, row.criteria
                task.owner_user_id = users.get(row.owner, owner.id)
                task.created_by_user_id = users.get(row.creator, owner.id)
                task.revision, task.completed_at = row.revision, row.completed_at
                detail.deadline_note, detail.plan_week, detail.long_term = row.deadline_note, row.plan_week, row.long_term
                detail.blocker, detail.next_step = row.blocker, row.next_step
            db.add(task)
            details.append((task, detail))
        await db.flush()
        if private:
            from private_data import add_work
            await add_work(db, private, projects, users, owner, details)
        db.add_all([detail for _, detail in details])
        for i, count in counts.items():
            db.add(WorkCounter(project_id=projects[i].id, last_number=count))
        await db.flush()
        if private:
            return
        for task, detail in details:
            db.add(ResearchEvent(task_id=task.id, kind="work.created", created_at=task.created_at,
                                 actor_user_id=owner.id, payload={"snapshot": work_snapshot(task, detail)}))
