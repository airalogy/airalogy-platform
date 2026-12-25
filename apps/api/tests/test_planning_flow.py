import asyncio
import os
from uuid import uuid4
from unittest.mock import AsyncMock, patch
import httpx
from fastapi import FastAPI
import pytest
from app.database import get_db_session
from app.routers import (
    project_work,
    records,
    work_planning,
    recording_drafts,
    organization_procurement,
    workspace,
)
from app.routers.depends import create_access_token
from tests.test_record_analysis_postgres import database, seed_analysis
from tests.test_project_work import draft

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)


def test_schedule_purchase_draft_and_versioned_record():
    async def run():
        async with database() as sessions:
            s = await seed_analysis(sessions)
            app = FastAPI()
            for router in (
                work_planning.router,
                organization_procurement.router,
                workspace.router,
                recording_drafts.router,
                project_work.router,
                records.router,
            ):
                app.include_router(router)

            async def session():
                async with sessions() as db:
                    yield db

            app.dependency_overrides[get_db_session] = session
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://test"
            ) as http:

                async def call(method, path, user, code=200, **kwargs):
                    response = await http.request(
                        method,
                        path,
                        headers={"Auth-Token": create_access_token(user)},
                        **kwargs,
                    )
                    assert response.status_code == code, response.text
                    return response.json()

                p = "/organization-procurement/" + str(s.lab.id)
                req = dict(id=str(uuid4()), item="Notebook", quantity="2 boxes")
                await call("POST", p, s.analyst, json=req)
                await call("POST", p, s.analyst, json=req)
                await call("GET", p, s.outsider, 403)
                path = p + "/" + req["id"]

                def action(a, v):
                    return dict(action=a, revision=v, request_id=str(uuid4()))

                async def claim(user):
                    return await http.post(
                        path,
                        headers={"Auth-Token": create_access_token(user)},
                        json=action("claim", 1),
                    )

                results = await asyncio.gather(claim(s.analyst), claim(s.recorder))
                assert sorted(r.status_code for r in results) == [200, 409]
                winner, other = (
                    (s.analyst, s.recorder)
                    if results[0].status_code == 200
                    else (s.recorder, s.analyst)
                )
                await call("POST", path, other, 403, json=action("order", 2))
                await call("POST", path, winner, json=action("order", 2))
                receipt = action("receive", 3)
                await call("POST", path, winner, json=receipt)
                await call("POST", path, winner, json=receipt)
                assert (await call("GET", p, s.owner))["items"][0][
                    "state"
                ] == "received"
                d = "/recording-drafts/" + str(s.protocol.id) + "/test-key"
                content = dict(data={"v": 1}, scope={"version": "1.0.0"}, timestamp=1796112000000)
                await call("PUT", d, s.owner, json=dict(revision=0, content=content))
                await call(
                    "PUT",
                    d,
                    s.owner,
                    409,
                    json=dict(revision=0, content={**content, "timestamp": 2}),
                )
                assert not (await call("GET", "/recording-drafts", s.analyst))["items"]
                assert (
                    "data"
                    not in (await call("GET", "/recording-drafts", s.owner))["items"][0]
                )
                assert (
                    await call(
                        "GET",
                        "/recording-drafts?protocol_id=" + str(s.protocol.id),
                        s.owner,
                    )
                )["items"][0]["data"] == {"v": 1}
                await call("PUT", d, s.owner, json=dict(revision=1, content=None))
                await call(
                    "PUT", d, s.owner, 409, json=dict(revision=1, content=content)
                )
                await call(
                    "PUT", d, s.outsider, 403, json=dict(revision=0, content=content)
                )
                plan = dict(
                    kind="protocol",
                    id=str(s.protocol.id),
                    version=s.protocol.latest_version,
                )
                items = []
                for title in ("First", "Second"):
                    items.append(
                        await call(
                            "POST",
                            "/project-work",
                            s.owner,
                            json=draft(
                                s.project,
                                title=title,
                                kind="task" if title == "First" else "milestone",
                                planned_protocol=plan,
                            ),
                        )
                    )
                a, b = [r["id"] for r in items]
                schedule = "/project-work/projects/" + str(s.project.id) + "/schedule"
                await call("GET", schedule, s.outsider, 403)
                changes = [
                    dict(
                        id=i,
                        revision=1,
                        start="2026-12-01",
                        end="2026-12-02",
                        dependencies=[a] if i == b else [],
                    )
                    for i in [a, b]
                ]
                batch = dict(request_id=str(uuid4()), changes=changes)
                await call("PATCH", schedule, s.owner, json=batch)
                await call("PATCH", schedule, s.owner, json=batch)
                stale = [{**r, "revision": 2, "end": "2026-12-03"} for r in changes]
                await call(
                    "PATCH",
                    schedule,
                    s.owner,
                    409,
                    json=dict(request_id=str(uuid4()), changes=[stale[0], changes[1]]),
                )
                await call(
                    "PATCH",
                    schedule,
                    s.owner,
                    422,
                    json=dict(
                        request_id=str(uuid4()),
                        changes=[{**stale[0], "dependencies": [b]}],
                    ),
                )
                assert all(
                    r["planned_end"] == "2026-12-02" and r["revision"] == 2
                    for r in (await call("GET", schedule, s.owner))["items"]
                )
                created = []
                async with sessions() as db:
                    from app.models.protocol import Protocol

                    proto = await db.get(Protocol, s.protocol.id)
                    proto.latest_version = "2.0.0"
                    await db.commit()
                with (
                    patch.object(records, "prepare_protocol_package", new=AsyncMock()),
                    patch.object(
                        records,
                        "protocol_exec",
                        new=AsyncMock(return_value={"success": True, "data": {}}),
                    ),
                ):
                    path = "/protocols/" + str(s.protocol.id) + "/records"
                    for item in items:
                        body = dict(
                            step={},
                            check={},
                            var={"value": 2},
                            report="",
                            work_draft_key="same-key",
                            project_work_id=item["id"],
                            protocol_version="1.0.0",
                        )
                        record = await call("POST", path, s.owner, json=body)
                        assert record["protocol_version"] == "1.0.0"
                        assert (await call("POST", path, s.owner, json=body))[
                            "id"
                        ] == record["id"]
                        await call(
                            "POST",
                            path,
                            s.owner,
                            409,
                            json={**body, "var": {"value": 4}},
                        )
                        await call(
                            "POST",
                            path,
                            s.owner,
                            409,
                            json={
                                **body,
                                "work_draft_key": "changed",
                                "protocol_version": "2.0.0",
                            },
                        )
                        detail = await call(
                            "GET", "/project-work/" + item["id"], s.owner
                        )
                        assert detail["recordings"][0]["id"] == record["id"]
                        created.append(record["id"])
                    assert created[0] != created[1]
                successor = draft(
                    s.project, title="Follow-up", follow_from=a, source_revision=2
                )
                await call("POST", "/project-work", s.owner, json=successor)
                await call("POST", "/project-work", s.owner, json=successor)
                parent = await call("GET", "/project-work/" + a, s.owner)
                assert parent["next_work_id"] == successor["id"]
                from app.routers.workspace import resolve_target, ProjectVisitRequest

                async with sessions() as db:
                    _, _, dest = await resolve_target(
                        db,
                        s.owner,
                        ProjectVisitRequest(
                            project_id=s.project.id,
                            kind="project",
                            section="work",
                            resource_id=a,
                        ),
                    )
                    assert (
                        dest["route"]["query"]["item"] == a and dest["title"] == "First"
                    )
                assert (
                    parent["next_work_title"] == "Follow-up" and parent["revision"] == 3
                )
                assert parent["planned_end"] == "2026-12-02"
                other = {**successor, "id": str(uuid4())}
                await call("POST", "/project-work", s.owner, 409, json=other)
                await call("GET", "/project-work/" + other["id"], s.owner, 404)

                partial = [
                    {**stale[0], "revision": parent["revision"], "start": None},
                    {**stale[1], "end": None},
                ]
                await call(
                    "PATCH",
                    schedule,
                    s.owner,
                    json=dict(request_id=str(uuid4()), changes=partial),
                )
                saved = {
                    r["id"]: r for r in (await call("GET", schedule, s.owner))["items"]
                }
                assert saved[a]["kind"] == "task"
                assert saved[a]["planned_start"] is None
                assert saved[a]["planned_end"] == "2026-12-03"
                assert saved[b]["kind"] == "milestone"
                assert saved[b]["planned_start"] == "2026-12-01"
                assert saved[b]["planned_end"] is None
                assert saved[b]["dependency_ids"] == [a]

    asyncio.run(run())
