"""Synthetic workflows: contacts, account links, atomic actions and delegated scope."""

import asyncio
import os
from contextlib import asynccontextmanager
from uuid import UUID, uuid4

import httpx
import pytest
from app.config import config
from app.database import get_db_session
from app.models.meeting import MeetingParticipant
from app.models.project import ProjectUser
from app.models.project_work import ProjectWork
from app.models.project_person import ProjectPerson
from app.models.research import ResearchTask
from app.routers import external_access, meetings, project_people, project_work
from fastapi import FastAPI
from sqlalchemy import delete, select

from tests.test_external_access_postgres import browser, call, grant
from tests.test_record_analysis_postgres import database, seed_analysis

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)


@asynccontextmanager
async def client(sessions):
    app = FastAPI()
    for module in [meetings, project_people, project_work, external_access]:
        app.include_router(module.router)

    async def db():
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_db_session] = db
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app), base_url="http://test"
    ) as http:
        yield http


@pytest.fixture(autouse=True)
def collaboration_mode(monkeypatch):
    monkeypatch.setattr(config, "LAB_STRUCTURE_MODE", "flat")
    monkeypatch.setattr(config, "AI_ENABLED", False)


def test_account_and_named_assignments_share_one_person_and_keep_history():
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            other = await seed_analysis(sessions)
            owner = browser(seed.owner)
            project = str(seed.project.id)
            uid = str(seed.analyst.id)
            async with client(sessions) as http:
                directory = f"/project-people?project_id={project}"
                assert (await http.get(directory, headers=owner)).json()["people"] == []
                data = {
                    "id": str(uuid4()), "project_id": project, "title": "Assignment",
                    "assignee_user_id": uid, "collaborator_ids": [str(seed.owner.id)],
                }
                created = await http.post("/project-work", headers=owner, json=data)
                assert created.status_code == 200, created.text
                item = created.json()
                person = item["assignee_person_id"]
                collaborator, = item["collaborator_person_ids"]
                assert person and item["assignee_user_id"] == uid
                assert person != collaborator
                assert not item["collaborator_ids"]
                again = await http.post("/project-work", headers=owner, json=data)
                assert again.json()["assignee_person_id"] == person
                second = {**data, "id": str(uuid4()), "assignee_person_id": person}
                response = await http.post("/project-work", headers=owner, json=second)
                assert response.status_code == 200, response.text
                for invalid in [
                    {"assignee_user_id": str(seed.owner.id)},
                    {"collaborator_person_ids": [person]},
                    {"collaborator_person_ids": [collaborator]},
                ]:
                    assert (await http.post(
                        "/project-work", headers=owner,
                        json={**second, **invalid, "id": str(uuid4())},
                    )).status_code == 422
                assert (await http.post(
                    "/project-work", headers=browser(other.owner),
                    json={**second, "project_id": str(other.project.id), "id": str(uuid4()),
                          "assignee_user_id": None, "collaborator_ids": []},
                )).status_code == 422
                contacts = (await http.get(directory, headers=owner)).json()["people"]
                assert len(contacts) == 2
                record = next(p for p in contacts if p["user_id"] == uid)
                assert record["id"] == person and record["work_count"] == 2
                reviewer = next(p for p in contacts if p["id"] == collaborator)
                assert reviewer["collaboration_count"] == 2 and reviewer["work_count"] == 0
                meeting = {
                    "id": str(uuid4()), "title": "Planning", "project_id": project,
                    "status": "planned", "participants": [{"user_id": uid}],
                }
                saved = await http.post("/meetings", headers=owner, json=meeting)
                assert saved.status_code == 200, saved.text
                duplicate = {**meeting, "id": str(uuid4()),
                             "participants": [{"user_id": uid}, {"person_id": person}]}
                assert (await http.post("/meetings", headers=owner, json=duplicate)).status_code == 422
                async with sessions() as db:
                    row = await db.get(ProjectWork, UUID(item["id"]))
                    assert row.assignee_user_id is None and str(row.assignee_person_id) == person
                    assert row.collaborator_person_ids == [collaborator]
                    attendee = await db.scalar(select(MeetingParticipant).where(
                        MeetingParticipant.meeting_id == UUID(meeting["id"])))
                    assert str(attendee.person_id) == person
                # Detach without rewriting work or meeting history.
                change = {"name": "Renamed contact", "user_id": None, "expected_revision": 1}
                path = f"/project-people/{person}"
                assert (await http.put(path, headers=browser(seed.analyst), json=change)).status_code == 403
                assert (await http.put(path, headers=owner, json=change)).status_code == 200
                assert (await http.put(path, headers=owner, json={**change, "name": "Stale"})).status_code == 409
                mine = await http.get("/project-work", headers=browser(seed.analyst),
                                      params={"project_id": project, "mine": True})
                assert mine.json()["total"] == 0
                current = (await http.get("/project-work/" + item["id"], headers=owner)).json()
                assert current["assignee_person_id"] == person and current["assignee_user_id"] is None
                assert current["assignee_name"] == change["name"]
                assert current["people_snapshot"] == item["people_snapshot"]
                history = (await http.get("/meetings/" + meeting["id"], headers=owner)).json()
                assert history["participants"] == saved.json()["participants"]
                assert (await http.put(path, headers=owner, json={
                    **change, "expected_revision": 2, "user_id": uid,
                })).status_code == 200
                mine = await http.get("/project-work", headers=browser(seed.analyst),
                                      params={"project_id": project, "mine": True})
                assert mine.json()["total"] == 2

    asyncio.run(run())


