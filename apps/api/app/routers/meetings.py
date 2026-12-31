"""Project meeting workflows with one document and one identity per action item."""

import asyncio
from datetime import UTC, date, datetime
from typing import Literal
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, func, or_, select

from app.services.display_names import member_name
from app.services.aimd_body import stored_body
from app.routers import meeting_assets
from app.services import aira_drafts, meeting_plans
from app.models.chat import AiraDraft
from app.services.organization_modules import require_module
from app.config import config
from app.services.meeting_rooms import reserve
from app.database import DBSession
from app.models.chat import ChatModel, ChatModelType
from app.models.meeting import (
    Meeting,
    MeetingAccess,
    MeetingComment,
    MeetingConversation,
    MeetingParticipant,
    MeetingWorkLink,
)
from app.models.meeting_workspace import MeetingSpace, MeetingAudio, MeetingTranscript
from app.models.project_person import ProjectPerson
from app.models.project_work import ProjectWork
from app.models.research import ResearchTask
from app.models.research_document import ResearchDocument
from app.models.research_log import (
    ResearchLogEntry,
    ResearchLogRevision,
)
from app.models.user import User
from app.routers.depends import CurrentUser
from app.services.chat_models import enabled_chat_model_types, require_ai_enabled
from app.services.document_browse import date_bounds
from app.services.knowledge import canonical_digest
from app.services.meeting_drafts import ConversationTurn, DraftTurn, draft_meeting
from app.services.meetings import (
    meeting_day,
    MeetingContent,
    attending_account,
    authorize_meeting,
    lock_meeting_key,
    meeting_read_condition,
)
from app.services.model_usage import create_usage_context
from app.services.project_answer_evidence import verify_sources
from app.services.project_library import Library, Reference, candidates, check_reference
from app.services.aira_progress import Report, stream_turn
from app.services.aira_history import working_history
from app.libs.aira_engine import aira_structured_proposal
from app.services.project_answers import answer_project, list_project_documents, recent_document_list
from app.services.project_people import account_people, organization_accounts, organization_names, show_current_owners
from app.services.project_work import project_context, visible_snapshot, work_snapshot
from app.services.work_dependencies import add_work_dependencies
from app.services.project_work_contracts import EvidenceLink, WorkContent, WorkCreate
from app.services.research_runtime import has_research_capability

router = APIRouter(prefix="/meetings", tags=["meetings"])
router.include_router(meeting_assets.router)


class Create(MeetingContent):
    previous_id: UUID | None = None
    id: UUID
    project_id: UUID


class Update(MeetingContent):
    expected_revision: int = Field(ge=1)


class Comment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    body: str = Field(min_length=1, max_length=10000)
    kind: Literal["comment", "review", "private"] = "comment"
    reply_to: UUID | None = None


