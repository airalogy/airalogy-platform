"""Aira research-note previews. Confirmed edits use the ordinary document API."""

import asyncio
import re

import httpx
from fastapi import APIRouter, HTTPException, Request

from app.database import DBSession
from app.libs.aira_engine import aira_structured_proposal
from app.models.chat import ChatModel
from app.models.knowledge import Paper, PaperLibraryEntry
from app.models.research_log import ResearchLogScope
from app.models.user import User
from app.routers.chats.utils import check_model_usage
from app.routers.depends import CurrentUser
from app.routers.research_documents import _assert_revision, _context, writing_content
from app.routers.research_log import _scope_context
from app.services import aira_drafts
from app.services.aira_history import PreviewHistory, digest
from app.services.aira_progress import stream_turn
from app.services.chat_models import enabled_chat_model_types
from app.services.chat_document_sources import authorized_chat, lookup_plan, project_sources
from app.services.document_reading import Reading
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
        title, body = await writing_content(db, user, entry, data.edit_token)
        content = " ".join(title.splitlines()) + "\n\n" + body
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
            capability="log.read" if data.chat_document else "log.write",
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


@router.post("/preview", response_model=SurveyPreview, response_model_exclude_none=True)
async def preview_route(data: SurveyRequest, user: CurrentUser, db: DBSession, request: Request):
    if "text/event-stream" in request.headers.get("accept", ""):
        return stream_turn(lambda report: preview(data, user, db, report))
    return await preview(data, user, db)


async def preview(data: SurveyRequest, user: CurrentUser, db: DBSession, report=lambda _: None):
    user_id = user.id
    context = await survey_context(db, user, data)
    content, sources, lab_id, project_id = context
    sources = list(sources)
    project_draft = data.chat_document and project_id
    guards = []
    if data.draft_id and data.draft_revision:
        previous = await aira_drafts.owned(db, user, data.draft_id)
        if (previous.kind != "document" or previous.revision != data.draft_revision
                or previous.project_id != project_id
                or previous.conversation_id != (data.conversation_id or data.parent_chat_id)):
            raise aira_drafts.changed()
        await aira_drafts.authorize(db, user, previous)
    if project_draft:
        await authorized_chat(db, user, data)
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

    async def recheck():
        db.expire_all()
        actor = await db.get(User, user_id)
        if not actor or context != await survey_context(db, actor, data):
            raise HTTPException(409, "The document or its sources changed. Preview again.")
        if project_draft:
            await authorized_chat(db, actor, data, guards)
        return actor

    async def ask(prompt, limit):
        if reader and reader.calls > 1:
            await check_model_usage(db, await recheck(), model)
            await db.rollback()
        return await aira_structured_proposal(
            prompt, model_name, usage_context=usage, max_response_bytes=limit,
        )

    reader = None
    history = None
    response = None
    try:
        async with asyncio.timeout(300):
            if project_draft:
                if data.lookup:
                    report("planning")
                plan = await lookup_plan(data, ask)
                actor = await db.get(User, user_id)
                if not actor:
                    raise HTTPException(404, "Conversation unavailable")
                extra, guards = await project_sources(db, actor, data, usage, plan, report)
                if len(sources) + len(extra) > 36:
                    raise HTTPException(422, "Too many document sources")
                sources.extend(extra)
                if data.lookup:
                    await check_model_usage(db, actor, model)
                await db.rollback()
                if guards or data.lookup:
                    await recheck()
                    await db.rollback()
            if data.document_id:
                title, _, body = content.partition("\n\n")
                if data.selection:
                    a, b = data.selection
                    if not 0 <= a < b <= len(body):
                        raise HTTPException(422, "Invalid selection")
                # Do not put inline binary image data in model context.
                def mask(text):
                    return re.sub(r"data:image/[-+.\w]+;base64,[A-Za-z0-9+/=]+", "…", text, flags=re.I)

                masked = mask(body)
                selection = (len(mask(body[:a])), len(mask(body[:b]))) if data.selection else None
                reader = Reading(masked, {
                    "instruction": data.instruction, "title": title, "language": data.locale,
                    "history": data.conversation[-2400:],
                }, ask, report, protected=masked != body)
                spans = []
                if data.conversational:
                    history = PreviewHistory(
                        model_name, "survey", user_id, lab_id, project_id, data.document_id,
                        data.expected_revision, data.edit_token, digest([content, sources, list(map(str, data.paper_ids))]),
                    )
                    if data.continuation:
                        reader.task["history"] = []
                    response = await reader.follow_up(
                        history, data.continuation,
                        force=bool(selection or data.read_all), sources=sources,
                    )
                    if data.continuation:
                        data = data.model_copy(update={"conversation": "\n".join(
                            f"{m['role']} · {m['text']}" for m in history.messages()
                        )})
                if response is None:
                    spans, _ = await reader.choose(full=data.read_all, selection=selection)

                    async def respond(context):
                        current = {"selection": selection, **context}
                        if re.search(r"标题|题名|文档名|\btitle\b", data.instruction, re.I):
                            current["title"] = title
                        prompt = survey_prompt(data, current, sources)
                        if not context["full"] and not selection:
                            prompt = ('If partial document evidence is insufficient, return only '
                                      '{"needs_verification":true}. Otherwise follow this schema. ' + prompt)
                        return await reader.ask(prompt, 80000)

                    response = await reader.answer(spans, respond)
            if response is None:
                if data.chat_document:
                    report("composing")
                prompt = survey_prompt(data, "", sources)
                response = await ask(prompt, 80000)
        if data.chat_document:
            report("verifying")
        draft = format_survey(response, sources, data.locale, conversational=data.conversational,
                              chat_document=data.chat_document)
        ids = draft.pop("section_ids")
        if reader:
            draft["reading"] = reader.finish(spans, ids, draft["title"] + "\n" + draft["body"])
        elif ids:
            raise ValueError("No document to cite")
    except (TimeoutError, httpx.HTTPError, ValueError) as exc:
        raise HTTPException(
            502, "Aira could not prepare a source-grounded draft"
        ) from exc
    actor = await recheck()
    if data.draft_id:
        row = await aira_drafts.write(
            db, actor, data.draft_id, "document", data.draft_revision, project_id,
            data.conversation_id or data.parent_chat_id,
            {**draft, "sources": sources, "instruction": data.instruction,
             "conversation": data.conversation, "turn_count": data.turn_count,
             "references": data.references, "paper_ids": data.paper_ids, "lookup": data.lookup,
             "selected_sources": data.selected_sources},
            guards={"sources": guards, "papers": data.paper_ids},
        )
        draft["private_draft"] = aira_drafts.metadata(row)
        await db.commit()
    if history:
        await reader.remember(history, draft["reading"], draft["answer"])
    return {**draft, "sources": sources}