def test_legacy_account_assignments_upgrade_on_edit_and_reuse_existing_contacts():
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            owner = browser(seed.owner)
            project = str(seed.project.id)
            uid = str(seed.analyst.id)
            directory = f"/project-people?project_id={project}"
            async with client(sessions) as http:
                data = {"project_id": project, "title": "Legacy work",
                        "assignee_user_id": uid, "collaborator_ids": [str(seed.owner.id)]}
                current = await http.post("/project-work", headers=owner, json={**data, "id": str(uuid4())})
                assert current.status_code == 200, current.text
                item = current.json()
                identity = uuid4()
                legacy = await http.post("/project-work", headers=owner, json={**data, "id": str(identity)})
                assert legacy.status_code == 200, legacy.text
                async with sessions() as db:
                    row = await db.get(ProjectWork, identity)
                    row.assignee_user_id = seed.analyst.id
                    row.assignee_person_id = None
                    row.collaborator_person_ids = []
                    row.collaborator_ids = [str(seed.owner.id)]
                    row.people_snapshot = []
                    await db.commit()
                path = f"/project-work/{identity}"
                old = (await http.get(path, headers=owner)).json()
                assert old["assignee_user_id"] == uid and old["assignee_person_id"] is None
                contacts = (await http.get(directory, headers=owner)).json()["people"]
                person = next(p for p in contacts if p["user_id"] == uid)
                assert person["assigned_count"] == 1 and person["work_count"] == 2
                by_person = await http.get("/project-work", headers=owner,
                                           params={"project_id": project, "person_id": person["id"]})
                assert by_person.json()["total"] == 2
                assert next(p for p in contacts if p["user_id"] != uid)["collaboration_count"] == 2
                edit = {"title": "Updated title", "assignee_user_id": uid,
                        "collaborator_ids": old["collaborator_ids"], "request_id": str(uuid4()),
                        "expected_revision": old["revision"], "change_reason": "Renamed"}
                updated = await http.put(path, headers=owner, json=edit)
                assert updated.status_code == 200, updated.text
                assert updated.json()["assignee_person_id"] == item["assignee_person_id"]
                assert updated.json()["collaborator_person_ids"] == item["collaborator_person_ids"]
                assert not updated.json()["collaborator_ids"]
                contacts = (await http.get(directory, headers=owner)).json()["people"]
                assert len(contacts) == 2
                assert next(p for p in contacts if p["user_id"] == uid)["assigned_count"] == 2

    asyncio.run(run())


