import asyncio
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import httpx
import pytest
from app.config import config
from app.database import get_db_session
from app.models.feishu_meeting import FeishuConnection
from app.routers import feishu_meetings, meeting_workspace, meetings
from app.routers.depends import create_access_token
from app.services import feishu_meeting as fs
from fastapi import FastAPI

from tests.feishu_calendar_fixture import TestCalendar
from tests.test_meeting_booking import BOOKING, START
from tests.test_meetings import integration
from tests.test_record_analysis_postgres import database, seed_analysis


@integration
@pytest.mark.parametrize("org", [False, True])
def test_feishu_calendar_lifecycle_and_authorization(monkeypatch, org):
    fake = TestCalendar()
    monkeypatch.setattr(fs, "provider_client", fake.client)
    for key, val in {
        "AES_KEY": "12" * 32,
        "FEISHU_MEETING_APP_ID": "synthetic",
        "FEISHU_MEETING_APP_SECRET": "synthetic-secret",
        "FEISHU_MEETING_REDIRECT_URI": "https://example.test/feishu-meeting-callback.html",
    }.items():
        monkeypatch.setattr(config, key, val)

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)

            async def db():
                async with sessions() as session:
                    yield session

            app = FastAPI()
            for module in (meetings, meeting_workspace, feishu_meetings):
                app.include_router(module.router)
            app.dependency_overrides[get_db_session] = db
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://test"
            ) as http:

                async def call(method, path, who=seed.owner, code=200, **kw):
                    res = await http.request(
                        method,
                        path,
                        headers={"Auth-Token": create_access_token(who)},
                        **kw,
                    )
                    assert res.status_code == code, res.text
                    return res.json()

                prefix = "/meeting-integrations/feishu"
                account = f"{prefix}/organizations/{seed.lab.id}"
                assert not (await call("GET", account))["enabled"]
                monkeypatch.setattr(
                    config, "FEISHU_MEETING_ORGANIZATIONS", seed.lab.uid
                )
                await call("POST", account + "/connect", seed.outsider, code=404)

                async def connect(who, label):
                    auth = await call("POST", account + "/connect", who)
                    qs = parse_qs(urlsplit(auth["url"]).query)
                    assert qs["code_challenge_method"] == ["S256"] and qs["state"] == [
                        auth["state"]
                    ]
                    form = {"code": label, "state": auth["state"]}
                    other = seed.recorder
                    await call("POST", account + "/finish", other, code=400, json=form)
                    await call("POST", account + "/finish", who, json=form)
                    await call("POST", account + "/finish", who, code=400, json=form)

                fake.force_expiry_once = True
                await connect(seed.owner, "organizer")
                await connect(seed.analyst, "student")
                assert not fake.events
                async with sessions() as session:
                    row = await session.get(
                        FeishuConnection, (seed.lab.id, seed.owner.id)
                    )
                    assert (
                        row.state_hash is None
                        and "organizer" not in row.token_ciphertext
                    )
                ident = str(uuid4())
                booking = {"mode": "feishu", "ends_at": BOOKING["ends_at"]}
                private = "Private notes excluded from calendar"
                data = {
                    "id": ident,
                    "title": "Group meeting",
                    "body": private,
                    "booking": booking,
                }
                fake.fail_create_once = True
                if org:
                    path = "/meeting-workspace/rooms/" + ident
                    data.update(
                        lab_id=str(seed.lab.id),
                        occurred_at=START,
                        booking_status="planned",
                        participants=[str(seed.analyst.id)],
                        expected_revision=0,
                    )
                    await call("PUT", path, json=data)
                    await call(
                        "PUT",
                        path + "/share",
                        json={"revision": 1, "users": [str(seed.recorder.id)]},
                    )
                else:
                    path = "/meetings/" + ident
                    data.update(
                        project_id=str(seed.project.id),
                        scheduled_at=START,
                        status="planned",
                        participants=[
                            {"user_id": str(seed.analyst.id), "attendance": "invited"}
                        ],
                    )
                    await call("POST", "/meetings", json=data)
                remote = prefix + "/meetings/" + ident
                assert (await call("GET", remote))["state"] == "unconfirmed"
                await call("GET", remote, seed.recorder, code=404)
                assert len(fake.events) == 1
                results = await asyncio.gather(
                    call("POST", remote + "/sync"), call("POST", remote + "/sync")
                )
                assert all(x["state"] == "synced" for x in results)
                assert len(fake.events) == 1 and all(
                    private not in str(c) for c in fake.calls
                )
                assert (await call("GET", remote, seed.analyst))["join_url"]
                assert (await call("GET", remote + "/invitees")) == [
                    {"id": str(seed.analyst.id), "name": seed.analyst.name}
                ]
                await call(
                    "POST",
                    remote + "/invitations/send",
                    json={"users": [str(seed.recorder.id)]},
                    code=422,
                )
                assert not fake.invited
                await call(
                    "POST",
                    remote + "/invitations/send",
                    json={"users": [str(seed.analyst.id)]},
                )
                assert fake.invited == [{"type": "user", "user_id": "ou_student"}]
                fake.events[ident]["summary"] = "Changed in calendar"
                assert (await call("POST", remote + "/refresh"))[
                    "state"
                ] == "external_change"
                assert (await call("POST", remote + "/sync"))["state"] == "synced"
                update = dict(
                    data,
                    expected_revision=1,
                    title="New time",
                    booking={"mode": "feishu", "ends_at": "2032-04-03T12:00:00Z"},
                )
                if org:
                    update["occurred_at"] = "2032-04-03T10:00:00Z"
                else:
                    update.pop("id")
                    update.pop("project_id")
                    update["scheduled_at"] = "2032-04-03T10:00:00Z"
                await call("PUT", path, json=update)
                assert (await call("GET", remote))["state"] == "synced"
                assert fake.events[ident]["summary"] == "New time"
                await call("POST", account + "/disconnect")
                await connect(seed.owner, "different-account")
                assert (await call("POST", remote + "/sync"))[
                    "state"
                ] == "original_account"
                await connect(seed.owner, "organizer")
                update["booking_status" if org else "status"] = "cancelled"
                await call("PUT", path, json=update | {"expected_revision": 2})
                assert not (await call("GET", remote, seed.analyst))["join_url"]
                assert (await call("POST", remote + "/sync"))["state"] == "cancelled"
                assert fake.events[ident]["status"] == "cancelled"
                assert len([c for c in fake.calls if c[0] == "DELETE"]) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    ("status", "body", "kind"),
    [
        (403, '{"code":193003}', "event_deleted"),
        (403, '{"code":99991672}', "permission"),
        (429, "Try later", "rate_limited"),
        (302, "", "provider_error"),
    ],
)
def test_provider_response_categories(monkeypatch, status, body, kind):
    transport = httpx.MockTransport(lambda _: httpx.Response(status, content=body))
    monkeypatch.setattr(
        fs, "provider_client", lambda: httpx.AsyncClient(transport=transport)
    )
    with pytest.raises(fs.ProviderError) as exc:
        asyncio.run(fs.request("GET", "https://example.test/synthetic-event"))
    assert exc.value.kind == kind
