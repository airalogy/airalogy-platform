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