def test_name_then_admin_account_link_populates_my_tasks_without_granting_access():
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            owner, analyst = browser(seed.owner), browser(seed.analyst)
            async with client(sessions) as http:
                person_data = {
                    "id": str(uuid4()),
                    "project_id": str(seed.project.id),
                    "name": "Synthetic colleague",
                }
                response = await http.post(
                    "/project-people", headers=analyst, json=person_data
                )
                assert response.status_code == 200, response.text
                person = response.json()
                same_name = await http.post(
                    "/project-people",
                    headers=analyst,
                    json={**person_data, "id": str(uuid4())},
                )
                assert (
                    same_name.status_code == 200
                    and same_name.json()["id"] != person["id"]
                )
                assert (
                    await http.post(
                        "/project-people", headers=analyst, json=person_data
                    )
                ).json()["id"] == person["id"]
                team_url = f"/project-people/team?project_id={seed.project.id}"
                roster = (await http.get(team_url, headers=owner)).json()
                assert {p["id"] for p in roster["participants"]} == {
                    person["id"],
                    same_name.json()["id"],
                }
                assert not roster["additional_members"]
                assert (
                    await http.get(team_url, headers=browser(seed.outsider))
                ).status_code == 403
                meeting_id = str(uuid4())
                meeting_response = await http.post(
                    "/meetings",
                    headers=owner,
                    json={
                        "id": meeting_id,
                        "project_id": str(seed.project.id),
                        "title": "Synthetic private meeting",
                        "occurred_at": "2020-01-02T00:00:00Z",
                        "visibility": "selected",
                        "participants": [
                            {"person_id": person["id"], "attendance": "attended"},
                            {
                                "name": "Private meeting-only name",
                                "attendance": "attended",
                            },
                        ],
                    },
                )
                assert meeting_response.status_code == 200, meeting_response.text
                assert (await http.get(team_url, headers=analyst)).json() == roster
                work = {
                    "id": str(uuid4()),
                    "project_id": str(seed.project.id),
                    "title": "Synthetic task",
                    "assignee_person_id": person["id"],
                    "deadline_note": "Before the next meeting",
                }
                response = await http.post("/project-work", headers=owner, json=work)
                assert response.status_code == 200, response.text
                assert response.json()["planned_end"] is None
                assert response.json()["people_snapshot"][0]["name"] == person["name"]
                before = await http.get(
                    "/project-work", headers=analyst, params={"mine": True}
                )
                assert all(item["id"] != work["id"] for item in before.json()["items"])
                change = {
                    "name": person["name"],
                    "user_id": str(seed.analyst.id),
                    "expected_revision": 1,
                }
                assert (
                    await http.put(
                        f"/project-people/{person['id']}", headers=analyst, json=change
                    )
                ).status_code == 403
                # Association is not an invitation or implicit membership grant.
                assert (
                    await http.put(
                        f"/project-people/{person['id']}",
                        headers=owner,
                        json={**change, "user_id": str(seed.outsider.id)},
                    )
                ).status_code == 422
                response = await http.put(
                    f"/project-people/{person['id']}", headers=owner, json=change
                )
                assert response.status_code == 200, response.text
                assert (
                    await http.put(
                        f"/project-people/{person['id']}", headers=owner, json=change
                    )
                ).json()["revision"] == 2
                saved_meeting = (
                    await http.get(f"/meetings/{meeting_id}", headers=owner)
                ).json()
                attendee = next(
                    p
                    for p in saved_meeting["participants"]
                    if p["name"] == person["name"]
                )
                assert attendee["user_id"] is None
                updated_team = (await http.get(team_url, headers=owner)).json()
                assert [p["id"] for p in updated_team["participants"]] == [
                    same_name.json()["id"]
                ]
                assert (
                    await http.get(f"/meetings/{meeting_id}", headers=analyst)
                ).status_code == 404
                filtered = await http.get(
                    "/meetings",
                    headers=owner,
                    params={
                        "project_id": str(seed.project.id),
                        "participant_id": str(seed.analyst.id),
                    },
                )
                assert meeting_id in [m["id"] for m in filtered.json()["items"]]
                after = await http.get(
                    "/project-work", headers=analyst, params={"mine": True}
                )
                assert work["id"] in [item["id"] for item in after.json()["items"]]
                async with sessions() as db:
                    contact = await db.get(ProjectPerson, UUID(person["id"]))
                    assert len(
                        contact.account_history
                    ) == 1 and contact.account_history[0]["actor_id"] == str(
                        seed.owner.id
                    )
                    await db.execute(
                        delete(ProjectUser).where(
                            ProjectUser.project_id == seed.project.id,
                            ProjectUser.user_id == seed.analyst.id,
                        )
                    )
                    await db.commit()
                after_revocation = await http.get(
                    "/project-work", headers=analyst, params={"mine": True}
                )
                assert work["id"] not in [
                    item["id"] for item in after_revocation.json()["items"]
                ]

                async with sessions() as db:
                    await db.execute(
                        delete(ProjectUser).where(
                            ProjectUser.project_id == seed.project.id,
                            ProjectUser.user_id == seed.owner.id,
                        )
                    )
                    await db.commit()
                inherited = (await http.get(team_url, headers=owner)).json()
                assert [m["id"] for m in inherited["additional_members"]] == [
                    str(seed.owner.id)
                ]
                assert (await http.get(team_url, headers=analyst)).status_code == 403

    asyncio.run(run())


