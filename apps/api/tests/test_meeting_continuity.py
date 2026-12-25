"""Project agenda workflow using synthetic people, private evidence and an isolated model."""

import asyncio
from uuid import uuid4

from app.routers.depends import create_access_token
from app.services import meeting_plans
from tests.test_meetings import client, integration
from tests.test_record_analysis_postgres import database, seed_analysis


@integration
def test_project_meeting_continuity(monkeypatch):
    prompts = []

    async def model(prompt, *args, **kwargs):
        prompts.append(prompt)
        return {
            "briefing": "Check examples",
            "goal": "Scope",
            "topics": [{"title": "Discuss scope", "minutes": 15}],
        }

    monkeypatch.setattr(meeting_plans, "aira_structured_proposal", model)
    monkeypatch.setattr(meeting_plans.config, "DASHSCOPE_API_KEY", "synthetic-unused")
    monkeypatch.setattr(meeting_plans.config, "AI_ENABLED", True)

    async def scenario():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            owner = {"Auth-Token": create_access_token(seed.owner)}
            other = {"Auth-Token": create_access_token(seed.analyst)}
            project = str(seed.project.id)
            root = str(uuid4())
            url = f"/meetings/{root}"
            agenda = {
                "goal": "Decide scope",
                "topics": [{"title": "Plan", "speaker": "Dev", "minutes": 30}],
            }
            base = {
                "project_id": project,
                "title": "Weekly 4",
                "id": root,
                "body": "Plan review",
                "status": "held",
                "occurred_at": "2024-05-10T09:00:00Z",
                "agenda": agenda,
            }
            async with client(sessions) as http:

                async def post(path, body, headers=owner, code=200):
                    result = await http.post(path, headers=headers, json=body)
                    assert result.status_code == code, result.text
                    return result.json()

                async def read(path, headers=owner):
                    result = await http.get(path, headers=headers)
                    assert result.status_code == 200, result.text
                    return result.json()

                await post(
                    "/meetings",
                    {**base, "agenda": {"topics": [{"title": "  "}]}},
                    code=422,
                )
                await post("/meetings", base)
                task_id = str(uuid4())
                await post(
                    url + "/actions",
                    {"expected_revision": 1, "id": task_id, "title": "Prepare roadmap"},
                )
                doc = await post(
                    "/research-documents",
                    {
                        "title": "Roadmap",
                        "body": "Version one",
                        "body_format": "md",
                        "scope_type": "project",
                        "project_id": project,
                    },
                )
                doc_url = "/research-documents/" + doc["id"]
                pin = doc_url + "/overview-pin?pinned=true"
                assert (await http.put(pin, headers=other)).status_code == 403
                assert (await http.put(pin, headers=owner)).status_code == 200
                assert (
                    await read(
                        "/research-documents/overview-pins?project_id=" + project
                    )
                )["items"][0]["id"] == doc["id"]
                material = {"kind": "document", "id": doc["id"], "version": "1"}
                await post(
                    f"/project-work/{task_id}/activity",
                    {
                        "request_id": str(uuid4()),
                        "expected_revision": 1,
                        "kind": "progress",
                        "body": "Draft ready",
                        "evidence": [material],
                    },
                )
                assert (await read(url))["deliveries"][0]["label"] == "Roadmap"

                def comment(kind):
                    return {
                        "id": str(uuid4()),
                        "kind": kind,
                        "body": f"synthetic-{kind}",
                    }

                note = comment("private")
                review = {**comment("review"), "body": "    synthetic-review  \n"}
                await post(url + "/comments", note)
                await post(url + "/comments", review)
                await post(url + "/comments", review)
                await post(
                    url + "/comments",
                    {**comment("comment"), "reply_to": note["id"]},
                    other,
                    404,
                )
                await post(
                    url + "/comments",
                    {**comment("comment"), "reply_to": review["id"]},
                    other,
                )
                assert (await read(url + "/comments"))["total"] == 3
                public = await read(url + "/comments", other)
                assert public["total"] == 2 and note["body"] not in str(public)
                assert public["items"][0]["body"] == review["body"]
                assert public["items"][1]["reply_to"] == review["id"]
                assert (await read(url))["revision"] == 1
                await post(url + "/prepare", {"revision": 1}, other, 403)
                await post(url + "/prepare", {"revision": 2}, code=409)
                result = await post(
                    url + "/prepare",
                    {"revision": 1, "focus": "Prioritize roadmap review"},
                )
                assert "Prioritize roadmap review" in prompts[0]
                assert result["topics"][0]["minutes"] == 15
                assert "Roadmap v1" in prompts[0] and "Draft ready" in prompts[0]
                assert "synthetic-" not in prompts[0]
                assert "next_meeting" not in await read(url) and len(prompts) == 1
                retrospective = await post(
                    url + "/prepare", {"revision": 1, "purpose": "review"}
                )
                assert (
                    "retrospective" in prompts[-1] and "synthetic-" not in prompts[-1]
                )
                assert (
                    retrospective["briefing"]
                    and (await read(url + "/comments"))["total"] == 3
                )
                follow = {
                    "title": "Weekly 5",
                    "project_id": project,
                    "id": str(uuid4()),
                    "status": "planned",
                    "visibility": "selected",
                    "previous_id": root,
                    "agenda": {**agenda, "materials": [material]},
                }
                batch = {
                    "meeting": follow,
                    "actions": {
                        "request_id": str(uuid4()),
                        "expected_revision": 1,
                        "existing_work_ids": [task_id],
                    },
                }
                await post(
                    "/meetings",
                    {
                        **follow,
                        "agenda": {"materials": [{**material, "version": "99"}]},
                    },
                    code=422,
                )
                assert "next_meeting" not in await read(url)
                follow["agenda"]["topics"][0]["material_indexes"] = [1]
                await post("/meetings/with-actions", batch, code=422)
                follow["agenda"]["topics"][0]["material_indexes"] = [0]
                saved = await post("/meetings/with-actions", batch)
                assert saved["agenda"]["topics"][0]["material_indexes"] == [0]
                assert saved["previous_meeting"]["id"] == root
                assert saved["work"][0]["item"]["id"] == task_id
                assert (await post("/meetings/with-actions", batch))["id"] == saved[
                    "id"
                ]
                assert (await read(url))["next_meeting"]["id"] == saved["id"]
                assert "next_meeting" not in await read(url, other)
                await post("/meetings", {**follow, "id": str(uuid4())}, code=409)
                next_url = "/meetings/" + saved["id"]
                assert (
                    await http.get(next_url + "/agenda/1", headers=other)
                ).status_code == 404
                await post(
                    next_url + "/comments",
                    {**comment("comment"), "reply_to": review["id"]},
                    code=404,
                )
                update = {k: follow[k] for k in ("title", "status", "visibility")}
                changed = await http.put(
                    next_url,
                    headers=owner,
                    json={
                        **update,
                        "expected_revision": 1,
                        "agenda": {"goal": "Updated", "materials": []},
                    },
                )
                assert changed.status_code == 200, changed.text
                assert (await read(next_url + "/agenda/1"))["materials"][0][
                    "version"
                ] == "1"
                assert (await read(next_url + "/agenda/2"))["materials"] == []
                assert (
                    await http.put(
                        next_url, headers=owner, json={**update, "expected_revision": 1}
                    )
                ).status_code == 409
                assert (
                    await http.put(
                        next_url, headers=owner, json={**update, "expected_revision": 2}
                    )
                ).json()["agenda"]["goal"] == "Updated"

                await post(next_url + "/comments", comment("review"), code=422)
                # The agenda can be shared more widely than one of its references.
                # Historical reads must not expose the private title or identity.
                restricted = {
                    "kind": "document",
                    "id": saved["id"],
                    "version": "1",
                    "label": "forged",
                }
                shared = await post(
                    "/meetings",
                    {
                        **base,
                        "id": str(uuid4()),
                        "agenda": {
                            "topics": [
                                {"title": "Background", "material_indexes": [0]}
                            ],
                            "materials": [restricted],
                        },
                    },
                )
                shared_url = "/meetings/" + shared["id"]
                assert shared["agenda"]["materials"][0]["label"] == "Weekly 5"
                for path in (shared_url, shared_url + "/agenda/1"):
                    row = await read(path, other)
                    assert saved["id"] not in str(row) and "Weekly 5" not in str(row)
                    assert row.get("agenda", row)["materials"] == [
                        {"kind": "unavailable", "available": False}
                    ]

                library = "/meetings/assets/library?kind=file&project_id=" + project

                async def attach(
                    data,
                    code=200,
                    path=url,
                    payload=b"private",
                    filename="brief.txt",
                    actor=owner,
                ):
                    result = await http.post(
                        path + "/assets",
                        headers=actor,
                        data={
                            "kind": "file",
                            "request_id": str(uuid4()),
                            "revision": "1",
                            **data,
                        },
                        files={"file": (filename, payload)},
                    )
                    assert result.status_code == code, result.text
                    return result.json()

                request = {"request_id": str(uuid4())}
                first = await attach(request)
                assert (await attach(request))["id"] == first["id"]
                await attach(request, 409, payload=b"different")
                await attach({"revision": 99}, 409)
                await attach({}, 403, actor=other)
                await attach({"audience": "selected"}, 422)
                await attach(
                    {"audience": "selected", "recipients": str(seed.outsider.id)},
                    422,
                    path=shared_url,
                )
                await attach({}, 415, filename="fake.pdf")
                assert [m["id"] for m in (await read(url))["assets"]] == [first["id"]]
                assert not (await read(url, other))["assets"]
                assert not (await read(library, other))["items"]
                file_url = url + "/assets/" + first["id"]
                assert (await http.get(file_url, headers=other)).status_code == 404
                assert (await http.get(file_url, headers=owner)).content == b"private"
                assert (
                    await http.get(shared_url + "/assets/" + first["id"], headers=owner)
                ).status_code == 404
                visible = await attach(
                    {"audience": "selected", "recipients": str(seed.analyst.id)}
                )
                assert "recipients" not in visible
                assert (await read(library, other))["items"] == [
                    dict(visible, own=False)
                ]
                await attach(
                    {"kind": "document", "audience": "meeting"},
                    filename="intro.aimd",
                    payload=b"## Introduction",
                )
                assert len((await read(url, other))["assets"]) == 2
                assert (
                    await http.put(file_url + "/link?linked=false", headers=owner)
                ).status_code == 200
                assert first["id"] not in str((await read(url))["assets"])
                assert first["id"] in str(await read(library))
                assert (
                    await http.put(file_url + "/link?linked=true", headers=owner)
                ).status_code == 200
                assert len((await read(url))["assets"]) == 3
                md = "## 方案\r\n\r\n|议题|负责人|\r\n|---|---|\r\n|讨论|主持人|\r\n\r\n{{var|example: int}}".encode()
                original = await attach({}, filename="会议材料.md", payload=md)
                assert original["filename"] == "会议材料.md"
                original_url = url + "/assets/" + original["id"]
                assert (await http.get(original_url, headers=owner)).content == md
                authored = await attach({"kind": "document"}, filename="会议材料.MD", payload=md)
                assert authored["filename"] == "会议材料.aimd"
                document_url = url + "/assets/" + authored["id"]
                assert (await http.get(document_url, headers=owner)).content == md.replace(
                    b"{{var|example: int}}", b"`{{var|example: int}}`"
                )
                assert (await http.get(document_url, headers=other)).status_code == 404
                assert (await http.get(original_url, headers=other)).status_code == 404
                aimd = "    sample\n\n## Today's agenda\n- Review"
                update_root = {
                    k: v
                    for k, v in base.items()
                    if k not in ("id", "project_id", "agenda")
                }

                async def revise(number, **values):
                    response = await http.put(
                        url,
                        headers=owner,
                        json={**update_root, "expected_revision": number, **values},
                    )
                    assert response.status_code == 200, response.text
                    return response.json()

                assert (await revise(1, agenda={"body": aimd}))["agenda"][
                    "body"
                ] == aimd
                assert (await revise(2, body="Minutes"))["agenda"]["body"] == aimd
                assert (await read(url + "/agenda/1"))["topics"][0]["speaker"] == "Dev"
                await revise(
                    3,
                    participants=[
                        {"user_id": str(seed.analyst.id), "attendance": "invited"}
                    ],
                )
                assert (await http.get(file_url, headers=other)).content == b"private"
                # Adding an unexpected attendee must not grant the recording
                # or the materials intended for the original invitees.
                walk_in = {"user_id": str(seed.recorder.id), "attendance": "attended"}
                guest_headers = {"Auth-Token": create_access_token(seed.recorder)}
                attendees = [
                    {"user_id": str(seed.analyst.id), "attendance": "attended"},
                    walk_in,
                ]
                for revision in (4, 5):
                    await revise(revision, participants=attendees, body=f"Notes {revision}")
                    guest = await read(url, guest_headers)
                    assert guest["participants"][1]["attendance"] == "attended"
                    assert not guest["can_read_sources"]
                    assert (await http.get(file_url, headers=guest_headers)).status_code == 404
                    assert (await read(url, other))["can_read_sources"]
                    assert (await http.get(file_url, headers=other)).content == b"private"
                await revise(6, visibility="selected")
                assert not (await read(library, other))["items"]
                assert (await http.get(file_url, headers=other)).status_code == 404

    asyncio.run(scenario())
