"""Only the owner can resume or change a draft. Restoring never replays a tool."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.database import DBSession
from app.models.chat import AiraDraft
from app.routers.aira_tool_history import Draft
from app.routers.depends import CurrentUser
from app.services import aira_drafts as drafts


def private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/aira/drafts", dependencies=[Depends(private)], tags=["Aira drafts"])


class Protocol(BaseModel):
    kind: Literal["protocol-draft"]
    question: str = Field(max_length=20000)
    content: str = Field(max_length=200000)
    title: str = Field(max_length=100)
    valid: bool
    diagnostic: str | None = Field(default=None, max_length=4000)


class ToolSave(BaseModel):
    project: UUID | None = None
    parent: UUID | None = None
    revision: int = Field(ge=0)
    content: Protocol | Draft
    manual: bool = False


class Edit(BaseModel):
    revision: int = Field(ge=1)
    title: str = Field(max_length=240)
    body: str = Field(max_length=200000)


async def payload(db, row):
    result = drafts.detail(row)
    if row.kind == "task":
        from app.models.project import Project
        project = await db.get(Project, UUID(row.guards["task_project"]))
        result["content"] = {**result["content"], "project_name": project.name}
    return result


@router.get("")
async def recent(user: CurrentUser, db: DBSession, project: UUID | None = None,
                 parent: UUID | None = None, offset: int = 0):
    """Never expose a title in the index, even when a source was revoked."""
    rows = await db.execute(select(AiraDraft.id, AiraDraft.kind, AiraDraft.updated_at).where(
        AiraDraft.user_id == user.id, AiraDraft.project_id == project,
        AiraDraft.conversation_id == parent, AiraDraft.kind != "meeting",
        AiraDraft.updated_at > drafts.now() - drafts.LIFETIME,
    ).order_by(AiraDraft.updated_at.desc(), AiraDraft.id).offset(max(0, offset)).limit(20))
    return [{"id": key, "kind": kind, "updated_at": stamp} for key, kind, stamp in rows]


@router.get("/{key}")
async def read(key: UUID, user: CurrentUser, db: DBSession):
    row = await drafts.owned(db, user, key)
    await drafts.authorize(db, user, row)
    return await payload(db, row)


@router.get("/{key}/versions/{version}")
async def preview_version(key: UUID, version: int, revision: int, user: CurrentUser, db: DBSession):
    """Compare a snapshot without restoring it, advancing its TTL or exposing chat history."""
    row = await drafts.owned(db, user, key)
    await drafts.authorize(db, user, row)
    if row.kind not in {"document", "protocol"}:
        raise drafts.unavailable()
    if revision != row.revision:
        raise drafts.changed()
    target = next((v["content"] for v in row.versions if v["revision"] == version), None)
    if target is None:
        raise HTTPException(409, "Version unavailable")
    body = target["body" if row.kind == "document" else "content"]
    return {"title": target["title"], "body": body}


@router.put("/{key}")
async def save_tool(key: UUID, data: ToolSave, user: CurrentUser, db: DBSession):
    task = isinstance(data.content, Draft)
    guards = {"task_project": data.content.project_id} if task else {}
    row = await drafts.write(db, user, key, "task" if task else "protocol", data.revision,
                             data.project, data.parent, data.content.model_dump(mode="json", exclude_none=True),
                             guards=guards, manual=data.manual)
    result = drafts.metadata(row)
    await db.commit()
    return result


@router.patch("/{key}")
async def edit(key: UUID, data: Edit, user: CurrentUser, db: DBSession):
    row = await drafts.checked(db, user, key, data.revision)
    if row.kind != "document":
        raise drafts.unavailable()
    drafts.append(row, {**row.versions[-1]["content"], "title": data.title, "body": data.body}, manual=True)
    result = drafts.metadata(row)
    await db.commit()
    return result


@router.post("/{key}/restore/{version}")
async def restore(key: UUID, version: int, revision: int, user: CurrentUser, db: DBSession):
    row = await drafts.checked(db, user, key, revision)
    target = next((v for v in row.versions if v["revision"] == version), None)
    if not target:
        raise HTTPException(409, "Version unavailable")
    drafts.append(row, target["content"])
    result = await payload(db, row)
    await db.commit()
    return result


@router.delete("/{key}")
async def discard(key: UUID, revision: int, user: CurrentUser, db: DBSession):
    row = await drafts.owned(db, user, key, lock=True)
    if row.revision != revision:
        raise drafts.changed()
    await db.delete(row)
    await db.commit()
    return {"discarded": True}