def test_batch_is_atomic_revisioned_and_retry_safe_including_meeting_creation():
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            owner = browser(seed.owner)
            async with client(sessions) as http:
                meeting_id, first, second = str(uuid4()), str(uuid4()), str(uuid4())
                content = {
                    "id": meeting_id,
                    "project_id": str(seed.project.id),
                    "title": "Synthetic design meeting",
                    "occurred_at": "2020-01-02T00:00:00Z",
                    "body": "Private source discussion",
                    "visibility": "selected",
                }
                batch = {
                    "request_id": str(uuid4()),
                    "expected_revision": 1,
                    "actions": [
                        {
                            "id": first,
                            "title": "Synthetic action one",
                            "goal": "Explicit task goal",
                            "deadline_note": "Next meeting",
                        },
                        {
                            "id": second,
                            "title": "Synthetic action two",
                            "assignee_person_id": str(uuid4()),
                        },
                    ],
                }
                invalid = await http.post(
                    "/meetings/with-actions",
                    headers=owner,
                    json={"meeting": content, "actions": batch},
                )
                assert invalid.status_code == 422, invalid.text
                assert (
                    await http.get(f"/meetings/{meeting_id}", headers=owner)
                ).status_code == 404
                assert (
                    await http.get(f"/project-work/{first}", headers=owner)
                ).status_code == 404
                batch["actions"][1].pop("assignee_person_id")
                # A cycle must roll back the meeting as well as all work.
                batch["actions"][0]["dependency_ids"] = [second]
                batch["actions"][1]["dependency_ids"] = [first]
                cycle = await http.post(
                    "/meetings/with-actions",
                    headers=owner,
                    json={"meeting": content, "actions": batch},
                )
                assert cycle.status_code == 422 and "cycle" in cycle.text
                assert (
                    await http.get(f"/meetings/{meeting_id}", headers=owner)
                ).status_code == 404
                batch["actions"][1].pop("dependency_ids")
                response = await http.post(
                    "/meetings/with-actions",
                    headers=owner,
                    json={"meeting": content, "actions": batch},
                )
                assert response.status_code == 200, response.text
                assert len(response.json()["work"]) == 2
                saved = {row["item"]["id"]: row["item"] for row in response.json()["work"]}
                assert saved[first]["prerequisites"][0]["id"] == second
                assert saved[first]["prerequisites"][0]["state"] == "pending"
                parent = (await http.get(f"/project-work/{second}", headers=owner)).json()
                assert [row["id"] for row in parent["dependents"]] == [first]
                assert "Private source discussion" not in str(parent["dependents"])
                retry = await http.post(
                    "/meetings/with-actions",
                    headers=owner,
                    json={"meeting": content, "actions": batch},
                )
                assert retry.status_code == 200 and len(retry.json()["work"]) == 2
                changed = {
                    **batch,
                    "actions": [
                        *batch["actions"],
                        {"id": str(uuid4()), "title": "Different batch"},
                    ],
                }
                assert (
                    await http.post(
                        f"/meetings/{meeting_id}/actions/batch",
                        headers=owner,
                        json=changed,
                    )
                ).status_code == 409
                stale = {
                    "request_id": str(uuid4()),
                    "expected_revision": 2,
                    "actions": [{"id": str(uuid4()), "title": "Stale"}],
                }
                assert (
                    await http.post(
                        f"/meetings/{meeting_id}/actions/batch",
                        headers=owner,
                        json=stale,
                    )
                ).status_code == 409
                action = (
                    await http.get(f"/project-work/{first}", headers=owner)
                ).json()
                assert (
                    action["goal"] == "Explicit task goal"
                    and action["planned_end"] is None
                )
                assert "Private source discussion" not in str(action)
                assert action["evidence"][0]["version"] == "1"

    asyncio.run(run())


