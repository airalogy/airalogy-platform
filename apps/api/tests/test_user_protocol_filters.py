"""Project and text filters use the same protocol scope as counts and pagination."""

import asyncio
import os
from uuid import uuid4

import pytest
from app.models.project import ProjectRole, ProjectUser
from app.models.project_group import ProtocolUser
from app.models.protocol import Protocol
from app.routers.users import UserProtocolQueryParams, get_user_protocols
from sqlalchemy import update

from tests.test_record_analysis_postgres import database, seed_analysis

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)


def test_my_protocol_filters_and_page_boundaries():
    asyncio.run(exercise())


async def exercise():
    async with database() as sessions:
        first = await seed_analysis(sessions)
        second = await seed_analysis(sessions, protocol_level=True)
        actor = first.analyst
        async with sessions() as db:
            db.add(ProjectUser(project_id=second.project.id, user_id=actor.id,
                               role=ProjectRole.PROTOCOL_READER, create_user_id=second.owner.id))
            visible = []
            for index in range(12):
                protocol = Protocol(id=uuid4(), project_id=first.project.id,
                                    user_id=first.owner.id, uid=uuid4().hex,
                                    name=f"QC_100% {index}", latest_version="1.0.0")
                db.add(protocol)
                visible.append(protocol.id)
            await db.flush()

            async def query(name=None, **changes):
                args = dict(page=1, page_size=10, sorted_by=None, offset=None,
                            exclude_id=None, include_projects=True)
                return await get_user_protocols(
                    actor.id, actor, db, params=UserProtocolQueryParams(name=name),
                    **(args | changes),
                )

            initial = await query()
            assert initial["total_count"] == 13
            assert {row["id"] for row in initial["projects"]} == {first.project.id}
            assert (await query(project_id=second.project.id))["total_count"] == 0

            db.add(ProtocolUser(protocol_id=second.protocol.id, user_id=actor.id,
                                role=ProjectRole.PROTOCOL_READER, create_user_id=second.owner.id))
            await db.flush()
            scoped = await query("synthetic", project_id=second.project.id)
            assert scoped["total_count"] == 1
            assert {str(p["id"]) for p in scoped["protocols"]} == {str(second.protocol.id)}
            assert {p["id"] for p in scoped["projects"]} == {first.project.id, second.project.id}

            filters = dict(project_id=first.project.id, exclude_id=visible[:2])
            pages = [await query("qc_100%", offset=n, page_size=5, **filters) for n in (0, 5)]
            assert [p["total_count"] for p in pages] == [10, 10]
            assert {str(p["id"]) for page in pages for p in page["protocols"]} == {
                str(item) for item in visible[2:]
            }
            assert (await query("_%"))["total_count"] == 0
            await db.execute(update(ProjectUser).where(
                ProjectUser.project_id == first.project.id, ProjectUser.user_id == actor.id
            ).values(role=ProjectRole.PROTOCOL_READER))
            await db.execute(update(Protocol).where(Protocol.project_id == first.project.id)
                             .values(inherit_permissions=False))
            assert (await query(project_id=first.project.id))["total_count"] == 0
