"""Private Aira artifacts. Only the generation paths can attach evidence or meeting data."""

import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder
from sqlalchemy import delete, func, select

from app.models.chat import AiraDraft, Chat, ChatType
from app.models.meeting import MeetingConversation
from app.services.document_edit_drafts import BATCH_SIZE, LIFETIME
from app.services.organization_modules import require_module
from app.services.project_answer_evidence import verify_sources
from app.services.project_work import project_context
from app.services.research_runtime import require_research_capability

MAX_VERSIONS = 10
MAX_STORAGE = 2_000_000


def now():
    return datetime.now(UTC)


def unavailable():
    return HTTPException(404, "Draft unavailable")


def changed():
    return HTTPException(409, "Draft changed. Reload before editing.")


def metadata(row):
    return {
        "id": row.id, "kind": row.kind, "revision": row.revision,
        "updated_at": row.updated_at, "expires_at": row.updated_at + LIFETIME,
        "versions": [{k: v[k] for k in ("revision", "at")} for v in reversed(row.versions)],
    }


def detail(row):
    return {**metadata(row), "content": row.versions[-1]["content"]}


async def authorize(db, user, row):
    project = row.project_id
    chat_id = row.conversation_id
    if row.user_id != user.id:
        raise unavailable()
    if project:
        if chat_id:
            from app.routers.meetings import chat_scope, question_chat
            chat = await db.get(MeetingConversation, chat_id, populate_existing=True)
            if not chat or chat.user_id != user.id or chat.project_id != project:
                raise unavailable()
            scope = await chat_scope(db, user, project, chat.meeting_id, question=question_chat(chat))
            await verify_sources(db, user, scope, chat.turns)
        else:
            scope = await project_context(db, user, project)
        if row.kind == "document":
            await require_research_capability(db, user=user, project=scope, capability="research.read")
            await require_research_capability(db, user=user, project=scope, capability="log.read")
            await verify_sources(db, user, scope, [{"guards": row.guards.get("sources", [])}])
    elif chat_id:
        chat = await db.get(Chat, chat_id)
        if not chat or chat.user_id != user.id or chat.type != ChatType.QA or chat.protocol_id:
            raise unavailable()
    if row.kind == "task":
        target = UUID(row.guards["task_project"])
        if project and target != project:
            raise unavailable()
        task_project = await project_context(db, user, target)
        await require_research_capability(db, user=user, project=task_project, capability="research.create")
        await require_module(db, task_project.lab_id, "automation")
    if row.guards.get("papers"):
        from app.routers.survey_notes import survey_context
        from app.services.survey_notes import SurveyRequest
        await survey_context(db, user, SurveyRequest(
            chat_document=True, instruction="check", project_id=project, paper_ids=row.guards["papers"],
        ))


async def owned(db, user, key, *, lock=False):
    query = select(AiraDraft).filter_by(id=key, user_id=user.id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    row = await db.scalar(query)
    if not row or row.updated_at <= now() - LIFETIME:
        raise unavailable()
    return row


async def checked(db, user, key, revision):
    row = await owned(db, user, key, lock=True)
    if revision != row.revision:
        raise changed()
    await authorize(db, user, row)
    return row


def append(row, content, *, manual=False):
    content = jsonable_encoder(content)
    versions = list(row.versions)
    if versions and versions[-1]["content"] == content:
        return
    # Coalesce bursts of typing, never overwrite a generated or a restored version.
    stamp = now()
    if manual and versions and versions[-1].get("manual") and (stamp - row.updated_at).total_seconds() < 60:
        versions.pop()
    row.revision += 1
    row.updated_at = stamp
    versions.append({"revision": row.revision, "at": stamp.isoformat(), "manual": manual, "content": content})
    versions = versions[-MAX_VERSIONS:]
    while len(versions) > 1 and len(json.dumps(versions, ensure_ascii=False).encode()) > MAX_STORAGE:
        versions.pop(0)
    row.versions = versions


async def write(db, user, key, kind, revision, project, parent, content, *, guards=None, manual=False):
    guards = jsonable_encoder(guards or {})
    if not revision:
        # A client-generated key is also used for idempotent document creation.
        await db.execute(select(func.pg_advisory_xact_lock(int.from_bytes(key.bytes[:8], "big", signed=True))))
        if await db.get(AiraDraft, key):
            raise changed()
        row = AiraDraft(id=key, user_id=user.id, project_id=project, conversation_id=parent,
                        kind=kind, revision=0, versions=[], guards=guards)
        await authorize(db, user, row)
        db.add(row)
    else:
        row = await checked(db, user, key, revision)
        if (row.kind, row.project_id, row.conversation_id) != (kind, project, parent):
            raise changed()
        if kind == "task" and row.guards != guards:
            raise changed()
        if kind == "document":
            # Later revisions can paraphrase sources from any earlier version.
            row.guards = {k: [v for i, v in enumerate(values) if v not in values[:i]]
                          for k in ("sources", "papers")
                          if (values := row.guards.get(k, []) + guards.get(k, []))}
    append(row, content, manual=manual)
    return row


async def expire_aira_batch(db):
    keys = (select(AiraDraft.id).where(AiraDraft.updated_at <= now() - LIFETIME)
            .order_by(AiraDraft.updated_at).limit(BATCH_SIZE).with_for_update(skip_locked=True))
    deleted = await db.execute(delete(AiraDraft).where(AiraDraft.id.in_(keys))
                               .execution_options(synchronize_session=False))
    await db.commit()
    return deleted.rowcount
