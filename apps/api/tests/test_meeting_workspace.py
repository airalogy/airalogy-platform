"""Meeting identity, transcript interchange, selective disclosure and retry behavior."""

import asyncio
from uuid import uuid4

import httpx
import pytest
from app.database import get_db_session
from app.routers import meeting_sources, meeting_workspace, my_work
from app.routers.depends import create_access_token
from app.services.meeting_transcript import export_transcript, identified_cues, parse_transcript
from fastapi import FastAPI

from tests.test_meetings import integration
from tests.test_record_analysis_postgres import database, seed_analysis

VTT = """WEBVTT

00:00:01.125 --> 00:00:03.250
<v 小王>明天答复。</v>
<v Alice>收到。</v>

00:00:04.000 --> 00:00:05.000
<v 小王>再见。</v>
"""


def test_speakers_and_milliseconds_roundtrip():
    cues = parse_transcript("original.vtt", VTT.encode())
    assert [(c.speaker, c.text) for c in cues[:2]] == [
        ("小王", "明天答复。"),
        ("Alice", "收到。"),
    ]
    assert all(c.account_id is None for c in cues)
    for fmt in ("srt", "vtt"):
        assert (
            parse_transcript("copy." + fmt, export_transcript(cues, fmt).encode())
            == cues
        )
    assert cues[0].start == 1125 and cues[0].end == 3250
    assert "小王" in export_transcript(cues, "txt")
    untimed = parse_transcript("plain.txt", "张三：稍后答复".encode())
    assert untimed[0].start is None
    with pytest.raises(ValueError):
        export_transcript(untimed, "vtt")
    with pytest.raises(ValueError):
        parse_transcript(
            "bad.srt",
            b"1\n00:00:01,000 --> 00:00:02,000\nGood\n\n2\nINVALID --> 00:00:04,100\nBad\n",
        )


def test_srt_time_point_preserves_text_and_exact_milliseconds():
    original = b"1\n00:00:01,125 --> 00:00:01,125\nNote.\n"
    cues = parse_transcript("point.srt", original)
    assert [(c.start, c.end, c.text) for c in cues] == [(1125, 1125, "Note.")]
    assert parse_transcript("copy.srt", export_transcript(cues, "srt").encode()) == cues
    playback = parse_transcript("copy.vtt", export_transcript(cues, "vtt").encode())
    assert playback[0].end == 1126 and cues[0].end == 1125
    with pytest.raises(ValueError, match="Cue 2: end time precedes start time"):
        parse_transcript(
            "bad.srt", original + b"\n2\n00:00:02,000 --> 00:00:01,999\nError.\n"
        )


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("call.txt", "主持人(00:00:01): 嗯，明白了", "Line 1: convert"),
        ("call.txt", "来宾（00:05:01）：\n下周见", "Line 1: convert"),
        ("call.txt", "1\n00:00:01,000 --> 00:00:02,000\nOK", "Line 2: timed"),
        ("call.txt", "\ufeffWEBVTT\r\n", "Line 1: timed"),
        ("call.txt", "data\0data", "binary"),
        (
            "call.srt",
            "1\n00:00:01,000 --> 00:00:02,000\nOK\n\n2\n00:00:03,000 -> 00:00:05,000\nhello",
            "line 6",
        ),
        (
            "call.srt",
            "1\n00:00:01,000 --> 00:00:02,000\nOK\n\n2\n00:00:03,000 --> 00:00:04,000\n",
            "line 5",
        ),
        (
            "call.vtt",
            "WEBVTT\n\n00:00:01.000 --> 00:00:02.000\nOK\n\nbroken --> 00:00:04.000\nhello",
            "line 6",
        ),
    ],
)
def test_transcript_rejects_damaged_or_mislabeled_timing(name, data, message):
    with pytest.raises(ValueError, match=message):
        parse_transcript(name, data.encode())


def test_mac_line_endings_and_utf8_bom():
    cues = parse_transcript(
        "meeting.srt", "\ufeff1\r00:00:01,000 --> 00:00:02,000\rHi".encode()
    )
    assert [(cue.start, cue.end, cue.text) for cue in cues] == [(1000, 2000, "Hi")]


def test_informal_conversation_is_valid_untimed_text():
    data = "嗯……\n来宾：明天 09:30 再聊？\n好的！".encode()
    cues = parse_transcript("call.TXT", data)
    assert [(cue.speaker, cue.text) for cue in cues] == [
        ("", "嗯……"),
        ("来宾", "明天 09:30 再聊？"),
        ("", "好的！"),
    ]
    assert all(cue.start is None and cue.end is None for cue in cues)