class WorkLink(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: UUID
    expected_revision: int = Field(ge=1)


class ActionDraft(WorkContent):
    id: UUID
    evidence: list[EvidenceLink] = Field(default_factory=list, max_length=49)


class Action(ActionDraft):
    expected_revision: int = Field(ge=1)


class ActionBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    expected_revision: int = Field(ge=1)
    actions: list[ActionDraft] = Field(default_factory=list, max_length=50)
    existing_work_ids: list[UUID] = Field(default_factory=list, max_length=50)


class MeetingWithActions(BaseModel):
    model_config = ConfigDict(extra="forbid")
    meeting: Create
    actions: ActionBatch


async def context(db, user, identity, permission="read", lock=False):
    entry = await db.scalar(
        select(ResearchLogEntry)
        .where(ResearchLogEntry.id == identity)
        .with_for_update()
        if lock
        else select(ResearchLogEntry).where(ResearchLogEntry.id == identity)
    )
    if not entry or entry.archived_at or not entry.project_id:
        raise HTTPException(404, "Meeting unavailable")
    project = await project_context(
        db, user, entry.project_id, write=permission != "read"
    )
    meeting = await authorize_meeting(db, user, entry, permission)
    if permission != "read":
        await require_module(db, project.lab_id, "meetings")
    if meeting is None:
        raise HTTPException(404, "Meeting unavailable")
    return entry, meeting, project


async def roster_rows(db, meeting_id):
    participants = (
        await db.scalars(
            select(MeetingParticipant)
            .where(MeetingParticipant.meeting_id == meeting_id)
            .order_by(MeetingParticipant.position, MeetingParticipant.id)
        )
    ).all()
    grants = (
        await db.scalars(
            select(MeetingAccess)
            .where(MeetingAccess.meeting_id == meeting_id)
            .order_by(MeetingAccess.user_id)
        )
    ).all()
    return participants, grants


async def people(db, meeting_id):
    participants, grants = await roster_rows(db, meeting_id)
    return (
        [
            {
                "user_id": p.user_id,
                # Keep the original account-shaped API for explicit attendees.
                "person_id": str(p.person_id) if p.person_id and not p.user_id else None,
                "name": p.name,
                "organization": p.organization,
                "attendance": p.attendance,
            }
            for p in participants
        ],
        [{"user_id": g.user_id, "role": g.role} for g in grants],
    )


async def set_people(db, user, project, entry, data, *, creating=False):
    await project_context(db, user, project.id, write=True, lock=True)
    previous_people, previous_access = await roster_rows(db, entry.id)
    previous_users = {p.user_id: p for p in previous_people if p.user_id}
    previous_persons = {p.person_id: p for p in previous_people if p.person_id}
    grants = {g.user_id: g.role for g in previous_access}
    person_ids = [p.person_id for p in data.participants if p.person_id]
    linked_people = {}
    if person_ids:
        registered = await db.scalars(
            select(ProjectPerson).where(
                ProjectPerson.project_id == project.id, ProjectPerson.id.in_(person_ids)
            )
        )
        linked_people = {person.id: person for person in registered}
    account_ids = {p.user_id for p in data.participants if p.user_id}
    account_ids.update(p.user_id for p in linked_people.values() if p.user_id)
    display_names = await organization_names(db, project.lab_id, account_ids)
    members = {}
    for identity in {p.user_id for p in data.participants if p.user_id} | {
        g.user_id for g in data.access
    }:
        member = await db.get(User, identity)
        if not member or (
            identity not in previous_users
            and identity not in grants
            and not await has_research_capability(
                db, user=member, project=project, capability="log.read"
            )
        ):
            raise HTTPException(
                422,
                "Account participants and access recipients must have current project access",
            )
        members[identity] = member
    direct = {p.user_id: members[p.user_id] for p in data.participants if p.user_id}
    if any(p.user_id in direct for p in linked_people.values()):
        raise HTTPException(422, "A person cannot attend twice through an account link")
    registered = await account_people(db, user, project, direct)
    for grant in data.access:
        if grants.get(grant.user_id) == grant.role:
            continue
        if not await has_research_capability(
            db, user=members[grant.user_id], project=project, capability="log.read"
        ):
            raise HTTPException(
                422, "New access recipients need current project access"
            )
        if grant.role in {"editor", "commenter"} and not await has_research_capability(
            db, user=members[grant.user_id], project=project, capability="log.write"
        ):
            raise HTTPException(
                422, "Editors and commenters need current project write access"
            )
    await db.execute(
        delete(MeetingParticipant).where(MeetingParticipant.meeting_id == entry.id)
    )
    await db.execute(delete(MeetingAccess).where(MeetingAccess.meeting_id == entry.id))
    for position, participant in enumerate(data.participants):
        value = participant.model_dump()
        value["position"] = position
        if participant.person_id:
            person = linked_people.get(participant.person_id)
            if person is None:
                raise HTTPException(422, "Person must belong to this project")
            previous = previous_persons.get(person.id)
            value["name"] = (
                previous.name
                if previous
                else display_names.get(person.user_id, person.name)
            )
            value["organization"] = (
                previous.organization if previous else person.organization
            )
        if participant.user_id:
            # The explicit account is also the historical attendance principal.
            value["person_id"] = registered[participant.user_id].id
            value["name"] = (
                previous_users[participant.user_id].name
                if participant.user_id in previous_users
                else display_names.get(participant.user_id)
                or members[participant.user_id].name
                or members[participant.user_id].username
            )
        # Replacing the roster must not turn a walk-in into an invitee on a
        # later save, even when a project contact is linked to an account.
        prior = previous_users.get(participant.user_id) or previous_persons.get(value["person_id"])
        value["attendance_only"] = (
            prior.attendance_only
            if prior
            else not creating and participant.attendance != "invited"
        )
        db.add(MeetingParticipant(id=uuid4(), meeting_id=entry.id, **value))
    for grant in data.access:
        db.add(MeetingAccess(meeting_id=entry.id, **grant.model_dump()))


async def revision(db, user, entry, meeting, summary):
    from app.routers.research_documents import _document_snapshot

    doc = await db.get(ResearchDocument, entry.id)
    participants, access = await people(db, entry.id)
    snapshot = _document_snapshot(entry, doc)
    snapshot["meeting"] = {
        "status": meeting.status,
        "visibility": meeting.visibility,
        "time_precision": meeting.time_precision,
        "time_zone": meeting.time_zone,
        "scheduled_at": meeting.scheduled_at.isoformat()
        if meeting.scheduled_at
        else None,
        "participants": [
            {**p, "user_id": str(p["user_id"]) if p["user_id"] else None}
            for p in participants
        ],
        "access": [{**a, "user_id": str(a["user_id"])} for a in access],
    }
    db.add(
        ResearchLogRevision(
            log_entry_id=entry.id,
            revision=entry.revision,
            snapshot=snapshot,
            change_summary=summary,
            created_by_user_id=user.id,
        )
    )


async def payload(db, user, entry, meeting, project, detail=True):
    participants, access = await people(db, entry.id)
    writer = await has_research_capability(
        db, user=user, project=project, capability="log.write"
    )
    own = entry.created_by_user_id == user.id
    role = next((a["role"] for a in access if a["user_id"] == user.id), None)
    result = {
        "id": entry.id,
        "project_id": entry.project_id,
        "title": entry.title,
        "body": entry.body if detail else "",
        "revision": entry.revision,
        "status": meeting.status,
        "visibility": meeting.visibility,
        "occurred_at": entry.occurred_at if meeting.status == "held" else None,
        "scheduled_at": meeting.scheduled_at,
        "time_precision": meeting.time_precision,
        "time_zone": meeting.time_zone,
        "participants": participants,
        "access": access if own else [],
        "created_at": entry.created_at,
        "updated_at": entry.updated_at,
        "can_manage": own and writer,
        "lab_id": entry.lab_id,
        "can_read_sources": False,
        "can_edit": writer and (own or role == "editor"),
        "can_comment": writer
        and (own or meeting.visibility == "project" or role in {"commenter", "editor"}),
        "can_create_work": writer,
    }
    # List rows need only the organizer's own reminder time, never the join URL.
    if not detail and own and writer and meeting.status == "planned" and meeting.booking:
        result["confirmation_due_at"] = meeting.booking["ends_at"]
    if detail:
        doc = await db.get(ResearchDocument, entry.id)
        result.update(await meeting_plans.neighbors(db, user, project, meeting))
        result["assets"] = await meeting_assets.linked_assets(db, user, entry)
        result["agenda"] = await meeting_plans.read_agenda(db, user, project, entry.id, entry.revision)
        result["can_prepare"] = bool(enabled_chat_model_types() and result["can_edit"])
        result["body_format"] = "md" if doc.format_version == "md.v1" else "aimd"
        result["can_read_sources"] = own or bool(await db.scalar(select(attending_account(entry.id, user.id))))
        if result["can_read_sources"]:
            result["booking"] = meeting.booking
            result["has_sources"] = await db.scalar(select(or_(
                select(MeetingTranscript.meeting_id).where(MeetingTranscript.meeting_id == entry.id).exists(),
                select(MeetingAudio.meeting_id).where(MeetingAudio.meeting_id == entry.id).exists(),
            )))
        rows = (
            await db.execute(
                select(MeetingWorkLink, ResearchTask, ProjectWork)
                .join(ResearchTask, ResearchTask.id == MeetingWorkLink.task_id)
                .join(ProjectWork, ProjectWork.task_id == ResearchTask.id)
                .where(
                    MeetingWorkLink.meeting_id == entry.id,
                    ResearchTask.project_id == project.id,
                    ResearchTask.archived_at.is_(None),
                )
            )
        ).all()
        result["work"] = [
            {
                "relation": link.relation,
                "source_revision": link.source_revision,
                "item": await visible_snapshot(
                    db, user, project, work_snapshot(task, work), current_owner=False
                ),
            }
            for link, task, work in rows
        ]
        items = [link["item"] for link in result["work"]]
        await show_current_owners(db, items)
        await add_work_dependencies(db, items)
        result["deliveries"] = await meeting_plans.deliveries(db, user, project, result["work"])
    return result


@router.get("/members")
async def meeting_members(
    current_user: CurrentUser, db_session: DBSession, project_id: UUID
):
    project = await project_context(db_session, current_user, project_id)
    candidates = await db_session.execute(organization_accounts(project.lab_id))
    result = []
    for user, display_name in candidates:
        if await has_research_capability(
            db_session, user=user, project=project, capability="log.read"
        ):
            await user.load_avatar_attachment()
            result.append(
                {
                    "id": user.id,
                    "avatar_url": user.avatar_url,
                    "name": user.name,
                    "display_name": display_name,
                    "username": user.username,
                    "can_write": await has_research_capability(
                        db_session, user=user, project=project, capability="log.write"
                    ),
                }
            )
    return {"members": result}


@router.get("")
async def list_meetings(
    current_user: CurrentUser,
    db_session: DBSession,
    project_id: UUID,
    q: str = Query("", max_length=200),
    participant_id: UUID | None = None,
    person_id: UUID | None = None,
    status: Literal["held", "planned", "cancelled"] | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    time_zone: str = "UTC",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    project = await project_context(db_session, current_user, project_id)
    start, end = date_bounds(date_from, date_to, time_zone)
    query = (
        select(ResearchLogEntry, Meeting)
        .join(Meeting, Meeting.document_id == ResearchLogEntry.id)
        .where(
            ResearchLogEntry.project_id == project.id,
            ResearchLogEntry.archived_at.is_(None),
            meeting_read_condition(current_user.id),
        )
    )
    if q:
        query = query.where(
            ResearchLogEntry.title.icontains(q, autoescape=True)
            | ResearchLogEntry.body.icontains(q, autoescape=True)
        )
    if person_id:
        query = query.where(
            ResearchLogEntry.id.in_(
                select(MeetingParticipant.meeting_id).where(
                    MeetingParticipant.person_id == person_id
                )
            )
        )
    if participant_id:
        query = query.where(
            ResearchLogEntry.id.in_(
                select(MeetingParticipant.meeting_id).where(
                    or_(
                        MeetingParticipant.user_id == participant_id,
                        MeetingParticipant.user_id.is_(None) & MeetingParticipant.person_id.in_(
                            select(ProjectPerson.id).where(ProjectPerson.user_id == participant_id)
                        ),
                    )
                )
            )
        )
    if status:
        query = query.where(Meeting.status == status)
    if start:
        query = query.where(meeting_day(time_zone) >= date_from)
    if end:
        query = query.where(meeting_day(time_zone) <= date_to)
    total = await db_session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (
        await db_session.execute(
            query.order_by(
                ResearchLogEntry.occurred_at.desc(), ResearchLogEntry.id.desc()
            )
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    ).all()
    return {
        "items": [
            await payload(db_session, current_user, e, m, project, False)
            for e, m in rows
        ],
        "total": total,
        "can_write": await has_research_capability(
            db_session, user=current_user, project=project, capability="log.write"
        ),
    }


@router.get("/aira/availability")
async def meeting_draft_availability(
    project_id: UUID, current_user: CurrentUser, db_session: DBSession
):
    project = await project_context(db_session, current_user, project_id)
    return {
        "available": bool(enabled_chat_model_types())
        and await has_research_capability(
            db_session, user=current_user, project=project, capability="log.write"
        )
    }


class MeetingChatRequest(DraftTurn):
    # Legacy stateless input only. Saved chats use the authenticated server history.
    history: list[ConversationTurn] = Field(default_factory=list, max_length=32)
    summary: Literal[""] = ""
    conversation_id: UUID | None = None
    request_id: UUID | None = None
    expected_turns: int = Field(0, ge=0)
    meeting_id: UUID | None = None


class ProjectQuestion(BaseModel):
    references: list[Reference] = Field(default_factory=list, max_length=6)
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    project_id: UUID
    meeting_id: UUID | None = None
    conversation_id: UUID
    request_id: UUID
    expected_turns: int = Field(ge=0)
    message: str = Field(min_length=1, max_length=16000)
    time_zone: str = Field(default="UTC", max_length=64)


def question_chat(chat):
    return bool(chat and chat.turns and all(t.get("mode") == "question" for t in chat.turns))


async def meeting_artifact(db, chat):
    if not chat:
        return None
    return await db.scalar(select(AiraDraft).where(
        AiraDraft.kind == "meeting", AiraDraft.conversation_id == chat.id,
        AiraDraft.user_id == chat.user_id, AiraDraft.project_id == chat.project_id,
        AiraDraft.updated_at > aira_drafts.now() - aira_drafts.LIFETIME,
    ))


def conversation_detail(chat, artifact=None):
    return {
        "id": chat.id,
        "project_id": chat.project_id,
        "meeting_id": chat.meeting_id,
        "mode": chat.turns[-1].get("mode", "draft") if chat.turns else "question",
        "turns": [
            {k: t[k] for k in ("user", "reply", "sources", "sections", "partial", "retrieval") if k in t}
            for t in chat.turns
        ],
        "proposal": artifact.versions[-1]["content"] if artifact else chat.proposal,
        "private_draft": aira_drafts.metadata(artifact) if artifact else None,
    }


async def chat_scope(db, user, project_id, meeting_id, *, question=False):
    project = await project_context(db, user, project_id, write=not question)
    if meeting_id or not question:
        await require_module(db, project.lab_id, "meetings")
    if meeting_id:
        _, _, meeting_project = await context(db, user, meeting_id)
        if meeting_project.id != project.id:
            raise HTTPException(404, "Conversation unavailable")
    return project


@router.get("/aira/references")
async def project_references(
    project_id: UUID, kind: Library, current_user: CurrentUser, db_session: DBSession,
    q: str = Query(default="", max_length=120),
    area: Literal["current", "personal", "other"] = "current",
):
    require_ai_enabled()
    project = await chat_scope(db_session, current_user, project_id, None, question=True)
    rows = await candidates(db_session, project, current_user, kind, [q.strip()] if q.strip() else [],
                            area=area, preview=True, limit=10)
    return [
        {"kind": kind, "id": row["guard"][1], "version": row["guard"][2],
         "title": row["title"], "scope": row["facts"]["scope"], "project": row["facts"].get("project")}
        for row in rows
    ]


@router.get("/aira/conversations/{chat_id}")
async def get_meeting_conversation(
    chat_id: UUID, current_user: CurrentUser, db_session: DBSession
):
    chat = await db_session.scalar(
        select(MeetingConversation).where(
            MeetingConversation.id == chat_id,
            MeetingConversation.user_id == current_user.id,
        )
    )
    if chat is None:
        raise HTTPException(404, "Conversation unavailable")
    project = await chat_scope(
        db_session,
        current_user,
        chat.project_id,
        chat.meeting_id,
        question=question_chat(chat),
    )
    await verify_sources(db_session, current_user, project, chat.turns)
    return conversation_detail(chat, await meeting_artifact(db_session, chat))


@router.post("/aira/draft")
async def prepare_meeting_draft(
    data: MeetingChatRequest, current_user: CurrentUser, db_session: DBSession, request: Request
):
    if "text/event-stream" in request.headers.get("accept", ""):
        return stream_turn(lambda report: project_chat_turn(data, current_user, db_session, report))
    return await project_chat_turn(data, current_user, db_session)


@router.post("/aira/answer")
async def ask_project(
    data: ProjectQuestion, current_user: CurrentUser, db_session: DBSession, request: Request
):
    if "text/event-stream" in request.headers.get("accept", ""):
        return stream_turn(lambda report: project_chat_turn(data, current_user, db_session, report))
    return await project_chat_turn(data, current_user, db_session)


async def project_chat_turn(data, current_user, db_session, report: Report = lambda _: None):
    question = isinstance(data, ProjectQuestion)
    project = await chat_scope(
        db_session, current_user, data.project_id, data.meeting_id, question=question
    )
    require_ai_enabled()
    chat_id = data.conversation_id or uuid4()
    request_id = str(data.request_id or uuid4())
    # Serialize first sends as well as continuations, including lost-response retries.
    lock_key = int.from_bytes(chat_id.bytes[:8], "big", signed=True)
    if not await db_session.scalar(select(func.pg_try_advisory_xact_lock(lock_key))):
        raise HTTPException(409, "Conversation is being updated")
    chat = await db_session.get(MeetingConversation, chat_id)
    if chat and (
        chat.user_id != current_user.id
        or chat.project_id != project.id
        or chat.meeting_id != data.meeting_id
    ):
        raise HTTPException(404, "Conversation unavailable")
    if chat and question and not question_chat(chat):
        # A mixed conversation retains the stricter meeting permissions on every read.
        await chat_scope(db_session, current_user, project.id, data.meeting_id)
    artifact = await meeting_artifact(db_session, chat)
    previous_proposal = artifact.versions[-1]["content"] if artifact else (chat.proposal if chat else None)
    prior_key = (artifact.id, artifact.revision) if artifact else (uuid4(), 0)
    turns = chat.turns if chat else []
    await verify_sources(db_session, current_user, project, turns)
    references = list(dict.fromkeys(data.references)) if question else []
    ref_keys = [r.model_dump(mode="json", exclude_defaults=True) for r in references]
    for previous_turn in turns:
        if previous_turn["request_id"] == request_id:
            if (previous_turn.get("mode") == "question") != question or previous_turn["user"] != data.message or (
                question and (previous_turn.get("time_zone") != data.time_zone
                              or previous_turn.get("references", []) != ref_keys)
            ):
                raise HTTPException(409, "Request has different content")
            return {
                "message": previous_turn["reply"],
                "draft": previous_proposal,
                **conversation_detail(chat, artifact),
            }
    if data.expected_turns != len(turns):
        raise HTTPException(409, "Reload conversation before continuing")
    usage = create_usage_context(
        feature="project.question" if question else "meeting.draft",
        user_id=current_user.id,
        lab_id=project.lab_id,
        project_id=project.id,
    )
    model = (
        config.CHAT_MODEL_ACCURATE
        if config.qwen_chat_configured
        else ChatModel(model_type=ChatModelType.GPT).name
    )
    try:
        async with asyncio.timeout(90):
            report("planning" if question else "drafting")

            async def summarize(prompt, limit):
                await verify_sources(db_session, current_user, project, turns)
                return await aira_structured_proposal(
                    prompt, model, usage_context=usage, max_response_bytes=limit
                )

            listing = question and not references and recent_document_list(data.message)
            for ref in references:
                await check_reference(db_session, project, current_user, ref)
            if not listing:
                summary, recent = await working_history(
                    [{"user": t["user"], "reply": t["reply"],
                      "sources": [s["title"] for s in t.get("sources", [])[:12]]} for t in turns],
                    model, summarize, scope=(current_user.id, project.id, chat_id),
                )
            if question:
                if listing:
                    result = await list_project_documents(
                        db_session, project, current_user, data.message, data.time_zone, report
                    )
                else:
                    result = await answer_project(
                        db_session,
                        project,
                        current_user,
                        data.message,
                        turns,
                        data.time_zone,
                        data.meeting_id,
                        model,
                        usage,
                        report=report,
                        conversation=recent, summary=summary, references=references,
                    )
                turn = {"mode": "question", "time_zone": data.time_zone, "references": ref_keys, **result}
                proposal = None
            else:
                model_turn = DraftTurn(
                    project_id=project.id,
                    message=data.message,
                    history=[
                        ConversationTurn(user=t["user"], reply=t["reply"])
                        for t in recent
                    ]
                    if data.conversation_id
                    else data.history,
                    previous=previous_proposal
                    if chat
                    else (None if data.conversation_id else data.previous),
                )
                if summary:
                    model_turn.summary = summary
                reply = await draft_meeting(model_turn, model, usage)
                turn = {"mode": "draft", "reply": reply.message}
                proposal = reply.draft
    except (TimeoutError, ValueError, httpx.HTTPError) as exc:
        raise HTTPException(
            502, "Aira could not complete this conversation turn"
        ) from exc
    report("verifying")
    db_session.expire_all()
    await db_session.refresh(current_user)
    if chat is not None:
        await db_session.refresh(chat)
    project = await chat_scope(
        db_session, current_user, data.project_id, data.meeting_id, question=question
    )
    if chat and question and not question_chat(chat):
        await chat_scope(db_session, current_user, project.id, data.meeting_id)
    await verify_sources(db_session, current_user, project, [*turns, turn])
    require_ai_enabled()
    if chat is None:
        chat = MeetingConversation(
            id=chat_id,
            user_id=current_user.id,
            project_id=data.project_id,
            meeting_id=data.meeting_id,
            title=data.message[:120],
        )
        db_session.add(chat)
    chat.turns = [
        *turns,
        {"request_id": request_id, "user": data.message, **turn},
    ]
    if proposal:
        chat.proposal = None
        await db_session.flush()
        artifact = await aira_drafts.write(
            db_session, current_user, prior_key[0], "meeting", prior_key[1],
            chat.project_id, chat.id, proposal.model_dump(mode="json"),
        )
    else:
        artifact = await meeting_artifact(db_session, chat)
    detail = conversation_detail(chat, artifact)
    await db_session.commit()
    return {"message": turn["reply"], "draft": detail["proposal"], **detail}


@router.post("")
async def create_meeting(
    data: Create, current_user: CurrentUser, db_session: DBSession
):
    from app.routers.feishu_meetings import sync_saved_booking

    result = await create_meeting_impl(data, current_user, db_session)
    await db_session.commit()
    await sync_saved_booking(data.id, data.booking, current_user, db_session)
    return result


@router.get("/{meeting_id}")
async def get_meeting(
    meeting_id: UUID, current_user: CurrentUser, db_session: DBSession
):
    entry, meeting, project = await context(db_session, current_user, meeting_id)
    return await payload(db_session, current_user, entry, meeting, project)


@router.put("/{meeting_id}")
async def update_meeting(
    meeting_id: UUID, data: Update, current_user: CurrentUser, db_session: DBSession
):
    from app.routers.feishu_meetings import sync_saved_booking

    result = await update_meeting_impl(meeting_id, data, current_user, db_session)
    await db_session.commit()
    await sync_saved_booking(meeting_id, data.booking, current_user, db_session)
    return result


@router.get("/{meeting_id}/agenda/{revision_number}")
async def agenda_history(meeting_id: UUID, revision_number: int, current_user: CurrentUser, db_session: DBSession):
    entry, _, project = await context(db_session, current_user, meeting_id)
    if not 1 <= revision_number <= entry.revision:
        raise HTTPException(404, "Revision unavailable")
    return await meeting_plans.read_agenda(db_session, current_user, project, meeting_id, revision_number)


@router.post("/{meeting_id}/prepare")
async def prepare_follow_up(meeting_id: UUID, data: meeting_plans.PreparationRequest, current_user: CurrentUser, db_session: DBSession):
    entry, meeting, project = await context(db_session, current_user, meeting_id, "edit")
    proposal, original = await meeting_plans.prepare(db_session, current_user, project, entry, meeting, data)
    db_session.expire_all()
    await db_session.refresh(current_user)
    entry, meeting, project = await context(db_session, current_user, meeting_id, "edit")
    if original != await meeting_plans.preparation_sources(db_session, current_user, project, entry, meeting):
        raise HTTPException(409, "Sources changed. Prepare again.")
    return proposal


@router.get("/{meeting_id}/comments")
async def list_comments(
    meeting_id: UUID,
    current_user: CurrentUser,
    db_session: DBSession,
    page: int = Query(1, ge=1),
):
    return await list_comments_impl(meeting_id, current_user, db_session, page, include_own_notes=True)


async def list_comments_impl(meeting_id, current_user, db_session, page, *, include_own_notes=False):
    _, _, project = await context(db_session, current_user, meeting_id)
    visible = MeetingComment.kind != "private"
    if include_own_notes:
        visible = or_(visible, MeetingComment.author_id == current_user.id)
    query = (
        select(MeetingComment, User, member_name(project.lab_id))
        .join(User, User.id == MeetingComment.author_id)
        .where(
            MeetingComment.meeting_id == meeting_id,
            visible,
        )
    )
    total = await db_session.scalar(select(func.count()).select_from(query.subquery()))
    rows = (
        await db_session.execute(
            query.order_by(MeetingComment.created_at, MeetingComment.id)
            .offset((page - 1) * 50)
            .limit(50)
        )
    ).all()
    return {
        "items": [
            {
                "id": c.id,
                "body": c.body,
                "kind": c.kind,
                "reply_to": c.reply_to,
                "author": {"id": u.id, "name": name, "username": u.username},
                "created_at": c.created_at,
            }
            for c, u, name in rows
        ],
        "total": total,
    }


@router.post("/{meeting_id}/comments")
async def add_comment(
    meeting_id: UUID, data: Comment, current_user: CurrentUser, db_session: DBSession
):
    result = await add_comment_impl(meeting_id, data, current_user, db_session)
    await db_session.commit()
    return result


async def add_comment_impl(meeting_id, data: Comment, current_user, db_session):
    _, meeting, project = await context(
        db_session, current_user, meeting_id, "read" if data.kind == "private" else "comment"
    )
    if data.kind == "private":
        await require_module(db_session, project.lab_id, "meetings")
    if data.kind == "review" and meeting.status != "held":
        raise HTTPException(422, "Retrospectives require a held meeting")
    if data.reply_to:
        parent = await db_session.get(MeetingComment, data.reply_to)
        if not parent or parent.meeting_id != meeting_id or parent.kind == "private" or data.kind != "comment":
            raise HTTPException(404, "Reply target unavailable")
    if not data.body.strip():
        raise HTTPException(422, "Comment cannot be empty")
    await db_session.scalar(
        select(User.id).where(User.id == current_user.id).with_for_update()
    )
    existing = await db_session.get(MeetingComment, data.id)
    if existing:
        if (
            existing.meeting_id != meeting_id
            or existing.author_id != current_user.id
            or existing.body not in (data.body, data.body.strip())
            or existing.kind != data.kind or existing.reply_to != data.reply_to
        ):
            raise HTTPException(409, "Comment key belongs to another request")
        return {"id": existing.id}
    db_session.add(
        MeetingComment(
            id=data.id,
            meeting_id=meeting_id,
            author_id=current_user.id,
            body=data.body, kind=data.kind, reply_to=data.reply_to,
        )
    )
    await db_session.flush()
    return {"id": data.id}


@router.post("/{meeting_id}/work")
async def link_work(
    meeting_id: UUID, data: WorkLink, current_user: CurrentUser, db_session: DBSession
):
    result = await link_work_impl(meeting_id, data, current_user, db_session)
    await db_session.commit()
    return result


@router.post("/{meeting_id}/actions")
async def create_action(
    meeting_id: UUID, data: Action, current_user: CurrentUser, db_session: DBSession
):
    result = await create_action_impl(meeting_id, data, current_user, db_session)
    await db_session.commit()
    return result


async def create_meeting_impl(
    data: Create, current_user: CurrentUser, db_session: DBSession
):
    await lock_meeting_key(db_session, data.id)
    organization_room = await db_session.get(MeetingSpace, data.id)
    if organization_room and organization_room.project_meeting_id is None:
        raise HTTPException(409, "Meeting identity already in use")
    project = await project_context(
        db_session, current_user, data.project_id, write=True, lock=True
    )
    await require_module(db_session, project.lab_id, "meetings")
    # Preserve the create digest used by clients before format selection.
    definition = data.model_dump(mode="json", exclude={"body_format"} if data.body_format != "md" else set())
    if data.booking is None:
        definition.pop("booking", None)
    for key in ("previous_id", "agenda"):
        if definition.get(key) is None:
            definition.pop(key, None)
    digest = canonical_digest(definition)
    existing = await db_session.get(Meeting, data.id)
    if existing:
        entry, meeting, project = await context(db_session, current_user, data.id)
        if (
            entry.created_by_user_id != current_user.id
            or meeting.create_digest != digest
        ):
            raise HTTPException(
                409, "Meeting creation key belongs to different content"
            )
        return await payload(db_session, current_user, entry, meeting, project)
    if data.previous_id:
        if data.status != "planned":
            raise HTTPException(422, "Follow-ups must start as planned")
        await meeting_plans.check_previous(db_session, current_user, project, data.previous_id)
    from app.services.feishu_meeting import validate_choice
    await validate_choice(db_session, data.id, project.lab_id, current_user, None, data.booking, None, data.status)
    if await db_session.get(ResearchLogEntry, data.id):
        raise HTTPException(409, "Document ID already exists")
    entry = ResearchLogEntry(
        id=data.id,
        scope_type="project",
        lab_id=project.lab_id,
        project_id=project.id,
        kind="meeting",
        title=data.title,
        body=stored_body(data.body, data.body_format),
        occurred_at=data.occurred_at or data.scheduled_at or datetime.now(UTC),
        created_by_user_id=current_user.id,
        revision=1,
    )
    db_session.add(entry)
    await db_session.flush()
    db_session.add(
        ResearchDocument(
            id=entry.id,
            format_version="aimd.v1",
            state="draft",
            record_data={},
            file_ids=[],
            tags=[],
            collection="",
            origin={},
        )
    )
    await db_session.flush()
    meeting = Meeting(
        document_id=entry.id,
        **{
            k: getattr(data, k)
            for k in [
                "status",
                "visibility",
                "scheduled_at",
                "time_precision",
                "time_zone",
            ]
        },
        booking=data.booking.model_dump(mode="json") if data.booking else None,
        create_digest=digest,
        previous_id=data.previous_id,
    )
    db_session.add(meeting)
    await db_session.flush()
    meeting.booking = await reserve(db_session, data.id, project.lab_id, current_user, data.booking, data.scheduled_at, data.status, project=True)
    await set_people(db_session, current_user, project, entry, data, creating=True)
    await db_session.flush()
    await meeting_plans.save_agenda(db_session, current_user, project, entry, data.agenda)
    await revision(db_session, current_user, entry, meeting, "Meeting created")
    await db_session.flush()
    return await payload(db_session, current_user, entry, meeting, project)


async def update_meeting_impl(
    meeting_id: UUID, data: Update, current_user: CurrentUser, db_session: DBSession
):
    entry, meeting, project = await context(
        db_session, current_user, meeting_id, "edit", lock=True
    )
    if entry.revision != data.expected_revision:
        raise HTTPException(409, "Meeting changed. Reload and compare before saving.")
    if meeting.previous_id and meeting.status == "cancelled" and data.status != "cancelled":
        await project_context(db_session, current_user, project.id, write=True, lock=True)
        await meeting_plans.check_successor(db_session, meeting.previous_id)
    if entry.created_by_user_id != current_user.id:
        current_people, _ = await people(db_session, meeting_id)
        old = [
            {**p, "user_id": str(p["user_id"]) if p["user_id"] else None}
            for p in current_people
        ]
        new = [p.model_dump(mode="json") for p in data.participants]
        if data.visibility != meeting.visibility or data.access or old != new:
            raise HTTPException(
                403, "Only the author changes audience and participants"
            )
    else:
        await set_people(db_session, current_user, project, entry, data)
    from app.services.feishu_meeting import validate_choice
    await validate_choice(db_session, meeting_id, project.lab_id, current_user, meeting.booking, data.booking, meeting.status, data.status)
    if entry.created_by_user_id != current_user.id:
        if (data.booking is not None and data.booking.model_dump(mode="json") != meeting.booking) or (
            meeting.booking and (data.scheduled_at != meeting.scheduled_at or data.status != meeting.status)
        ):
            raise HTTPException(403, "Only the organizer changes the reservation")
    elif data.booking is not None:
        meeting.booking = await reserve(db_session, meeting_id, project.lab_id, current_user, data.booking, data.scheduled_at, data.status, project=True, previous=meeting.booking)
    if meeting.booking and data.booking is None:
        from app.services.meeting_booking import Booking
        try:
            saved_booking = Booking.model_validate(meeting.booking)
            saved_booking.validate_start(data.scheduled_at)
            if entry.created_by_user_id == current_user.id:
                meeting.booking = await reserve(db_session, meeting_id, project.lab_id, current_user, saved_booking, data.scheduled_at, data.status, project=True, previous=meeting.booking)
        except ValueError as exc:
            raise HTTPException(422, "Invalid booking interval") from exc
    doc = await db_session.get(ResearchDocument, entry.id)
    source = data.body_format or ("md" if doc.format_version == "md.v1" else "aimd")
    entry.title, entry.body = data.title, stored_body(data.body, source)
    doc.format_version = "aimd.v1"
    entry.occurred_at = data.occurred_at or data.scheduled_at or entry.occurred_at
    entry.revision += 1
    entry.updated_at = datetime.now(UTC)
    for key in ["status", "visibility", "scheduled_at", "time_precision", "time_zone"]:
        setattr(meeting, key, getattr(data, key))
    await db_session.flush()
    await meeting_plans.save_agenda(db_session, current_user, project, entry, data.agenda)
    await revision(db_session, current_user, entry, meeting, "Meeting updated")
    await db_session.flush()
    return await payload(db_session, current_user, entry, meeting, project)


async def link_work_impl(
    meeting_id: UUID, data: WorkLink, current_user: CurrentUser, db_session: DBSession,
    *, return_meeting: bool = True,
):
    entry, meeting, project = await context(
        db_session, current_user, meeting_id, "comment", lock=True
    )
    if entry.revision != data.expected_revision:
        raise HTTPException(
            409, "Meeting changed; review the saved meeting before linking work"
        )
    task = await db_session.get(ResearchTask, data.task_id)
    work = await db_session.get(ProjectWork, data.task_id)
    if not task or not work or task.project_id != project.id or task.archived_at:
        raise HTTPException(422, "Choose an existing work item in this project")
    if not await db_session.get(MeetingWorkLink, (meeting_id, task.id)):
        db_session.add(
            MeetingWorkLink(
                meeting_id=meeting_id,
                task_id=task.id,
                relation="discussed",
                source_revision=entry.revision,
                created_by_user_id=current_user.id,
            )
        )
        await db_session.flush()
    if return_meeting:
        return await payload(db_session, current_user, entry, meeting, project)


async def create_action_impl(
    meeting_id: UUID, data: Action, current_user: CurrentUser, db_session: DBSession,
    *, return_meeting: bool = True,
):
    from app.routers.project_work import create_work_impl

    entry, meeting, project = await context(
        db_session, current_user, meeting_id, "comment", lock=True
    )
    await project_context(db_session, current_user, project.id, write=True, lock=True)
    await require_module(db_session, project.lab_id, "work")
    link = await db_session.get(MeetingWorkLink, (meeting_id, data.id))
    if not link and entry.revision != data.expected_revision:
        raise HTTPException(
            409, "Meeting changed; review the saved minutes before creating an action"
        )
    values = data.model_dump(exclude={"expected_revision"})
    source = {
        "kind": "document",
        "id": str(meeting_id),
        "version": str(data.expected_revision),
    }
    values["evidence"] = [source, *values["evidence"]]
    await create_work_impl(
        WorkCreate(project_id=project.id, **values), current_user, db_session
    )
    if not link:
        db_session.add(
            MeetingWorkLink(
                meeting_id=meeting_id,
                task_id=data.id,
                relation="created",
                source_revision=data.expected_revision,
                created_by_user_id=current_user.id,
            )
        )
    await db_session.flush()
    if return_meeting:
        return await payload(db_session, current_user, entry, meeting, project)


def ordered_actions(actions: list[ActionDraft]) -> list[ActionDraft]:
    """Resolve local references first. Existing project references use normal validation."""
    remaining = {action.id: action for action in actions}
    ordered = []
    while remaining:
        # At most 50 rows. Pick the first eligible row to keep independent work in order.
        for action in remaining.values():
            if remaining.keys().isdisjoint(action.dependency_ids):
                break
        else:
            raise HTTPException(422, "Dependencies cannot form a cycle")
        ordered.append(remaining.pop(action.id))
    return ordered


async def action_batch_impl(meeting_id, data, current_user, db_session):
    from app.models.meeting import MeetingActionBatch

    entry, meeting, project = await context(
        db_session, current_user, meeting_id, "comment", lock=True
    )
    await project_context(db_session, current_user, project.id, write=True, lock=True)
    await require_module(db_session, project.lab_id, "work")
    digest = canonical_digest(data.model_dump(mode="json"))
    receipt = await db_session.get(MeetingActionBatch, data.request_id)
    if receipt:
        if (
            receipt.meeting_id != meeting_id
            or receipt.actor_id != current_user.id
            or receipt.digest != digest
        ):
            raise HTTPException(409, "Batch request ID belongs to different content")
        return await payload(db_session, current_user, entry, meeting, project)
    if entry.revision != data.expected_revision:
        raise HTTPException(409, "Meeting changed; refresh before creating actions")
    identities = [a.id for a in data.actions] + data.existing_work_ids
    if len(identities) != len(set(identities)):
        raise HTTPException(422, "An action may appear only once in a batch")
    for action in ordered_actions(data.actions):
        await create_action_impl(
            meeting_id,
            Action(**action.model_dump(), expected_revision=data.expected_revision),
            current_user,
            db_session,
            return_meeting=False,
        )
    for identity in data.existing_work_ids:
        await link_work_impl(
            meeting_id,
            WorkLink(task_id=identity, expected_revision=data.expected_revision),
            current_user,
            db_session,
            return_meeting=False,
        )
    db_session.add(
        MeetingActionBatch(
            id=data.request_id,
            meeting_id=meeting_id,
            actor_id=current_user.id,
            digest=digest,
        )
    )
    await db_session.flush()
    return await payload(db_session, current_user, entry, meeting, project)


@router.post("/{meeting_id}/actions/batch")
async def action_batch(
    meeting_id: UUID,
    data: ActionBatch,
    current_user: CurrentUser,
    db_session: DBSession,
):
    result = await action_batch_impl(meeting_id, data, current_user, db_session)
    await db_session.commit()
    return result


async def create_with_actions_impl(data, current_user, db_session):
    if data.actions.expected_revision != 1:
        raise HTTPException(422, "A new meeting starts at revision 1")
    await create_meeting_impl(data.meeting, current_user, db_session)
    return await action_batch_impl(
        data.meeting.id, data.actions, current_user, db_session
    )


@router.post("/with-actions")
async def create_with_actions(
    data: MeetingWithActions, current_user: CurrentUser, db_session: DBSession
):
    from app.routers.feishu_meetings import sync_saved_booking

    result = await create_with_actions_impl(data, current_user, db_session)
    await db_session.commit()
    await sync_saved_booking(data.meeting.id, data.meeting.booking, current_user, db_session)
    return result
