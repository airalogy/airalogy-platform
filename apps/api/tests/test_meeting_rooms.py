import asyncio
from uuid import uuid4

import httpx
from fastapi import FastAPI

from app.config import config
from app.database import get_db_session
from app.models.lab import LabRole, LabUser
from app.routers import meeting_rooms, meeting_workspace, meetings
from app.routers.depends import create_access_token
from tests.test_meeting_booking import BOOKING, START
from tests.test_meetings import integration
from tests.test_record_analysis_postgres import database, seed_analysis


@integration
def test_room_directory_scope_and_atomic_reservations(monkeypatch):
    async def run():
        async with database() as sessions:
            seed, other = await seed_analysis(sessions), await seed_analysis(sessions)
            async with sessions() as db:
                db.add(
                    LabUser(
                        lab_id=other.lab.id, user_id=seed.owner.id, role=LabRole.MANAGER, create_user_id=other.owner.id
                    )
                )
                await db.commit()

            async def session():
                async with sessions() as db:
                    yield db

            app = FastAPI()
            for module in (meeting_rooms, meetings, meeting_workspace):
                app.include_router(module.router)
            app.dependency_overrides[get_db_session] = session
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://test"
            ) as http:

                async def req(method, path, who=seed.owner, code=200, **kw):
                    response = await http.request(
                        method,
                        path,
                        headers={"Auth-Token": create_access_token(who)},
                        **kw,
                    )
                    if code:
                        assert response.status_code == code, response.text
                    return response

                orgs = "/meeting-workspace/organizations"
                directory = f"{orgs}/{seed.lab.id}/meeting-rooms"
                details = {"name": "A301", "address": "Building A", "capacity": 12}
                assert {r["id"] for r in (await req("GET", orgs)).json()} == {
                    str(seed.lab.id),
                    str(other.lab.id),
                }
                for mode in ("single_lab", "single_organization"):
                    monkeypatch.setattr(config, "DEPLOYMENT_MODE", mode)
                    monkeypatch.setattr(config, "SINGLE_LAB_UID", seed.lab.uid)
                    assert [r["id"] for r in (await req("GET", orgs)).json()] == [
                        str(seed.lab.id)
                    ]
                    await req("GET", f"{orgs}/{other.lab.id}/options", code=403)
                    await req(
                        "POST",
                        f"{orgs}/{other.lab.id}/meeting-rooms",
                        code=403,
                        json=details,
                    )
                await req("POST", directory, seed.analyst, 403, json=details)
                await req("GET", directory, seed.outsider, 403)
                a = (await req("POST", directory, json=details)).json()["id"]
                await req("POST", directory, code=409, json=details)
                b = (
                    await req("POST", directory, json=details | {"name": "B401"})
                ).json()["id"]
                pid, oid = str(uuid4()), str(uuid4())
                opath = "/meeting-workspace/rooms/" + oid
                booking = BOOKING | {"room_id": a, "location": "not trusted"}
                proj = {
                    "id": pid,
                    "project_id": str(seed.project.id),
                    "title": "Private presentation",
                    "scheduled_at": START,
                    "status": "planned",
                    "booking": booking,
                }
                org = {
                    "id": oid,
                    "lab_id": str(seed.lab.id),
                    "title": "Private group meeting",
                    "body": "",
                    "occurred_at": START,
                    "booking_status": "planned",
                    "booking": booking,
                    "expected_revision": 0,
                }
                await req(
                    "PUT", opath, code=403, json=org | {"lab_id": str(other.lab.id)}
                )
                project_result, org_result = await asyncio.gather(
                    req("POST", "/meetings", code=None, json=proj),
                    req("PUT", opath, code=None, json=org),
                )
                assert sorted((project_result.status_code, org_result.status_code)) == [
                    200,
                    409,
                ]
                if project_result.is_success:
                    org["booking"] = booking | {"room_id": b}
                    await req("PUT", opath, json=org)
                else:
                    proj["booking"] = booking | {"room_id": b}
                    await req("POST", "/meetings", json=proj)
                original = (await req("GET", opath)).json()
                assert original["booking"]["location"].endswith(" · Building A")
                assert original["booking"]["join_url"] == BOOKING["join_url"]
                params = {"start": START, "end": BOOKING["ends_at"]}
                availability = (
                    await req(
                        "GET", directory, seed.analyst, params=params | {"meeting": oid}
                    )
                ).json()
                assert all(r["busy"] for r in availability)
                assert all(
                    set(r) == {"id", "name", "address", "capacity", "active", "busy"}
                    for r in availability
                )
                timeline = directory + "/availability"
                span = {"start": "2032-04-01T09:15:00+08:00", "end": "2032-04-01T09:45:00+08:00"}
                await req("GET", timeline, seed.outsider, 403, params=span)
                await req("GET", timeline, code=422, params=span | {"end": "2032-05-01T00:00:00Z"})
                await req("GET", timeline, code=422, params=span | {"start": "2032-04-01T08:00:00"})
                rows = (await req("GET", timeline, seed.analyst, params=span | {"meeting": oid})).json()
                assert {r["id"] for r in rows} == {a, b}
                for row in rows:
                    assert set(row) == {"id", "name", "address", "capacity", "active", "occupied"}
                    assert row["occupied"] == [span]
                own_rows = (await req("GET", timeline, params=span | {"meeting": oid})).json()
                assert [r["id"] for r in own_rows if not r["occupied"]] == [org["booking"]["room_id"]]
                adjacent = (await req("GET", timeline, params={"start": BOOKING["ends_at"], "end": "2032-04-01T11:00:00+08:00"})).json()
                assert all(not row["occupied"] for row in adjacent)
                own = (
                    await req("GET", directory, params=params | {"meeting": oid})
                ).json()
                assert [r["id"] for r in own if not r["busy"]] == [
                    org["booking"]["room_id"]
                ]
                update = org | {"expected_revision": 1}
                await req(
                    "PUT", opath, code=409, json=update | {"booking": proj["booking"]}
                )
                assert (await req("GET", opath)).json()["revision"] == 1
                assert all(
                    r["busy"]
                    for r in (await req("GET", directory, params=params)).json()
                )
                # Adjacent slots are allowed. No old occupancy is lost on a failed move.
                moved = update | {
                    "occurred_at": BOOKING["ends_at"],
                    "booking": proj["booking"]
                    | {"ends_at": "2032-04-01T11:00:00+08:00"},
                }
                await req("PUT", opath, json=moved)
                await req(
                    "PUT",
                    opath,
                    json=moved
                    | {"booking_status": "cancelled", "expected_revision": 2},
                )
                assert not any(
                    r["busy"]
                    for r in (
                        await req(
                            "GET",
                            directory,
                            params={
                                "start": moved["occurred_at"],
                                "end": moved["booking"]["ends_at"],
                            },
                        )
                    ).json()
                )
                # Switching the remaining reservation to a custom place releases the registered room.
                change = {
                    k: v for k, v in proj.items() if k not in {"id", "project_id"}
                }
                free = (
                    await req(
                        "PUT",
                        "/meetings/" + pid,
                        json=change
                        | {
                            "expected_revision": 1,
                            "booking": BOOKING
                            | {"location": "At our partner's office"},
                        },
                    )
                ).json()
                assert (
                    free["booking"]["location"] == "At our partner's office"
                    and "room_id" not in free["booking"]
                )
                assert not any(
                    r["busy"]
                    for r in (await req("GET", directory, params=params)).json()
                )
                await req("PUT", directory + "/" + a, json=details | {"active": False})
                assert a not in [r["id"] for r in (await req("GET", directory)).json()]
                await req(
                    "PUT",
                    "/meetings/" + pid,
                    code=409,
                    json=change | {"expected_revision": 2, "booking": booking},
                )

    asyncio.run(run())