def test_match_prefers_attending_accounts_and_preserves_ambiguity():
    def person(id, participant):
        return dict(
            id=id, name="小王", username=id, aliases=["王"], participant=participant
        )

    cues = [{"speaker": "小王"}, {"speaker": "王"}, {"speaker": "游客"}]
    people = [person("other", False), person("one", True), person("two", True)]
    matches = meeting_sources.suggestions(cues, people)
    assert matches == {
        "小王": ["one", "two", "other"],
        "王": ["one", "two", "other"],
        "游客": [],
    }
    assert meeting_sources.suggestions([{"speaker": "＠ＯＮＥ"}], people) == {
        "＠ＯＮＥ": ["one"]
    }


def test_preexisting_transcript_segments_have_stable_distinct_citation_targets():
    meeting = uuid4()
    previous = [dict(text="Same", start=100), dict(text="Same", start=100), dict(text="Untimed", start=None)]
    identified = identified_cues(meeting, previous)
    assert len({c["segment_id"] for c in identified}) == len(previous)
    assert identified_cues(meeting, previous) == identified
    assert identified_cues(meeting, identified[::-1]) == identified[::-1]
    assert all("segment_id" not in c for c in previous)


@integration
def test_previously_shared_markdown_edition_stays_pinned_after_edit():
    from datetime import UTC, datetime

    from app.models.meeting_workspace import MeetingSpace
    from app.services.meeting_workspace import add_minutes_edition

    async def exercise():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            async with sessions() as db:
                original = "    Indented example\n\n{{var|example}}\n"
                room = MeetingSpace(
                    id=uuid4(), lab_id=seed.lab.id, owner_id=seed.owner.id,
                    title="Prior minutes", occurred_at=datetime.now(UTC), digest="0" * 64,
                    body_format="md", body=original, revision=1,
                )
                db.add(room)
                await db.flush()
                add_minutes_edition(db, room)
                await db.commit()
                share = meeting_workspace.Share(revision=1, users=[seed.recorder.id])
                await meeting_workspace.share_minutes(room.id, share, seed.owner, db)

                # A legacy client might not send a format on update.
                update = meeting_workspace.Room(
                    id=room.id, lab_id=room.lab_id, title="Revised minutes",
                    occurred_at=room.occurred_at, body=original, expected_revision=1,
                )
                current = await meeting_workspace.save_room(room.id, update, seed.owner, db)
                assert current["revision"] == 2 and current["body_format"] == "aimd"
                assert current["body"] == "    Indented example\n\n`{{var|example}}`\n"
                shared = await meeting_workspace.get_room(room.id, seed.recorder, db)
                assert shared["revision"] == 1 and shared["body_format"] == "md"
                assert shared["body"] == original and not shared["can_read_sources"]

    asyncio.run(exercise())


