"""Exercise the real document scope, stale revisions and draft-only Aira boundary."""

import asyncio
import os
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.models.chat import ChatModelType
from app.routers import research_documents as documents
from app.routers import survey_notes as survey
from tests.test_record_analysis_postgres import database, seed_analysis

pytestmark = pytest.mark.skipif(
    not os.getenv("RESOURCE_TEST_DATABASE_URL"), reason="Isolated PostgreSQL required"
)


def test_draft_uses_current_document_and_rechecks_it_after_model_call(monkeypatch):
    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions)
            async with sessions() as db:
                original = await documents.create_document(
                    documents.DocumentCreate(
                        title="Original note",
                        body="Previously reviewed",
                        scope_type="project",
                        project_id=scope.project.id,
                    ),
                    scope.owner,
                    db,
                )
            doc_id = UUID(original["id"])
            request = survey.SurveyRequest(
                document_id=doc_id,
                expected_revision=1,
                instruction="Compare the reports",
                conversational=True,
                conversation="user: Earlier question",
                references=["Source A | Observed in both samples."],
            )
            monkeypatch.setattr(
                survey, "enabled_chat_model_types", lambda: (ChatModelType.BASIC,)
            )

            async def allow_model(*args):
                pass

            monkeypatch.setattr(survey, "check_model_usage", allow_model)
            changing = False
            calls = []

            async def model(prompt, name, *, usage_context, max_response_bytes):
                assert "Previously reviewed" in prompt and "Source A" in prompt
                assert str(usage_context.project_id) == str(scope.project.id)
                calls.append(1)
                if changing:
                    async with sessions() as writer:
                        await documents.update_document(
                            doc_id,
                            documents.DocumentUpdate(
                                expected_revision=1,
                                title="Original note",
                                body="A newer revision",
                            ),
                            scope.owner,
                            writer,
                        )
                return {
                    "title": "Comparison",
                    "findings": [{"text": "Two samples", "sources": [1]}],
                    "questions": [],
                }

            monkeypatch.setattr(survey, "aira_structured_proposal", model)
            async with sessions() as db:
                with pytest.raises(HTTPException) as denied:
                    await survey.preview(request, scope.outsider, db)
                assert denied.value.status_code in (403, 404)
            assert not calls
            async with sessions() as db:
                draft = await survey.preview(request, scope.owner, db)
                assert "Two samples [1]" in draft["body"]
                assert draft["answer"] == "Two samples [1]"
            async with sessions() as db:
                receipt = await documents.save_editing_draft(
                    doc_id,
                    documents.EditingDraftRequest(
                        base_revision=1,
                        content=documents.DocumentContent(title="Working", body="Private text"),
                    ),
                    scope.owner, db,
                )
                private = request.model_copy(update={"edit_token": UUID(receipt["token"])})
                assert "Private text" in (await survey.survey_context(db, scope.owner, private))[0]
                assert "Private text" not in (await survey.survey_context(db, scope.owner, request))[0]
                with pytest.raises(HTTPException) as stale:
                    await survey.survey_context(db, scope.owner, request.model_copy(update={"edit_token": doc_id}))
                assert stale.value.status_code == 409
            async with sessions() as db:
                saved = await documents.get_document(doc_id, scope.owner, db)
                assert saved["revision"] == 1 and saved["body"] == "Previously reviewed"
            changing = True
            async with sessions() as db:
                with pytest.raises(HTTPException) as stale:
                    await survey.preview(request, scope.owner, db)
                assert stale.value.status_code == 409
            assert len(calls) == 2

    asyncio.run(exercise())


def test_long_read_rechecks_revision_before_sending_the_next_batch(monkeypatch):
    from unittest.mock import AsyncMock

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions)
            async with sessions() as db:
                doc = await documents.create_document(
                    documents.DocumentCreate(
                        title="Long note", body="First" + "x" * 38000 + "Last", scope_type="personal"
                    ), scope.owner, db,
                )
            doc_id = UUID(doc["id"])

            async def change_during_read(prompt, *args, **kwargs):
                assert "First" in prompt and "Last" not in prompt
                async with sessions() as db:
                    await documents.update_document(
                        doc_id, documents.DocumentUpdate(title="Revised", body="New", expected_revision=1),
                        scope.owner, db,
                    )
                return {"notes": []}

            model = AsyncMock(side_effect=change_during_read)
            monkeypatch.setattr(survey, "enabled_chat_model_types", lambda: (ChatModelType.BASIC,))
            monkeypatch.setattr(survey, "check_model_usage", AsyncMock())
            monkeypatch.setattr(survey, "aira_structured_proposal", model)
            async with sessions() as db:
                request = survey.SurveyRequest(
                    document_id=doc_id, expected_revision=1, instruction="Review", read_all=True,
                )
                with pytest.raises(HTTPException) as conflict:
                    await survey.preview(request, scope.owner, db)
                assert conflict.value.status_code == 409
                model.assert_awaited_once()

    asyncio.run(exercise())


