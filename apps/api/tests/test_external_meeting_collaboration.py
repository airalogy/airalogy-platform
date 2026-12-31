"""MCP and the web must share meeting threads, work identities and file permissions."""

import asyncio
import base64
import hashlib
from uuid import uuid4

import httpx
from fastapi import FastAPI
from sqlalchemy import select, update as sql_update

from app.config import config
from app.database import get_db_session
from app.libs.external_request_boundary import ExternalRequestBoundary
from app.models.external_access import ExternalAudit
from app.models.lab import LabUser
from app.routers import external_access, meetings, project_work
from tests.test_external_access_postgres import browser, grant
from tests.test_external_meeting_uploads import agent
from tests.test_meetings import integration
from tests.test_record_analysis_postgres import database, seed_analysis


def uid():
    return str(uuid4())


@integration
def test_meeting_collaboration(monkeypatch):
    monkeypatch.setattr(config, "LAB_STRUCTURE_MODE", "flat")

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            app = FastAPI()
            for router in (
                meetings.router,
                project_work.router,
                external_access.router,
                external_access.mcp_router,
            ):
                app.include_router(router)
            app.add_middleware(ExternalRequestBoundary)

            async def session():
                async with sessions() as db:
                    yield db

            app.dependency_overrides[get_db_session] = session
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://test"
            ) as http:
                scopes = [
                    "collaboration:read",
                    "collaboration:write",
                    "meetings:upload",
                    "meetings:upload:direct",
                ]
                credentials = await grant(http, seed, scopes=scopes)
                token = credentials["token"]
                mid, task, second = uid(), uid(), uid()
                async with agent(app, token) as mcp:

                    async def call(name, args, *, reject=False):
                        result = await mcp.call_tool(name, args)
                        assert result.isError == reject, (name, result)
                        return result.structuredContent

                    tools = {tool.name for tool in (await mcp.list_tools()).tools}
                    assert {
                        "add_meeting_comment",
                        "list_meeting_comments",
                        "upload_meeting_attachment",
                    } <= tools
                    held = {"title": "Review", "occurred_at": "2025-01-01T10:00:00Z"}
                    await call(
                        "create_meeting_with_actions",
                        {
                            "id": mid,
                            "request_id": uid(),
                            "content": held,
                            "actions": [
                                {"id": task, "title": "Review files"},
                                {"id": second, "title": "Other"},
                            ],
                        },
                    )
                    args = {"meeting_id": mid}
                    path = f"/meetings/{mid}"
                    private = {"id": uid(), "kind": "private", "body": "Only on web"}
                    assert (
                        await http.post(
                            path + "/comments",
                            headers=browser(seed.owner),
                            json=private,
                        )
                    ).status_code == 200
                    await call("add_meeting_comment", {**args, **private}, reject=True)
                    note = {**args, "id": uid(), "body": "Can we proceed?"}
                    for _ in range(2):
                        assert (await call("add_meeting_comment", note))[
                            "comment_id"
                        ] == note["id"]
                    await call(
                        "add_meeting_comment",
                        {**note, "body": "different"},
                        reject=True,
                    )
                    reply = {**args, "id": uid(), "body": "Yes", "reply_to": note["id"]}
                    await call(
                        "add_meeting_comment",
                        {**reply, "reply_to": private["id"]},
                        reject=True,
                    )
                    await call("add_meeting_comment", reply)
                    review = {
                        **args,
                        "id": uid(),
                        "body": "Next time",
                        "kind": "review",
                    }
                    await call("add_meeting_comment", review)
                    page = await call("list_meeting_comments", args)
                    assert (
                        page["total"] == 3
                        and private["body"] not in str(page)
                        and private["id"] not in str(page)
                    )
                    assert [v["reply_to"] for v in page["comments"]] == [
                        None,
                        note["id"],
                        None,
                    ]
                    assert (
                        await http.get(path + "/comments", headers=browser(seed.owner))
                    ).json()["total"] == 4

                    initial = {
                        "id": task,
                        "request_id": uid(),
                        "body": "Ready",
                        "kind": "comment",
                        "expected_revision": 1,
                    }
                    original = await call("add_project_work_note", initial)
                    reply = {
                        **initial,
                        "body": "Thanks",
                        "request_id": uid(),
                        "expected_revision": original["revision"],
                        "reply_to": original["event_id"],
                    }
                    await call(
                        "add_project_work_note",
                        {**reply, "id": second, "expected_revision": 1},
                        reject=True,
                    )
                    await call(
                        "add_project_work_note",
                        {**reply, "kind": "progress"},
                        reject=True,
                    )
                    saved = await call("add_project_work_note", reply)
                    repeated = await call("add_project_work_note", reply)
                    assert (
                        repeated["replayed"]
                        and repeated["event_id"] == saved["event_id"]
                    )
                    await call(
                        "add_project_work_note",
                        {**reply, "reply_to": None},
                        reject=True,
                    )
                    async with sessions() as db:
                        edits = (await db.scalars(select(ExternalAudit).where(
                            ExternalAudit.user_id == seed.owner.id,
                            ExternalAudit.event == "work.activity",
                            ExternalAudit.detail["task_id"].as_string() == str(task),
                            ExternalAudit.detail["kind"].as_string() == "comment",
                        ))).all()
                        assert sorted(e.detail["revision"] for e in edits) == [2, 3]
                        assert all(str(e.grant_id) == credentials["grant"]["id"] for e in edits)
                        assert all("body" not in e.detail for e in edits)
                        await db.execute(sql_update(LabUser).where(
                            LabUser.lab_id == seed.lab.id, LabUser.user_id == seed.owner.id,
                        ).values(alias="Team name"))
                        await db.commit()
                    history = await call("list_project_work_activity", {"id": task})
                    event = history["events"][0]
                    assert event["actor"] == event["payload"]["reply_preview"]["actor"] == "Team name"
                    assert event["actor_account"] == {"id": str(seed.owner.id), "username": seed.owner.username}
                    assert event["payload"]["external_connection"] == credentials["grant"]["id"][:8]
                    await call("add_project_work_note", {
                        **initial, "kind": "progress", "actor_user_id": str(seed.analyst.id),
                    }, reject=True)
                    assert (
                        history["events"][0]["payload"]["reply_to"]
                        == original["event_id"]
                    )
                    assert (
                        history["events"][0]["payload"]["reply_preview"]["body"]
                        == "Ready"
                    )
                    assert history["total"] == 3

                    planned = {
                        "title": "Next",
                        "status": "planned",
                        "agenda": {"body": "## Review files"},
                        "scheduled_at": "2025-01-08T09:00:00Z",
                        "booking": {"mode": "onsite", "ends_at": "2025-01-08T10:00:00Z"},
                    }
                    follow = {
                        "id": uid(),
                        "content": planned,
                        "previous_id": mid,
                        "request_id": uid(),
                        "existing_work_ids": [task],
                    }
                    bad = {**follow, "id": uid(), "existing_work_ids": [uid()]}
                    await call("create_meeting_with_actions", bad, reject=True)
                    assert "next_meeting" not in await call("get_meeting", {"id": mid})
                    for _ in range(2):
                        attached = await call("create_meeting_with_actions", follow)
                        assert attached["previous_meeting"]["id"] == mid
                        assert [v["item"]["id"] for v in attached["work"]] == [task]
                    assert (await call("get_meeting", {"id": mid}))["next_meeting"][
                        "id"
                    ] == follow["id"]
                    await call(
                        "create_meeting",
                        {"id": uid(), "content": planned, "previous_id": mid},
                        reject=True,
                    )
                    await call(
                        "add_meeting_comment",
                        {**review, "id": uid(), "meeting_id": follow["id"]},
                        reject=True,
                    )
                    await call(
                        "add_meeting_comment",
                        {
                            **note,
                            "id": uid(),
                            "meeting_id": follow["id"],
                            "reply_to": note["id"],
                        },
                        reject=True,
                    )

                    update = {
                        "id": follow["id"],
                        "expected_revision": attached["revision"],
                        "content": {
                            "title": planned["title"],
                            "scheduled_at": planned["scheduled_at"],
                            "status": "held",
                            "occurred_at": "2025-01-08T09:05:00Z",
                            "time_precision": "datetime",
                            "body": "Reviewed the original files.",
                        },
                    }
                    await call("update_meeting", update)
                    await call("update_meeting", update, reject=True)
                    recorded = await call("get_meeting", {"id": follow["id"]})
                    assert recorded["status"] == "held"
                    assert recorded["body"] == update["content"]["body"]
                    assert recorded["booking"] == attached["booking"]
                    assert recorded["previous_meeting"]["id"] == mid
                    assert recorded["agenda"]["body"] == planned["agenda"]["body"]
                    assert [v["item"]["id"] for v in recorded["work"]] == [task]

                    # Also exercise the scheduling route without an action batch.
                    simple = await call(
                        "create_meeting", {"id": uid(), "content": held}
                    )
                    follow_up = await call(
                        "create_meeting",
                        {
                            "id": uid(),
                            "content": planned,
                            "previous_id": simple["id"],
                        },
                    )
                    assert follow_up["previous_meeting"]["id"] == simple["id"]

                    data = b"# files\r\n{{var|field}}\r\n"
                    file = {
                        **args,
                        "filename": "Original.md",
                        "request_id": uid(),
                        "expected_revision": 1,
                        "content_base64": base64.b64encode(data).decode(),
                        "sha256": hashlib.sha256(data).hexdigest(),
                    }
                    upload = "upload_meeting_attachment"
                    for change in (
                        {"sha256": "0" * 64},
                        {"expected_revision": 2},
                        {"filename": "../file.md"},
                        {"content_base64": "!!!!"},
                        {"audience": "selected"},
                    ):
                        await call(upload, {**file, **change}, reject=True)
                    assert (await call("get_meeting", {"id": mid}))["assets"] == []
                    for _ in range(2):
                        result = await call(upload, file)
                        assert result["asset"]["id"] == file["request_id"]
                        assert result["asset"]["audience"] == "invited"
                    await call(upload, {**file, "audience": "meeting"}, reject=True)
                    assert len((await call("get_meeting", {"id": mid}))["assets"]) == 1
                    url = path + "/assets/" + file["request_id"]
                    assert (
                        await http.get(url, headers=browser(seed.owner))
                    ).content == data
                    assert (
                        await http.get(url, headers=browser(seed.analyst))
                    ).status_code == 404
                    shared = {
                        **file,
                        "request_id": uid(),
                        "audience": "selected",
                        "recipients": [str(seed.analyst.id)],
                    }
                    await call(upload, shared)
                    url = path + "/assets/" + shared["request_id"]
                    assert (
                        await http.get(url, headers=browser(seed.analyst))
                    ).content == data

                for limited in (scopes[:1], scopes[:-1], scopes[2:]):
                    other_token = (await grant(http, seed, scopes=limited))["token"]
                    async with agent(app, other_token) as other:
                        visible = {
                            tool.name for tool in (await other.list_tools()).tools
                        }
                        assert upload not in visible
                        assert (
                            await other.call_tool(upload, {**file, "request_id": uid()})
                        ).isError
                        if "collaboration:write" not in limited:
                            assert "add_meeting_comment" not in visible
                            assert (
                                await other.call_tool(
                                    "add_meeting_comment", {**note, "id": uid()}
                                )
                            ).isError

    asyncio.run(run())