@integration
def test_organization_conversation_and_independent_audiences(monkeypatch):
    from datetime import timedelta

    from app.models.project import Project, ProjectRole, ProjectType, ProjectUser
    from app.models.project_guest import ProjectGuest
    from app.models.user import User
    from app.services import transcript_minutes
    from app.services.single_lab import utcnow

    blobs = {}

    async def upload(key, stream, mime, size, backend):
        blobs[key] = stream.read()

    async def playback(key, backend):
        yield blobs[key]

    async def ai(prompt, model, **kwargs):
        assert "明天答复" in prompt
        if prompt.startswith("Verify"):
            return {"supported": [1]}
        return {
            "title": "Draft only",
            "sections": [{
                "kind": "actions", "heading": "待办",
                "points": [{"text": "明天答复", "source": {"segment": 2, "quote": "明天答复。"}}],
            }],
        }

    monkeypatch.setattr(meeting_sources, "upload_file", upload)
    monkeypatch.setattr(meeting_sources, "get_file_with_stream", playback)
    monkeypatch.setattr(meeting_sources, "require_ai_enabled", lambda: None)
    monkeypatch.setattr(transcript_minutes, "aira_structured_proposal", ai)
    monkeypatch.setattr(meeting_sources, "enabled_chat_model_types", lambda: (1,))

    async def run():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            app = FastAPI()
            for module in (meeting_workspace, meeting_sources, my_work):
                app.include_router(module.router)

            async def session():
                async with sessions() as db:
                    yield db

            app.dependency_overrides[get_db_session] = session
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app), base_url="http://test"
            ) as http:

                async def call(method, path, who=seed.owner, code=200, **kwargs):
                    response = await http.request(
                        method,
                        path,
                        headers={"Auth-Token": create_access_token(who)},
                        **kwargs,
                    )
                    assert response.status_code == code, response.text
                    return response

                def uid(user):
                    return str(user.id)

                room_id = str(uuid4())
                base = "/meeting-workspace/rooms/" + room_id
                org = str(seed.lab.id)
                room = dict(
                    id=room_id,
                    lab_id=org,
                    title="Strategy",
                    body="Approved summary",
                    occurred_at="2023-01-10T10:00:00Z",
                    body_format="md",
                    expected_revision=0,
                    participants=[uid(seed.analyst)],
                    project_ids=[],
                )
                assert (await call("PUT", base, json=room)).json()["body_format"] == "aimd"
                assert (await call("PUT", base, json=room)).json()["revision"] == 1
                await call("GET", base, seed.analyst)
                await call("GET", base, seed.outsider, 404)
                original = VTT.replace("小王", seed.recorder.name).encode()
                await call(
                    "POST",
                    base + "/transcript",
                    files={"file": ("meeting.vtt", original)},
                )
                cues = (await call("GET", base + "/sources", seed.analyst)).json()[
                    "transcript"
                ]["cues"]
                assert all(c["account_id"] is None for c in cues)
                choices = (await call("GET", base + "/speakers")).json()
                assert choices["matches"][seed.recorder.name] == [uid(seed.recorder)]
                before = (await call("GET", base + "/sources", seed.analyst)).json()["transcript"]
                assert before["linked_usernames"] == {}
                assert all(c["account_id"] is None for c in before["cues"])
                cues[0]["account_id"] = uid(seed.recorder)
                bad = [dict(cues[0], account_id=uid(seed.outsider))]
                await call(
                    "PUT",
                    base + "/transcript",
                    json=dict(expected_revision=1, cues=bad),
                    code=422,
                )
                edit = dict(expected_revision=1, cues=cues)
                await call("PUT", base + "/transcript", json=edit)
                await call("PUT", base + "/transcript", json=edit, code=409)
                confirmed = (await call("GET", base + "/sources", seed.analyst)).json()["transcript"]
                assert confirmed["linked_usernames"] == {uid(seed.recorder): seed.recorder.username}
                assert confirmed["cues"][0]["account_name"] == seed.recorder.name
                assert confirmed["cues"][1]["account_id"] is None
                assert [c["segment_id"] for c in confirmed["cues"]] == [
                    c["segment_id"] for c in cues
                ]
                for invalid in ([cues[0], cues[0]], [dict(cues[0], segment_id=str(uuid4()))]):
                    await call("PUT", base + "/transcript", json=dict(expected_revision=2, cues=invalid), code=422)
                reordered = [dict(cues[1], text="Corrected response"), cues[0], cues[2]]
                await call("PUT", base + "/transcript", json=dict(expected_revision=2, cues=reordered))
                updated = (await call("GET", base + "/sources")).json()["transcript"]["cues"]
                assert [(c["segment_id"], c["text"]) for c in updated] == [
                    (c["segment_id"], c["text"]) for c in reordered
                ]
                assert (
                    await call("GET", base + "/transcript/original")
                ).content == original
                recording = b"RIFF-synthetic-file"
                await call(
                    "POST",
                    base + "/audio",
                    files={"file": ("recording.wav", recording)},
                )
                assert (
                    await call("GET", base + "/audio", seed.analyst)
                ).content == recording
                proposal = (await call("POST", base + "/draft?locale=zh")).json()
                assert proposal["actions"] == ["明天答复"]
                assert f"[查看原话](#meeting-cue-{updated[1]['segment_id']})" in proposal["body"]

                async def edit_during_draft(prompt, model, **kwargs):
                    if prompt.startswith("Draft"):
                        await call("PUT", base + "/transcript", json=dict(
                            expected_revision=3, cues=[dict(reordered[0], text="Edited"), *reordered[1:]]
                        ))
                    return await ai(prompt, model, **kwargs)

                with monkeypatch.context() as patch:
                    patch.setattr(transcript_minutes, "aira_structured_proposal", edit_during_draft)
                    await call("POST", base + "/draft", code=409)
                assert (await call("GET", base)).json()["body"] == "Approved summary"
                for path in (
                    "",
                    "/sources",
                    "/audio",
                    "/speakers",
                    "/transcript/vtt",
                    "/actions",
                ):
                    await call("GET", base + path, seed.recorder, 404)
                assert (
                    "Strategy"
                    not in (
                        await call(
                            "GET", "/my-work?period=past&scope=visible", seed.recorder
                        )
                    ).text
                )
                task_id = str(uuid4())
                action = dict(
                    id=task_id,
                    title="Send agenda",
                    due="2023-01-11",
                    audience="selected",
                    expected_revision=1,
                    assignee_id=uid(seed.recorder),
                )
                await call("POST", base + "/actions", json=action)
                await call("POST", base + "/actions", json=action)
                task = "/meeting-workspace/tasks/" + task_id
                result = (await call("GET", task, seed.recorder)).json()
                assert result["title"] == "Send agenda" and "meeting_id" not in result
                await call("GET", task, seed.analyst, 404)
                todos = (
                    await call("GET", "/my-work?view=todos", seed.recorder)
                ).json()["items"]
                assert [item["id"] for item in todos].count(task_id) == 1
                calendar = "/my-work/calendar?date_from=2023-01-10&date_to=2023-01-11"
                assigned = (await call("GET", calendar, seed.recorder)).json()
                assert [row["id"] for row in assigned["todos"]] == [task_id]
                assert assigned["meetings"] == [] and "Strategy" not in str(assigned)
                assert task_id not in (await call("GET", calendar, seed.analyst)).text
                await call(
                    "PATCH",
                    task,
                    seed.recorder,
                    json=dict(expected_revision=1, state="done"),
                )
                await call("GET", task + "/activity", seed.analyst, 404)
                await call("PATCH", task, seed.analyst, 404, json=dict(expected_revision=2, note="no"))
                reopen = dict(expected_revision=2, request_id=str(uuid4()), state="pending", note="Recheck")
                for _ in range(2):
                    saved = (await call("PATCH", task, seed.recorder, json=reopen)).json()
                    assert saved["revision"] == 3
                await call("PATCH", task, seed.recorder, 409, json={**reopen, "note": "different"})
                plan = dict(expected_revision=3, due=None, long_term=True, plan_week=None, note="Later")
                await call("PATCH", task, seed.recorder, json=plan)
                queue = (await call("GET", "/my-work?view=todos&focus=long", seed.recorder)).json()
                assert [t["id"] for t in queue["items"]] == [task_id]
                comment = dict(expected_revision=4, note="Sent", request_id=str(uuid4()))
                await call("PATCH", task, seed.recorder, json=comment)
                await call("PATCH", task, seed.recorder, 409, json={
                    **comment, "due": None, "plan_week": None, "long_term": False
                })
                await call("PATCH", task, seed.recorder, json=dict(expected_revision=5, state="cancelled", note="Duplicate"))
                history = (await call("GET", task + "/activity")).json()
                assert history["total"] == 5
                closed_path = "/my-work?view=todos&focus=closed"
                closed = (await call("GET", closed_path, seed.recorder)).json()["items"]
                assert [t["id"] for t in closed] == [task_id]
                assert closed[0]["status"] == "cancelled" and not closed[0]["meetings"]
                assert task_id not in (await call("GET", closed_path, seed.analyst)).text
                assert history["events"][2]["payload"]["previous_plan"]["long_term"] is False
                assert [e["payload"]["body"] for e in history["events"]][:3] == ["Duplicate", "Sent", "Later"]
                await call("PATCH", task, seed.recorder, json=dict(expected_revision=6, state="pending"))
                await call("PATCH", task, seed.recorder, json=dict(expected_revision=7, state="on_hold"))
                assert (await call("GET", task, seed.recorder)).json()["resume_state"] == "pending"
                for state in ["blocked", "cancelled", "in_review"]:
                    await call("PATCH", task, seed.recorder, 422, json=dict(expected_revision=8, state=state))
                await call("PATCH", task, seed.recorder, json=dict(expected_revision=8, state="pending"))
                await call("PATCH", task, seed.recorder, json=dict(expected_revision=9, state="done"))
                assert not (await call("GET", "/my-work?view=todos&focus=long", seed.recorder)).json()["items"]
                private_id = str(uuid4())
                await call(
                    "POST",
                    base + "/actions",
                    json=dict(id=private_id, title="Private memo", due="2023-01-11", expected_revision=1),
                )
                await call(
                    "GET", "/meeting-workspace/tasks/" + private_id, seed.analyst, 404
                )
                assert private_id in (await call("GET", calendar)).text
                assert private_id not in (await call("GET", calendar, seed.analyst)).text
                mine = (await call("GET", "/my-work?period=past")).json()["items"]
                assert (
                    next(item["open_count"] for item in mine if item["id"] == room_id)
                    == 1
                )
                await call(
                    "PUT",
                    base + "/share",
                    json=dict(revision=1, users=[uid(seed.recorder)]),
                )
                room.update(
                    expected_revision=1,
                    body=proposal["body"],
                    title="New private title",
                    project_ids=[str(seed.project.id)],
                )
                await call("PUT", base, json=room)
                result = (await call("GET", base, seed.recorder)).json()
                assert (
                    result["body"] == "Approved summary"
                    and result["title"] == "Strategy"
                )
                assert result["project_ids"] == [] and not result["can_read_sources"]
                await call("GET", base + "/sources", seed.recorder, 404)

                async def agenda_ids(who, query):
                    items = (await call("GET", "/my-work?" + query, who)).json()[
                        "items"
                    ]
                    return {item["id"]: item for item in items}

                assert room_id not in await agenda_ids(
                    seed.recorder, "period=all&scope=mine"
                )
                received = await agenda_ids(seed.recorder, "view=shared&period=all")
                assert received[room_id]["title"] == "Strategy"
                assert received[room_id]["open_count"] == 0
                assert room_id in await agenda_ids(
                    seed.analyst, "period=all&scope=mine"
                )
                assert room_id not in await agenda_ids(
                    seed.analyst, "view=shared&period=all"
                )
                assert room_id not in await agenda_ids(
                    seed.outsider, "view=shared&period=all"
                )
                await call("PUT", base + "/share", json=dict(revision=2, users=[uid(seed.recorder)]))
                shared = (await call("GET", base, seed.recorder)).json()
                assert shared["body"] == proposal["body"] and not shared["can_read_sources"]
                await call("GET", base + "/sources", seed.recorder, 404)
                await call("GET", base + "/audio", seed.recorder, 404)
                await call("POST", base + "/draft", seed.recorder, 404)
                await call("PUT", base + "/share", json=dict(revision=2, users=[]))
                assert room_id not in await agenda_ids(
                    seed.recorder, "view=shared&period=all"
                )
                await call("GET", base, seed.recorder, 404)
                public_id = str(uuid4())
                project_action = dict(
                    id=public_id,
                    title="Project issue",
                    audience="project",
                    expected_revision=2,
                    project_id=str(seed.project.id),
                    assignee_id=uid(seed.analyst),
                )
                await call("POST", base + "/actions", json=project_action)
                await call("POST", base + "/actions", json=project_action)
                result = (await call("GET", base + "/actions", seed.analyst)).json()
                assert [item["id"] for item in result] == [public_id]
                agenda = (
                    await call(
                        "GET",
                        "/my-work?period=past&project_id=" + str(seed.project.id),
                        seed.analyst,
                    )
                ).json()
                assert room_id in [item["id"] for item in agenda["items"]]
                await call("GET", base, seed.recorder, 404)
                async with sessions() as db:
                    project = Project(
                        id=uuid4(),
                        lab_id=seed.lab.id,
                        uid="other_" + uuid4().hex,
                        name="Other",
                        type=ProjectType.PRIVATE,
                        create_user_id=seed.owner.id,
                    )
                    db.add(project)
                    await db.flush()
                    db.add(
                        ProjectUser(
                            project_id=project.id,
                            user_id=seed.owner.id,
                            create_user_id=seed.owner.id,
                            role=ProjectRole.OWNER,
                        )
                    )
                    outsider = await db.get(User, seed.outsider.id)
                    outsider.project_guest = True
                    grant = ProjectGuest(
                        user_id=outsider.id,
                        project_id=seed.project.id,
                        role=ProjectRole.EXPLORER,
                    )
                    db.add(grant)
                    await db.commit()
                room.update(
                    expected_revision=2,
                    project_ids=[str(seed.project.id), str(project.id)],
                )
                await call("PUT", base, json=room)
                assert (await call("GET", base, seed.analyst)).json()[
                    "project_ids"
                ] == [str(seed.project.id)]
                choices = (await call("GET", base + "/speakers")).json()
                assert uid(seed.outsider) in {p["id"] for p in choices["people"]}
                guest_task = str(uuid4())
                delegated = {
                    **action,
                    "id": guest_task,
                    "expected_revision": 3,
                    "assignee_id": uid(seed.outsider),
                }
                await call(
                    "POST",
                    base + "/actions",
                    json={**delegated, "project_id": str(project.id)},
                    code=422,
                )
                await call(
                    "POST",
                    base + "/actions",
                    json={**delegated, "project_id": str(seed.project.id)},
                )
                guest_path = "/meeting-workspace/tasks/" + guest_task
                await call("GET", guest_path, seed.outsider)
                await call("GET", base + "/sources", seed.outsider, 403)
                async with sessions() as db:
                    grant = await db.get(
                        ProjectGuest, (seed.outsider.id, seed.project.id)
                    )
                    grant.access_until = utcnow() - timedelta(minutes=1)
                    await db.commit()
                await call("GET", guest_path, seed.outsider, 404)

    asyncio.run(run())
