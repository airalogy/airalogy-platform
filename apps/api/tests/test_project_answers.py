"""Exercise the project side-panel API on synthetic data with deterministic model IO."""

import asyncio
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from app.models.meeting import MeetingAccess
from app.models.project import ProjectRole, ProjectUser
from app.models.record import Record
from app.routers import meetings
from app.routers.depends import create_access_token
from app.services import project_answers
from sqlalchemy import delete, update

from tests.test_meetings import client, integration
from tests.test_record_analysis_postgres import add_record, database, seed_analysis


@integration
def test_project_questions_scope_chronology_citations_replay_and_revocation(
    monkeypatch,
):
    requests = []
    packets = []
    plan = {}
    reply_parts = []

    async def model(prompt, model, **kwargs):
        requests.append(kwargs["usage_context"].feature)
        if prompt.startswith("Plan a read-only"):
            return plan
        packet = json.loads(prompt.splitlines()[-1])
        packets.append(packet)
        return {
            "parts": reply_parts
            or [
                {
                    "kind": "finding",
                    "text": "Synthetic evidence",
                    "sources": list(range(1, min(10, len(packet["evidence"])) + 1)),
                }
            ]
        }

    monkeypatch.setattr(project_answers, "aira_structured_proposal", model)
    monkeypatch.setattr(meetings.config, "AI_ENABLED", True)
    monkeypatch.setattr(meetings.config, "DASHSCOPE_API_KEY", "synthetic-unused")

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            other = await seed_analysis(sessions)
            private_project_record = await add_record(
                sessions, other, 5, group="secret between projects"
            )
            record = await add_record(sessions, seed, 10, group="repeatability")
            late = await add_record(sessions, seed, 11, group="repeatability", number=2)
            async with sessions() as db:
                for r, day in [(record, 10), (late, 15)]:
                    await db.execute(
                        update(Record)
                        .where(Record.id == r.id)
                        .values(created_at_utc=datetime(2020, 3, day, 17, tzinfo=UTC))
                    )
                await db.commit()
            owner = {"Auth-Token": create_access_token(seed.owner)}
            member = {"Auth-Token": create_access_token(seed.analyst)}
            recorder = {"Auth-Token": create_access_token(seed.recorder)}
            outsider = {"Auth-Token": create_access_token(seed.outsider)}
            async with client(sessions) as http:

                async def write(path, data):
                    resp = await http.post(path, headers=owner, json=data)
                    assert resp.status_code == 200, resp.text
                    return resp.json()

                pid = str(seed.project.id)
                weekly = await write(
                    "/meetings",
                    {
                        "id": str(uuid4()),
                        "project_id": pid,
                        "title": "Weekly review",
                        "occurred_at": "2020-03-11T17:30:00Z",
                        "time_precision": "datetime",
                        "time_zone": "Asia/Shanghai",
                        "body": "Decision with its own occurrence time",
                        "visibility": "selected",
                        "access": [{"user_id": str(seed.analyst.id), "role": "viewer"}],
                    },
                )
                await write(
                    "/meetings",
                    {
                        "id": str(uuid4()),
                        "project_id": pid,
                        "title": "Secret meeting",
                        "occurred_at": "2020-03-11T20:00:00Z",
                        "visibility": "selected",
                    },
                )
                task = await write(
                    "/project-work",
                    {
                        "id": str(uuid4()),
                        "project_id": pid,
                        "title": "Instrument calibration",
                        "state": "blocked",
                        "blocker": "Awaiting fixture",
                        "next_step": "Confirm repeatability",
                        "assignee_user_id": str(seed.analyst.id),
                    },
                )
                tid = task["id"]
                await write(
                    f"/project-work/{tid}/activity",
                    {
                        "request_id": str(uuid4()),
                        "expected_revision": 1,
                        "kind": "test",
                        "body": "Repeatability test",
                        "rationale": "Synthetic evidence",
                        "outcome": "passed",
                        "occurred_at": "2020-03-11T15:00:00Z",
                        "evidence": [
                            {"kind": "record", "id": str(late.id), "version": "1"}
                        ],
                    },
                )
                move = await http.patch(
                    f"/project-work/{tid}/state",
                    headers=owner,
                    json={
                        "request_id": str(uuid4()),
                        "expected_revision": 2,
                        "state": "in_progress",
                        "change_reason": "Fixture received",
                    },
                )
                assert move.status_code == 200, move.text

                async def ask(text, headers=member, **extra):
                    body = {
                        "project_id": pid,
                        "message": text,
                        "time_zone": "Asia/Shanghai",
                        "conversation_id": str(uuid4()),
                        "request_id": str(uuid4()),
                        "expected_turns": 0,
                        **extra,
                    }
                    return await http.post(
                        "/meetings/aira/answer", headers=headers, json=body
                    ), body

                assert (await ask("status", outsider))[0].status_code == 403
                assert requests == []
                plan.update(
                    focus="progress", meeting_boundary="since", meeting_title="Weekly"
                )
                response, body = await ask("What changed since the weekly meeting?")
                assert response.status_code == 200, response.text
                saved = response.json()
                assert saved["mode"] == "question" and saved["proposal"] is None
                assert all(
                    link["href"].startswith("/")
                    for link in saved["turns"][0]["sources"]
                )
                assert packets[-1]["search"]["start"].startswith("2020-03-12T01:30:")
                assert weekly["id"] in str(saved) and "Secret meeting" not in str(
                    packets
                )
                assert private_project_record.id.hex not in str(
                    packets
                ) and "secret between projects" not in str(packets)
                assert (
                    await http.post("/meetings/aira/answer", headers=member, json=body)
                ).json() == saved
                assert len(requests) == 2
                assert (await http.get("/chats/history/global", headers=member)).json()[
                    "items"
                ][0]["kind"] == "project"

                bad_retry = await http.post(
                    "/meetings/aira/answer",
                    headers=member,
                    json={**body, "time_zone": "UTC"},
                )
                assert bad_retry.status_code == 409 and len(requests) == 2
                assert (
                    await http.get(
                        f"/meetings/aira/conversations/{saved['id']}", headers=owner
                    )
                ).status_code == 404
                plan.clear()
                plan.update(focus="progress", terms=["unrelated search"])
                response, _ = await ask(f"What is the status of #{task['work_number']}?")
                assert response.status_code == 200, response.text
                assert any(i.get("work_number") == task["work_number"] for i in packets[-1]["evidence"])
                assert "Weekly review" not in str(packets[-1]["evidence"])
                reply_parts.append({"kind": "clarification", "text": "No visible matches", "sources": []})
                response, _ = await ask("What is the status of #999?")
                reply_parts.clear()
                assert response.status_code == 200 and packets[-1]["evidence"] == []
                for focus in ("blockers", "next"):
                    plan.clear()
                    plan["focus"] = focus
                    response, _ = await ask(
                        "Is it still blocked?"
                        if focus == "blockers"
                        else "What is next?"
                    )
                    assert response.status_code == 200, response.text
                    sources = packets[-1]["evidence"]
                    assert any(
                        i.get("current_state_counts") == {"in_progress": 1}
                        for i in sources
                    )
                    assert any(i.get("state_at_event") == "blocked" for i in sources)
                    assert any(
                        i.get("current_state") == "in_progress"
                        and i["next_step"] == "Confirm repeatability"
                        and i["assignee"] == seed.analyst.name
                        for i in sources
                    )
                    assert not any(i.get("current_state") == "blocked" for i in sources)

                plan.update(
                    focus="record",
                    meeting_boundary="before",
                    meeting_title="Weekly",
                    terms=["repeatability"],
                )
                response, _ = await ask(
                    "Find the repeatability test before the last weekly review"
                )
                assert response.status_code == 200, response.text
                sources = packets[-1]["evidence"]
                assert len([s for s in sources if s["type"] == "Record"]) == 2
                assert any(
                    s.get("linked_test_occurred", "")
                    and s["submitted"] > s["linked_test_occurred"]
                    for s in sources
                )
                urls = [s["href"] for s in response.json()["turns"][0]["sources"]]
                assert any(f"/record/{late.id}/v1" in url for url in urls)

                plan.clear()
                plan.update(focus="record", terms=["repeatability"])
                reply_parts.append(
                    {
                        "kind": "clarification",
                        "text": "No visible matches",
                        "sources": [],
                    }
                )
                assert (await ask("Find records", recorder))[0].status_code == 200
                assert packets[-1]["evidence"] == []
                plan.update(focus="progress", date_to="2020-03-12", as_known_then=True)
                assert (await ask("What was known then?"))[0].status_code == 200
                assert all(
                    i.get("current_state") is None for i in packets[-1]["evidence"]
                )
                assert all(
                    i["title"] != "Weekly review" for i in packets[-1]["evidence"]
                )

                # Date-only meetings on a shared day have no trustworthy order.
                for title in ("Weekly standup A", "Weekly standup B"):
                    await write(
                        "/meetings",
                        {
                            "id": str(uuid4()),
                            "project_id": pid,
                            "title": title,
                            "occurred_at": "2021-01-02T04:00:00Z",
                            "time_precision": "date",
                            "time_zone": "Asia/Shanghai",
                        },
                    )
                plan.clear()
                plan.update(
                    focus="record", meeting_boundary="before", meeting_title="standup"
                )
                assert (await ask("before the last standup"))[0].status_code == 200
                assert packets[-1]["search"]["ambiguous_meeting_boundary"]
                assert {i["occurred"] for i in packets[-1]["evidence"]} == {
                    "2021-01-02"
                }
                plan["meeting_title"] = "standup A"
                assert (await ask("before standup A"))[0].status_code == 200
                assert (
                    packets[-1]["search"]["end_exclusive"]
                    == "2021-01-02T00:00:00+08:00"
                )
                async with sessions() as db:
                    await db.execute(
                        update(ProjectUser)
                        .where(
                            ProjectUser.project_id == seed.project.id,
                            ProjectUser.user_id == seed.recorder.id,
                        )
                        .values(role=ProjectRole.VIEWER)
                    )
                    await db.commit()
                caps = await http.get(
                    "/aira/skills",
                    headers=recorder,
                    params={"project_id": pid, "scene": "project"},
                )
                assert "project-question" in caps.json()
                assert "project-conversation" not in caps.json()
                assert (await ask("read only", recorder))[0].status_code == 200
                denied = await http.post(
                    "/meetings/aira/draft",
                    headers=recorder,
                    json={"project_id": pid, "message": "draft"},
                )
                assert denied.status_code == 403
                call_count = len(requests)
                assert (await ask("invalid zone", time_zone="Unknown/Timezone"))[
                    0
                ].status_code == 422
                assert len(requests) == call_count

                reply_parts[:] = [
                    {"kind": "finding", "text": "Made-up source", "sources": [200]}
                ]
                assert (await ask("Untrusted model result"))[0].status_code == 502
                async with sessions() as db:
                    await db.execute(
                        delete(MeetingAccess).where(
                            MeetingAccess.meeting_id == UUID(weekly["id"])
                        )
                    )
                    await db.commit()
                count = len(requests)
                assert (
                    await http.get(
                        f"/meetings/aira/conversations/{saved['id']}", headers=member
                    )
                ).status_code == 404
                assert (
                    await http.post("/meetings/aira/answer", headers=member, json=body)
                ).status_code == 404
                assert len(requests) == count

    asyncio.run(run())


def test_project_work_references():
    refs = project_answers.referenced_work
    assert refs("比较 #12 和 demo#2，还有#12。", "demo") == [2, 12]
    assert refs("outside#4", "demo") == []
    assert refs("#9999999999", "demo") == []
    assert refs("https://example.test/doc#2", "demo") is None
    assert refs("普通问题", "demo") is None
