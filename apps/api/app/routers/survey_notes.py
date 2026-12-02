"""Aira research-note previews. Confirmed edits use the ordinary document API."""

import asyncio

import httpx
from fastapi import APIRouter, HTTPException

from app.database import DBSession
from app.libs.masterbrain import aira_structured_proposal
from app.models.chat import ChatModel
from app.models.knowledge import Paper, PaperLibraryEntry
from app.models.research_log import ResearchLogScope
from app.models.user import User
from app.routers.chats.utils import check_model_usage
from app.routers.depends import CurrentUser
from app.routers.research_documents import _assert_revision, _context
from app.routers.research_log import _scope_context
from app.services.chat_models import enabled_chat_model_types
from app.services.knowledge import authorize_library_entry
from app.services.model_usage import create_usage_context
from app.services.organization_ai import bind_organization
from app.services.survey_notes import SurveyPreview, SurveyRequest, format_survey, survey_prompt

router = APIRouter(prefix="/aira/survey-notes", tags=["research-documents"])


async def survey_context(db, user, data):
    content = ""
    if data.document_id:
        entry, _ = await _context(db, user, data.document_id, write=True)
        _assert_revision(entry, data.expected_revision)
        kind, lab_id, project_id = entry.scope_type, entry.lab_id, entry.project_id
        content = entry.title + "\n\n" + entry.body
    else:
        kind = (
            ResearchLogScope.PROJECT if data.project_id else ResearchLogScope.PERSONAL
        )
        scope = await _scope_context(
            db,
            user,
            scope_type=kind,
            lab_id=None,
            project_id=data.project_id,
            capability="log.write",
        )
        lab_id = scope.lab_id
        project_id = data.project_id

    sources = []
    for raw in data.references:
        label, _, excerpt = raw.partition("|")
        sources.append({"label": label.strip(), "excerpt": excerpt.strip()})
    for key in data.paper_ids:
        item = await db.get(PaperLibraryEntry, key, populate_existing=True)
        if (
            not item
            or item.archived_at
            or item.scope_type != kind
            or item.project_id != project_id
            or item.lab_id != lab_id
            or item.visibility == "restricted"
            or (kind == "personal" and item.owner_user_id != user.id)
        ):
            raise HTTPException(404, "Paper not available in this document scope")
        await authorize_library_entry(db, user, item)
        paper = await db.get(Paper, item.paper_id, populate_existing=True)
        label = " · ".join(
            str(part)
            for part in (
                paper.title,
                paper.first_author,
                paper.publication_year,
                f"https://doi.org/{paper.doi}" if paper.doi else item.source_url,
            )
            if part
        )
        # Only bibliographic metadata, never private annotations, file contents or access grants.
        sources.append({"label": label, "excerpt": (paper.abstract or "")[:5000]})
    return content, sources, lab_id, project_id


@router.post("/preview", response_model=SurveyPreview)
async def preview(data: SurveyRequest, user: CurrentUser, db: DBSession):
    user_id = user.id
    context = await survey_context(db, user, data)
    content, sources, lab_id, project_id = context
    if lab_id:
        await bind_organization(db, lab_id)
    enabled = enabled_chat_model_types()
    if not enabled:
        raise HTTPException(503, "Aira is unavailable")
    model = ChatModel(model_type=enabled[0])
    await check_model_usage(db, user, model)
    model_name = model.name
    usage = create_usage_context(
        feature="document.survey_draft",
        user_id=user_id,
        lab_id=lab_id,
        project_id=project_id,
    )
    await db.rollback()
    try:
        async with asyncio.timeout(90):
            response = await aira_structured_proposal(
                survey_prompt(data, content, sources),
                model_name,
                usage_context=usage,
                max_response_bytes=80000,
            )
        draft = format_survey(response, sources, data.locale)
    except (TimeoutError, httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            502, "Aira could not prepare a source-grounded draft"
        ) from exc
    db.expire_all()
    user = await db.get(User, user_id)
    if not user or context != await survey_context(db, user, data):
        raise HTTPException(409, "The document or its sources changed. Preview again.")
    return {**draft, "sources": sources}