def test_collaboration_mcp_scope_normal_permissions_and_committed_receipts():
    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            other = await seed_analysis(sessions)
            async with client(sessions) as http:
                token = (
                    await grant(
                        http, seed, scopes=["collaboration:read", "collaboration:write"]
                    )
                )["token"]
                read_only = (await grant(http, seed, scopes=["collaboration:read"]))[
                    "token"
                ]
                projects = await call(http, token, "list_projects")
                assert projects.status_code == 200, projects.text
                assert [p["id"] for p in projects.json()["items"]] == [
                    str(seed.project.id)
                ]
                person = await http.post(
                    "/external-access/tools/create_project_person",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"id": str(uuid4()), "name": "Synthetic visitor"},
                )
                assert person.status_code == 200, person.text
                item = {
                    "id": str(uuid4()),
                    "title": "Synthetic delegated task",
                    "assignee_person_id": person.json()["id"],
                }
                assert (
                    await call(http, read_only, "create_project_work", **item)
                ).status_code == 403
                result = await call(http, token, "create_project_work", **item)
                assert result.status_code == 200, result.text
                assert result.json()["saved"] and "/work?item=" in result.json()["url"]
                assert (await call(http, token, "create_project_work", **item)).json()[
                    "id"
                ] == item["id"]
                assert (
                    await call(
                        http,
                        token,
                        "create_project_work",
                        **{**item, "title": "Changed retry"},
                    )
                ).status_code == 409
                created = await http.post(
                    "/project-work",
                    headers=browser(other.owner),
                    json={
                        "id": str(uuid4()),
                        "project_id": str(other.project.id),
                        "title": "Other private task",
                    },
                )
                assert (
                    await call(http, token, "get_project_work", id=created.json()["id"])
                ).status_code in {403, 404}
                note = {
                    "id": item["id"],
                    "request_id": str(uuid4()),
                    "expected_revision": result.json()["revision"],
                    "kind": "comment",
                    "body": "Agreed next step",
                }
                denied = await call(http, read_only, "add_project_work_note", **note)
                assert denied.status_code == 403
                move = {
                    "id": item["id"],
                    "request_id": str(uuid4()),
                    "expected_revision": note["expected_revision"],
                    "state": "done",
                    "change_reason": "User confirmed completion",
                }
                state_tool = "set_project_work_review_state"
                assert (await call(http, read_only, state_tool, **move)).status_code == 403
                # Missing acceptance criteria must not be inferred or injected.
                assert (await call(http, token, state_tool, **move)).status_code == 422
                for invalid in [{"acceptance": "Invented"}, {"state": "cancelled"}, {"change_reason": " "}]:
                    rejected = await call(http, token, state_tool, **{**move, **invalid})
                    assert rejected.status_code == 422
                for invalid in [{"kind": "acceptance"}, {"state": "done"}, {"body": "  "}]:
                    rejected = await call(
                        http, token, "add_project_work_note", **{**note, **invalid}
                    )
                    assert rejected.status_code == 422
                for tool, data in [
                    ("list_project_work_activity", {}),
                    ("add_project_work_note", note),
                    (state_tool, move),
                ]:
                    denied = await call(
                        http, token, tool, **{**data, "id": created.json()["id"]}
                    )
                    assert denied.status_code in {403, 404}
                async with sessions() as db:
                    assert await db.get(ResearchTask, UUID(item["id"]))

    asyncio.run(run())


