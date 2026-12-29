"""Private Aira drafts must never act as a shared object or an authorization grant."""

import asyncio
import os
from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models.chat import AiraDraft, Chat, ChatType
from app.models.meeting import MeetingConversation
from app.models.research_document import ResearchDocument
from app.routers import aira_drafts as api, research_documents as docs
from app.routers.document_writing import WritingRequest, writing_source
from app.services import aira_drafts as drafts
from tests.test_record_analysis_postgres import database, seed_analysis

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)


def test_document_conflict_restoration_and_atomic_confirmation():
    async def exercise():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            key, parent = uuid4(), uuid4()
            async with sessions() as db:
                db.add(Chat(id=parent, user_id=seed.owner.id, type=ChatType.QA, model={}, model_type=1))
                await db.commit()
                row = await drafts.write(db, seed.owner, key, "document", 0, None, parent,
                                         {"title": "First", "body": "Original"})
                await db.commit()
                assert row.revision == 1
                request = WritingRequest(expected_revision=1, instruction="Polish")
                assert await writing_source(db, seed.owner, key, request, private=True) == (
                    "First", "Original", None, None,
                )
                for actor, extra, status in [
                    (seed.outsider, {}, 404), (seed.owner, {"expected_revision": 2}, 409),
                    (seed.owner, {"edit_token": uuid4()}, 404),
                ]:
                    with pytest.raises(HTTPException) as error:
                        await writing_source(db, actor, key, request.model_copy(update=extra), private=True)
                    assert error.value.status_code == status
                assert not await db.get(ResearchDocument, key)
                assert not await api.recent(seed.outsider, db, parent=parent)
                assert not await api.recent(seed.owner, db)
                assert (await api.recent(seed.owner, db, parent=parent))[0]["id"] == key
                for op in (api.read(key, seed.outsider, db), api.discard(key, 1, seed.outsider, db)):
                    with pytest.raises(HTTPException) as exc:
                        await op
                    assert exc.value.status_code == 404
                for revision in (1, 2):
                    await api.edit(key, api.Edit(revision=revision, title="Second", body=str(revision)), seed.owner, db)
                saved = await api.read(key, seed.owner, db)
                assert [v["revision"] for v in saved["versions"]] == [3, 1]
                assert saved["content"]["body"] == "2"
                assert await api.preview_version(key, 1, 3, seed.owner, db) == {"title": "First", "body": "Original"}
                for actor, version, rev, status in [(seed.outsider, 1, 3, 404), (seed.owner, 2, 3, 409),
                                                     (seed.owner, 1, 2, 409)]:
                    with pytest.raises(HTTPException) as exc:
                        await api.preview_version(key, version, rev, actor, db)
                    assert exc.value.status_code == status
                assert await api.read(key, seed.owner, db) == saved
                assert saved["expires_at"] - saved["updated_at"] == timedelta(days=30)
            async with sessions() as db:
                with pytest.raises(HTTPException) as exc:
                    await api.edit(key, api.Edit(revision=1, title="Stale", body="Old tab"), seed.owner, db)
                assert exc.value.status_code == 409
            async with sessions() as db:
                result = await api.restore(key, 1, 3, seed.owner, db)
                assert result["content"]["body"] == "Original" and result["revision"] == 4
                params = docs.DocumentCreate(id=key, scope_type="personal", title="First",
                                             body="Original", aira_draft_revision=4)
                with pytest.raises(HTTPException) as exc:
                    await docs.create_document(params.model_copy(update={"aira_draft_revision": 3}), seed.owner, db)
                assert exc.value.status_code == 409
            async with sessions() as db:
                first = await docs.create_document(params, seed.owner, db)
                retry = await docs.create_document(params, seed.owner, db)
                assert first["id"] == retry["id"] == str(key)
                assert not await db.get(AiraDraft, key)
                assert (await db.get(Chat, parent)).messages == []
    asyncio.run(exercise())


def test_task_protocol_and_meeting_expire_without_touching_history():
    async def exercise():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            chat_id = uuid4()
            async with sessions() as db:
                db.add(MeetingConversation(id=chat_id, user_id=seed.owner.id, project_id=seed.project.id,
                       title="Synthetic", turns=[{"mode": "draft", "user": "Plan", "reply": "Ready"}]))
                await db.commit()
                row = await drafts.write(db, seed.owner, uuid4(), "meeting", 0, seed.project.id,
                                         chat_id, {"title": "Minutes", "body": "Check", "actions": []})
                await db.commit()
                meeting = row.id
                for content in (
                    {"kind": "protocol-draft", "title": "A", "question": "Outline", "valid": True, "content": "# A"},
                    {"kind": "draft", "title": "Task", "question": "Compare", "project_id": seed.project.id,
                     "goal": "Review", "criteria": "Checked", "stops": ""},
                ):
                    key = uuid4()
                    params = api.ToolSave(project=seed.project.id, parent=chat_id, revision=0, content=content)
                    await api.save_tool(key, params, seed.owner, db)
                    assert (await api.read(key, seed.owner, db))["content"]["title"] == content["title"]
                    if content["kind"] == "protocol-draft":
                        assert await api.preview_version(key, 1, 1, seed.owner, db) == {"title": "A", "body": "# A"}
                        proposal = WritingRequest(expected_revision=1, instruction="Check")
                        source = await writing_source(db, seed.owner, key, proposal, private=True)
                        assert source[:2] == ("A", "# A")
                        assert source[-1] == seed.project.id
                        await api.discard(key, 1, seed.owner, db)
                        assert not await db.get(AiraDraft, key)
                stamp = drafts.now() - timedelta(days=31)
                for k in (meeting, key):
                    (await db.get(AiraDraft, k)).updated_at = stamp
                await db.commit()
                with pytest.raises(HTTPException) as exc:
                    await api.read(key, seed.owner, db)
                assert exc.value.status_code == 404
                assert not await api.recent(seed.owner, db, seed.project.id, chat_id)
                assert await drafts.expire_aira_batch(db) >= 2
            async with sessions() as db:
                assert not await db.get(AiraDraft, meeting)
                assert not await db.get(AiraDraft, key)
                assert len((await db.get(MeetingConversation, chat_id)).turns) == 1
    asyncio.run(exercise())


def test_history_bounds_and_unchanged_content_do_not_extend_lifetime(monkeypatch):
    row = AiraDraft(revision=0, versions=[])
    for i in range(12):
        drafts.append(row, {"title": str(i)})
    assert [item["revision"] for item in row.versions] == list(range(3, 13))

    last_edit = row.updated_at
    monkeypatch.setattr(drafts, "now", lambda: last_edit + timedelta(days=12))
    drafts.append(row, {"title": "11"})
    assert row.revision == 12 and row.updated_at == last_edit
    monkeypatch.setattr(drafts, "MAX_STORAGE", 200)
    drafts.append(row, {"title": "新" * 70})
    assert len(row.versions) == 1 and row.versions[0]["revision"] == 13
    assert row.updated_at == last_edit + timedelta(days=12)
