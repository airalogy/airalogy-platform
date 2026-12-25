import asyncio
from uuid import uuid4

import httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from app.database import get_db_session
from app.routers import meeting_workspace, meetings, my_work
from app.routers.depends import create_access_token
from app.services.meetings import MeetingContent
from tests.test_meetings import integration
from tests.test_record_analysis_postgres import database, seed_analysis

START = "2032-04-01T09:00:00+08:00"
BOOKING = dict(mode="link", ends_at="2032-04-01T10:00:00+08:00", join_url="https://example.test/join/123")


@pytest.mark.parametrize("changes", [
    dict(join_url="javascript:alert(1)"), dict(join_url="https://user@example.test"),
    dict(ends_at=START), dict(ends_at="2032-04-01T12:00:00"),
])
def test_booking_validation(changes):
    with pytest.raises(ValidationError):
        MeetingContent(title="Review", status="planned", scheduled_at=START, booking=BOOKING | changes)


@integration
def test_booking_access_and_organization_agenda():
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            async def db():
                async with sessions() as session:
                    yield session
            app = FastAPI()
            for module in (meetings, meeting_workspace, my_work):
                app.include_router(module.router)
            app.dependency_overrides[get_db_session] = db
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as http:
                async def call(method, url, who=seed.owner, **kwargs):
                    res = await http.request(method, url, headers={"Auth-Token": create_access_token(who)}, **kwargs)
                    assert res.is_success, res.text
                    return res.json()
                identity = str(uuid4())
                meeting = dict(id=identity, project_id=str(seed.project.id), status="planned", title="Weekly review",
                               scheduled_at=START, booking=BOOKING | {"ends_at": "2032-04-01T11:00:00+08:00"}, participants=[{"user_id":str(seed.analyst.id),"attendance":"invited"}])
                assert (await call("POST","/meetings",json=meeting))["booking"]["join_url"] == BOOKING["join_url"]
                for who, visible in [(seed.analyst, True), (seed.recorder,False)]:
                    response = await call("GET", f"/meetings/{identity}", who)
                    assert ("booking" in response) == visible
                listing = "/meetings?project_id=" + str(seed.project.id)
                for who in [seed.owner, seed.analyst, seed.recorder]:
                    item = next(r for r in (await call("GET", listing, who))["items"] if r["id"] == identity)
                    assert bool(item.get("confirmation_due_at")) == (who == seed.owner)
                    assert "booking" not in item
                room_id = str(uuid4())
                path = "/meeting-workspace/rooms/" + room_id
                room = dict(id=room_id, lab_id=str(seed.lab.id), title="Weekly review", body="", occurred_at=START,
                            booking=BOOKING, booking_status="planned", expected_revision=0, participants=[str(seed.analyst.id)])
                await call("PUT", path, json=room)
                assert (await call("GET",path,seed.analyst))["booking"]["join_url"] == BOOKING["join_url"]
                await call("PUT",path+"/share",json={"revision":1,"users":[str(seed.recorder.id)]})
                assert "booking" not in await call("GET",path,seed.recorder)
                calendar = "/my-work/calendar?date_from=2032-04-01&date_to=2032-04-01"
                full = await call("GET", calendar, seed.analyst)
                assert {row["id"] for row in full["meetings"]} == {identity, room_id}
                assert all(row["time_precision"] == "datetime" and row["ends_at"] for row in full["meetings"])
                assert BOOKING["join_url"] not in str(full)
                assert not any(r.get("confirmation_due_at") for r in full["meetings"])
                own = await call("GET", calendar)
                assert all(r["confirmation_due_at"] for r in own["meetings"])
                assert {r["id"] for r in own["meetings"]} == {identity, room_id}
                assert not (await call("GET", calendar, seed.recorder))["meetings"]
                # At UTC-2 both start yesterday. The room ends at midnight and only the project overlaps.
                overlap = await call("GET", calendar + "&time_zone=America/Noronha", seed.analyst)
                assert [row["id"] for row in overlap["meetings"]] == [identity]
                result = await call("PUT",path,json=room | {"booking_status":"cancelled","expected_revision":1})
                assert result["booking_status"] == "cancelled"
                assert [row["id"] for row in (await call("GET", calendar))["meetings"]] == [identity]
    asyncio.run(run())