def test_library_sources_cannot_cross_audience_or_include_restricted_material():
    from uuid import uuid4

    from app.models.knowledge import Paper, PaperLibraryEntry

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions)
            async with sessions() as db:
                paper = Paper(
                    title="Synthetic comparison",
                    abstract="Two observations.",
                    candidate_fingerprint=uuid4().hex,
                )
                db.add(paper)
                await db.flush()
                entry = PaperLibraryEntry(
                    paper_id=paper.id,
                    scope_type="project",
                    lab_id=scope.lab.id,
                    project_id=scope.project.id,
                    visibility="project",
                    imported_by_user_id=scope.owner.id,
                    source_type="manual",
                    notes="Personal commentary must stay out",
                )
                db.add(entry)
                await db.commit()
                request = survey.SurveyRequest(
                    instruction="Analyze",
                    project_id=scope.project.id,
                    paper_ids=[entry.id],
                )
                _, sources, _, _ = await survey.survey_context(db, scope.owner, request)
                assert sources == [
                    {"label": "Synthetic comparison", "excerpt": "Two observations."}
                ]
                with pytest.raises(HTTPException) as wrong_scope:
                    await survey.survey_context(
                        db, scope.owner, request.model_copy(update={"project_id": None})
                    )
                assert wrong_scope.value.status_code == 404
                entry.visibility = "restricted"
                await db.commit()
                with pytest.raises(HTTPException) as restricted:
                    await survey.survey_context(db, scope.owner, request)
                assert restricted.value.status_code == 404

    asyncio.run(exercise())


def test_follow_up_uses_complete_short_text_and_invalidates_history_on_version_or_scope_change(monkeypatch):
    from unittest.mock import AsyncMock
    from app.services import aira_history

    store = {}

    async def get(key):
        return store.get(key, {})

    async def put(key, data):
        store[key] = data
        return True

    monkeypatch.setattr(aira_history, "_read", get)
    monkeypatch.setattr(aira_history, "_write", put)
    monkeypatch.setattr(survey, "enabled_chat_model_types", lambda: (ChatModelType.BASIC,))
    monkeypatch.setattr(survey, "check_model_usage", AsyncMock())
    prompts = []

    async def ask(prompt, *args, **kwargs):
        prompts.append(prompt)
        return {
            "title": "Summary", "questions": [],
            "findings": [{"text": "Earlier judgement" if len(prompts) == 1 else "Follow up",
                          "sources": [], "sections": [1]}],
        }

    monkeypatch.setattr(survey, "aira_structured_proposal", ask)

    async def exercise():
        async with database() as sessions:
            scope = await seed_analysis(sessions)
            async with sessions() as db:
                doc = await documents.create_document(
                    documents.DocumentCreate(
                        title="Test", body="## Short\n" + "test " * 400 + "OLD_END",
                        scope_type="project", project_id=scope.project.id,
                    ), scope.owner, db,
                )
            key = UUID(doc["id"])
            request = survey.SurveyRequest(
                document_id=key, expected_revision=1, instruction="Summarize", conversational=True,
            )
            async with sessions() as db:
                first = await survey.preview(request, scope.owner, db)
            assert "OLD_END" in prompts[-1]
            second = request.model_copy(update={
                "instruction": "Why?", "continuation": first["reading"].continuation,
            })
            async with sessions() as db:
                with pytest.raises(HTTPException):
                    await survey.preview(second, scope.outsider, db)
            events = []
            async with sessions() as db:
                result = await survey.preview(second, scope.owner, db, events.append)
            assert len(prompts) == 2 and "OLD_END" in prompts[-1] and "Earlier judgement" in prompts[-1]
            assert "OLD_END" not in str(store)
            assert not events and result["reading"].reused and not result["reading"].full
            # Changing references invalidates the previous evidence, even when
            # the document revision and authenticated user have not changed.
            async with sessions() as db:
                changed = await survey.preview(second.model_copy(update={
                    "references": ["Example | NEW_EVIDENCE"],
                }), scope.owner, db)
                assert not changed["reading"].reused and "OLD_END" in prompts[-1]
                assert "NEW_EVIDENCE" in prompts[-1] and "Earlier judgement" not in prompts[-1]
            async with sessions() as db:
                again = await survey.preview(second.model_copy(update={"instruction": "请通读全文"}), scope.owner, db)
                assert again["reading"].full and not again["reading"].reused and "OLD_END" in prompts[-1]
            async with sessions() as db:
                await documents.update_document(
                    key, documents.DocumentUpdate(expected_revision=1, title="Test", body="## New\nNEW_END"),
                    scope.owner, db,
                )
            async with sessions() as db:
                with pytest.raises(HTTPException) as stale:
                    await survey.preview(second, scope.owner, db)
                assert stale.value.status_code == 409
            async with sessions() as db:
                current = await survey.preview(second.model_copy(update={"expected_revision": 2}), scope.owner, db)
            assert not current["reading"].reused and "NEW_END" in prompts[-1]
            assert "OLD_END" not in prompts[-1] and "Earlier judgement" not in prompts[-1]

    asyncio.run(exercise())