def test_independent_mcp_client_saves_and_reads_meeting_actions():
    from mcp import ClientSession
    from mcp.client.streamable_http import streamable_http_client

    from tests.test_external_access_postgres import client as mcp_client

    async def run():
        async with database() as sessions, mcp_client(sessions) as http:
            seed = await seed_analysis(sessions)
            token = (
                await grant(
                    http, seed, scopes=["collaboration:read", "collaboration:write"]
                )
            )["token"]
            http.headers.update({"Authorization": f"Bearer {token}"})
            async with (
                streamable_http_client("http://test/mcp", http_client=http) as (
                    read,
                    write,
                    _,
                ),
                ClientSession(read, write) as session,
            ):
                await session.initialize()
                names = {tool.name for tool in (await session.list_tools()).tools}
                assert {
                    "create_meeting_with_actions",
                    "get_meeting",
                    "update_project_work",
                    "add_project_work_note",
                    "list_project_work_activity",
                    "list_project_people",
                } <= names
                identity, task_id = str(uuid4()), str(uuid4())
                sibling, source, independent = (str(uuid4()) for _ in range(3))
                collaborator = str(uuid4())
                person = await session.call_tool(
                    "create_project_person", {"id": collaborator, "name": "Synthetic reviewer"}
                )
                assert not person.isError, person
                request = {
                    "id": identity,
                    "request_id": str(uuid4()),
                    "content": {
                        "title": "Synthetic MCP meeting",
                        "occurred_at": "2020-01-01T09:00:00+08:00",
                        "body_format": "md",
                        "time_precision": "datetime",
                        "time_zone": "Asia/Shanghai",
                        "body": "## Review plan\n\nPrepare the list and audit the product in parallel.",
                        "participants": [
                            {"user_id": str(seed.owner.id)}, {"person_id": collaborator},
                        ],
                    },
                    "actions": [
                        {
                            "id": task_id,
                            "title": "Synthetic MCP action",
                            "assignee_user_id": str(seed.owner.id),
                            "collaborator_person_ids": [collaborator],
                            "dependency_ids": [source],
                            "acceptance": "Confirm the layout in both views",
                            "deadline_note": "Next meeting",
                        },
                        {"id": independent, "title": "Independent planning"},
                        {"id": sibling, "title": "Audit features", "dependency_ids": [source],
                         "acceptance": "Coverage checked"},
                        {"id": source, "title": "Collect examples", "acceptance": "Examples shared"},
                    ],
                }
                result = await session.call_tool("create_meeting_with_actions", request)
                assert not result.isError, result
                assert (
                    result.structuredContent["saved"]
                    and len(result.structuredContent["work"]) == 4
                )
                retry = await session.call_tool("create_meeting_with_actions", request)
                assert not retry.isError and len(retry.structuredContent["work"]) == 4
                read_back = await session.call_tool("get_meeting", {"id": identity})
                assert not read_back.isError
                linked = {v["item"]["id"]: v["item"] for v in read_back.structuredContent["work"]}
                assert set(linked) == {task_id, sibling, source, independent}
                assert not linked[independent]["dependency_ids"]
                assert read_back.structuredContent["body"] == request["content"]["body"]
                roster = await session.call_tool("list_project_people", {})
                assert not roster.isError and not roster.structuredContent["can_manage_accounts"]
                member = next(m for m in roster.structuredContent["members"]
                              if m["user_id"] == str(seed.owner.id))
                assert member["can_assign"] and member["person_id"] == linked[task_id]["assignee_person_id"]
                owned = await session.call_tool("list_project_work", {"person_id": member["person_id"]})
                assert not owned.isError and [i["id"] for i in owned.structuredContent["items"]] == [task_id]
                assert linked[task_id]["assignee_user_id"] == str(seed.owner.id)
                assert linked[task_id]["collaborator_person_ids"] == [collaborator]
                assert linked[task_id]["collaborator_ids"] == []
                for child in (task_id, sibling):
                    assert linked[child]["dependency_ids"] == [source]
                    early = await session.call_tool("set_project_work_review_state", {
                        "id": child, "expected_revision": linked[child]["revision"],
                        "request_id": str(uuid4()), "state": "done", "change_reason": "Too soon",
                    })
                    assert early.isError
                complete = await session.call_tool("set_project_work_review_state", {
                    "id": source, "expected_revision": linked[source]["revision"],
                    "request_id": str(uuid4()), "state": "done", "change_reason": "Examples ready",
                })
                assert not complete.isError, complete
                updated = await session.call_tool("get_meeting", {"id": identity})
                children = [v["item"] for v in updated.structuredContent["work"]
                            if v["item"]["id"] in (task_id, sibling)]
                assert len(children) == 2
                assert all(c["state"] == "pending" and c["prerequisites"][0]["state"] == "done"
                           for c in children)
                assert (
                    "saved" in read_back.structuredContent
                    and read_back.structuredContent["saved"] is False
                )
                before = (await session.call_tool("get_project_work", {"id": task_id})).structuredContent
                note = {
                    "id": task_id,
                    "expected_revision": before["revision"],
                    "request_id": str(uuid4()),
                    "kind": "progress",
                    "body": "Plan reviewed. Confirm timing next week.",
                }
                added = await session.call_tool("add_project_work_note", note)
                assert not added.isError, added
                assert added.structuredContent["url"] == before["url"]
                assert added.structuredContent["revision"] == before["revision"] + 1
                retry = await session.call_tool("add_project_work_note", note)
                assert retry.structuredContent["replayed"] is True
                stale = await session.call_tool(
                    "add_project_work_note", {**note, "request_id": str(uuid4())}
                )
                assert stale.isError
                history = await session.call_tool("list_project_work_activity", {"id": task_id})
                assert not history.isError, history
                notes = [e for e in history.structuredContent["events"] if e["kind"] == "progress"]
                assert len(notes) == 1 and notes[0]["payload"]["body"] == note["body"]
                assert "request_digest" not in notes[0]["payload"]
                after = (await session.call_tool("get_project_work", {"id": task_id})).structuredContent
                for field in ("title", "state", "assignee_user_id", "deadline_note", "acceptance"):
                    assert after[field] == before[field]
                for state in ("in_review", "done"):
                    change = {
                        "id": task_id,
                        "expected_revision": after["revision"],
                        "request_id": str(uuid4()),
                        "state": state,
                        "change_reason": "User verified both views",
                    }
                    tool = "set_project_work_review_state"
                    moved = await session.call_tool(tool, change)
                    assert not moved.isError, moved
                    after = moved.structuredContent
                    assert after["state"] == state
                    for field in ("title", "assignee_user_id", "deadline_note", "acceptance"):
                        assert after[field] == before[field]
                    replay = await session.call_tool(tool, change)
                    assert replay.structuredContent["revision"] == after["revision"]
                    stale = await session.call_tool(
                        tool, {**change, "request_id": str(uuid4())}
                    )
                    assert stale.isError
                events = await session.call_tool("list_project_work_activity", {"id": task_id})
                latest = events.structuredContent["events"][0]
                assert latest["kind"] == "updated"
                assert latest["payload"]["reason"] == "User verified both views"

    asyncio.run(run())
