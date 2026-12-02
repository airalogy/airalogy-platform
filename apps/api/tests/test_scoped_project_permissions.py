"""Protocol revision and record submission can be delegated independently."""

import asyncio
import os
from uuid import UUID, uuid4

import pytest
from app.config import config
from app.models.group import Group, GroupProject, GroupUser
from app.models.project import ProjectRole, ProjectUser
from app.routers import access
from app.routers.permission import check_user_permission
from app.routers.project_guests import person_projects
from fastapi import HTTPException
from sqlalchemy import update

from tests.test_record_analysis_postgres import database, seed_analysis

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)


@pytest.mark.parametrize("structure", ["flat", "structured"])
def test_project_protocol_permissions_and_directory(monkeypatch, structure):
    asyncio.run(exercise(monkeypatch, structure))


async def exercise(monkeypatch, structure):
    async with database() as sessions:
        seed = await seed_analysis(sessions)
        monkeypatch.setattr(config, "DEPLOYMENT_MODE", "single_organization")
        monkeypatch.setattr(config, "SINGLE_LAB_UID", seed.lab.uid)
        monkeypatch.setattr(config, "LAB_STRUCTURE_MODE", structure)
        async with sessions() as db:
            actor = seed.analyst
            actions = (
                "read_protocol",
                "update_protocol",
                "create_record",
                "update_project",
                "set_role_other",
            )

            async def allowed():
                effective = []
                for action in actions:
                    try:
                        await check_user_permission(
                            db,
                            seed.project,
                            actor,
                            action,
                            protocol=seed.protocol if action in actions[:3] else None,
                        )
                    except HTTPException as error:
                        assert error.status_code in (400, 403)
                    else:
                        effective.append(action)
                return effective

            for role, expected in (
                (ProjectRole.PROTOCOL_READER, actions[:1]),
                (ProjectRole.PROTOCOL_AUTHOR_RECORDER, actions[:3]),
                (ProjectRole.PROTOCOL_RECORDER, (actions[0], actions[2])),
                (ProjectRole.PROTOCOL_AUTHOR, actions[:2]),
            ):
                await db.execute(
                    update(ProjectUser)
                    .where(
                        ProjectUser.project_id == seed.project.id,
                        ProjectUser.user_id == actor.id,
                    )
                    .values(role=role)
                )
                assert await allowed() == list(expected)
                rows = await person_projects(actor.id, seed.owner, db)
                assert rows[0]["protocol_permissions"] == list(expected)

            group = Group(
                uid=uuid4().hex,
                name="Recording team",
                lab_id=seed.lab.id,
                create_user_id=seed.owner.id,
            )
            db.add(group)
            await db.flush()
            db.add(
                GroupUser(
                    group_id=group.id, user_id=actor.id, create_user_id=seed.owner.id
                )
            )
            group_grant = GroupProject(
                group_id=group.id,
                project_id=seed.project.id,
                create_user_id=seed.owner.id,
                role=ProjectRole.PROTOCOL_RECORDER,
            )
            db.add(group_grant)
            await db.flush()
            assert await allowed() == list(actions[:3])
            rows = await person_projects(actor.id, seed.owner, db)
            assert {row["source"] for row in rows} == {"direct", "group"}
            assert all(row["protocol_permissions"] == list(actions[:3]) for row in rows)
            seed.protocol.inherit_permissions = False
            assert await allowed() == []
            seed.protocol.inherit_permissions = True
            await db.delete(group_grant)
            await db.flush()
            assert await allowed() == list(actions[:2])


def test_manager_delegation_uses_current_scope_and_role(monkeypatch):
    asyncio.run(exercise_delegation(monkeypatch))


async def exercise_delegation(monkeypatch):
    monkeypatch.setattr(config, "LAB_STRUCTURE_MODE", "structured")
    async with database() as sessions:
        seed = await seed_analysis(sessions)
        async with sessions() as db:
            target = dict(
                subject_type="user",
                user_id=seed.recorder.id,
                lab_id=seed.lab.id,
                scope_type="project",
                project_id=seed.project.id,
            )
            owner_grant = await access.create_grant(
                access.GrantParams(**target, role_key="project_manager"), seed.owner, db
            )
            gid = UUID(owner_grant["id"])
            await db.execute(
                update(ProjectUser)
                .where(
                    ProjectUser.project_id == seed.project.id,
                    ProjectUser.user_id == seed.analyst.id,
                )
                .values(role=ProjectRole.MANAGER)
            )
            await db.commit()
            with pytest.raises(HTTPException) as downgrade:
                await access.update_grant(
                    gid, access.GrantUpdateParams(role_key="viewer"), seed.analyst, db
                )
            assert downgrade.value.status_code == 403
            await access.revoke_grant(gid, access.RevokeParams(), seed.owner, db)
            with pytest.raises(HTTPException) as repeated:
                await access.revoke_grant(gid, access.RevokeParams(), seed.analyst, db)
            assert repeated.value.status_code == 403
            assert (
                await access.revoke_grant(gid, access.RevokeParams(), seed.owner, db)
            )["revoked_at"]