def test_chat_document_rechecks_conversation_and_pinned_evidence(monkeypatch):
    from uuid import uuid4

    from app.models.meeting import MeetingConversation
    from app.models.knowledge import PaperLibraryEntry
    from tests.test_project_library import paper_fixture

    async def allow(*args):
        pass

    monkeypatch.setattr(survey, "check_model_usage", allow)
    monkeypatch.setattr(survey, "enabled_chat_model_types", lambda: (ChatModelType.BASIC,))

    async def exercise():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            paper, _ = await paper_fixture(sessions, seed)
            chat_id = uuid4()
            async with sessions() as db:
                db.add(MeetingConversation(
                    id=chat_id, user_id=seed.owner.id, project_id=seed.project.id,
                    title="Synthetic", turns=[{"mode": "question", "user": "Compare", "reply": "A reply"}],
                ))
                await db.commit()
            data = survey.SurveyRequest(
                instruction="Write a report", conversation="A reply", chat_document=True, draft_id=uuid4(),
                project_id=seed.project.id, conversation_id=chat_id, turn_count=1,
                selected_sources=[{"kind": "paper", "id": paper.id}],
            )
            calls = []

            async def model(prompt, *args, **kwargs):
                calls.append(prompt)
                assert "Calibration comparison" in prompt
                if len(calls) == 2:
                    async with sessions() as db:
                        row = await db.get(PaperLibraryEntry, paper.id)
                        row.visibility = "restricted"
                        await db.commit()
                return {"title": "Report", "questions": [], "findings": [
                    {"heading": "Evidence", "text": "Comparison", "sources": [1]},
                ]}

            monkeypatch.setattr(survey, "aira_structured_proposal", model)
            for change in ({"conversation_id": uuid4()}, {"turn_count": 2}):
                async with sessions() as db:
                    with pytest.raises(HTTPException) as exc:
                        await survey.preview(data.model_copy(update=change), seed.owner, db)
                    assert exc.value.status_code in (404, 409)
            assert not calls
            async with sessions() as db:
                result = await survey.preview(data, seed.owner, db)
                assert "## Evidence" in result["body"] and str(paper.id) in result["body"]
                assert result["private_draft"]["revision"] == 1
                data = data.model_copy(update={"draft_revision": 1})
            async with sessions() as db:
                with pytest.raises(HTTPException) as exc:
                    await survey.preview(data, seed.owner, db)
                assert exc.value.status_code in (403, 404, 409)
            from app.routers.aira_drafts import read
            async with sessions() as db:
                with pytest.raises(HTTPException) as exc:
                    await read(data.draft_id, seed.owner, db)
                assert exc.value.status_code in (403, 404, 409)
            assert len(calls) == 2

    asyncio.run(exercise())


def test_chat_revision_retrieves_records_in_authorized_scope(monkeypatch):
    from tests.test_record_analysis_postgres import add_record

    async def allow(*args):
        pass

    monkeypatch.setattr(survey, "check_model_usage", allow)
    monkeypatch.setattr(survey, "enabled_chat_model_types", lambda: (ChatModelType.BASIC,))

    async def exercise():
        async with database() as sessions:
            seed = await seed_analysis(sessions)
            other = await seed_analysis(sessions)
            included = await add_record(sessions, seed, 42)
            excluded = await add_record(sessions, other, 98)
            stages = []

            async def model(prompt, *args, **kwargs):
                if prompt.startswith("Plan a search"):
                    return {"libraries": ["record"], "terms": []}
                assert "Previous version" in prompt and str(included.id) in prompt
                assert str(excluded.id) not in prompt
                return {"title": "Progress", "questions": [], "findings": [
                    {"heading": "Records", "text": "Observed", "sources": [1]},
                ]}

            monkeypatch.setattr(survey, "aira_structured_proposal", model)
            data = survey.SurveyRequest(
                instruction="Include our records", lookup="Include our records", chat_document=True,
                previous_draft="Previous version", project_id=seed.project.id,
            )
            async with sessions() as db:
                result = await survey.preview(data, seed.owner, db, stages.append)
                assert len(result["sources"]) == 1
                assert str(included.id) in result["body"]
                assert stages == ["planning", "searching", "research", "composing", "verifying"]

    asyncio.run(exercise())
