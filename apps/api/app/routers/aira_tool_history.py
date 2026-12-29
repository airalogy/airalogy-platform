"""Owner-only Aira tool history. Resolve every business object again on read."""
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.database import DBSession
from app.models.chat import Chat, TOOL_CHAT
from app.routers.activity_review import Question, report_sources
from app.routers.depends import CurrentUser
from app.routers.research_tasks import _project, _task_context
from app.services import activity_review as activity
from app.services.aira_tool_history import ToolThread, append_turn, evidence_digest
from app.services.organization_modules import require_module
from app.services.research_runtime import require_research_capability

router = APIRouter(prefix="/aira/tool-history", tags=["Aira tool history"])


class Heatmap(BaseModel):
    kind: Literal["activity-heatmap"]
    question: str = Field(max_length=4000)
    window: activity.ReviewWindow
    replace_last: bool = False


class CreatedTask(BaseModel):
    kind: Literal["research-task-draft"]
    task_id: UUID


class Draft(BaseModel):
    kind: Literal["draft"]
    continuation: UUID | None = None
    project_id: UUID
    question: str = Field(max_length=16000)
    title: str = Field(max_length=500)
    goal: str = Field(max_length=20000)
    criteria: str = Field(max_length=20000)
    stops: str = Field(max_length=20000)
    warnings: list[str] = Field(default_factory=list, max_length=50)


async def resolve(db, user, thread, turn):
    kind = turn["kind"]
    if kind == "research-task-draft":
        task, project, _ = await _task_context(db, user, UUID(turn["task_id"]))
        thread.check_project(project.id)
        await require_module(db, project.lab_id, "automation")
        return {**turn, "title": task.title}
    if kind == "draft":
        project = await _project(db, UUID(turn["project_id"]))
        thread.check_project(project.id)
        await require_research_capability(db, user=user, project=project, capability="research.create")
        await require_module(db, project.lab_id, "automation")
        return {**turn, "project_name": project.name}
    window = activity.ReviewWindow(**turn["window"])
    thread.check_project(window.project_id)
    ctx = await activity.context(db, user, window)
    if (window.members is None and not ctx.manager) or (
        window.members is not None and not set(window.members).issubset(ctx.members)
    ):
        raise HTTPException(403, "Member unavailable")
    if kind == "activity-review":
        question = Question(**turn["window"], question=turn["question"], period_only=turn["period_only"])
        rows = await report_sources(db, user, question, ctx)
        if evidence_digest(rows) != turn["digest"]:
            raise HTTPException(409, "Review sources changed")
    return {key: value for key, value in turn.items() if key != "digest"}


@router.post("")
async def remember(thread: ToolThread, turn: Heatmap | CreatedTask | Draft, user: CurrentUser, db: DBSession):
    data = turn.model_dump(mode="json", exclude_none=True)
    await resolve(db, user, thread, data)
    await append_turn(db, user, thread, data)
    return {"saved": True}


def owned(user):
    return select(Chat).where(Chat.user_id == user.id, Chat.type == TOOL_CHAT)


@router.get("")
async def recent(user: CurrentUser, db: DBSession, response: Response,
                 project: UUID | None = None, parent: str = ""):
    response.headers["Cache-Control"] = "private, no-store"
    query = owned(user).where(Chat.context["project"].as_string() == str(project or ""))
    if parent:
        query = query.where(Chat.context["parent"].as_string() == parent)
    chats = await db.scalars(query.where(Chat.messages[0]["kind"].as_string().is_not(None)).order_by(Chat.updated_at.desc()).limit(20))
    # No project names, questions or excerpts in the index.
    return [{"id": c.id, "updated": c.updated_at, "kind": c.messages[-1]["kind"]}
            for c in chats if c.messages]


@router.get("/{thread_id}")
async def restore(thread_id: UUID, user: CurrentUser, db: DBSession, response: Response,
                  project: UUID | None = None):
    response.headers["Cache-Control"] = "private, no-store"
    chat = await db.scalar(owned(user).filter_by(id=thread_id))
    if not chat or chat.context["project"] != str(project or ""):
        raise HTTPException(404, "Conversation unavailable")
    thread = ToolThread(id=thread_id, project=project, parent=chat.context["parent"])
    turns = []
    for turn in chat.messages:
        try:
            turns.append(await resolve(db, user, thread, turn))
        except HTTPException as exc:
            if exc.status_code not in (403, 404, 409, 422):
                raise
            # Later replies may depend on earlier evidence.
            return {"thread": thread, "turns": [{"kind": "unavailable"}]}
    return {"thread": thread, "turns": turns}


@router.delete("/{thread_id}/draft")
async def discard(thread_id: UUID, user: CurrentUser, db: DBSession):
    chat = await db.scalar(owned(user).filter_by(id=thread_id).with_for_update())
    if chat and chat.messages and chat.messages[-1]["kind"] == "draft":
        chat.messages.pop()
        await db.commit()
    return {"discarded": True}
