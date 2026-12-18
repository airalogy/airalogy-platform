"""Private recording drafts. Only explicit Record submission publishes research data."""

import json
from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException, Path, Response
from pydantic import BaseModel, Field
from sqlalchemy import BigInteger, select

from app.database import DBSession
from app.models.project import Project
from app.models.project_work import RecordingDraft
from app.models.protocol import Protocol
from app.routers.depends import CurrentUser
from app.routers.permission import check_user_permission
from app.services.workspace_pins import retire_draft_pin

router = APIRouter(prefix="/recording-drafts", tags=["recording-drafts"])


class DraftScope(BaseModel):
    focus: str | None = Field(default=None, max_length=256)
    version: str = Field(default="", max_length=128)
    query: dict[str, str] = Field(default_factory=dict, max_length=12)


class DraftContent(BaseModel):
    data: dict
    scope: DraftScope
    simulatedFields: list[str] = Field(default_factory=list, max_length=1024)
    timestamp: int = Field(ge=0, le=8640000000000000)


class DraftSave(BaseModel):
    revision: int = Field(ge=0)
    content: DraftContent | None
    submitted_record_id: UUID | None = None


async def authorize(db, user, protocol_id, write=False):
    query = select(Protocol).where(
        Protocol.id == protocol_id, Protocol.deleted_at.is_(None)
    )
    protocol = await db.scalar(query.with_for_update() if write else query)
    if not protocol:
        raise HTTPException(404, "Protocol unavailable")
    project = await db.get(Project, protocol.project_id)
    if not project or project.deleted_at:
        raise HTTPException(404, "Project unavailable")
    try:
        await check_user_permission(
            db, project, user, "create_record", protocol=protocol
        )
    except HTTPException as exc:
        if exc.status_code == 400 and exc.detail == "Permission denied":
            raise HTTPException(403, "Draft access denied") from exc
        raise


@router.get("")
async def list_drafts(
    current_user: CurrentUser,
    db_session: DBSession,
    response: Response,
    protocol_id: UUID | None = None,
):
    response.headers["Cache-Control"] = "private, no-store"
    columns = [
        RecordingDraft.protocol_id,
        RecordingDraft.draft_key,
        RecordingDraft.revision,
    ]
    if protocol_id:
        query = select(*columns, RecordingDraft.content).where(
            RecordingDraft.protocol_id == protocol_id
        )
    else:
        # Home only needs destinations; leave field values and attachments in the database.
        query = select(
            *columns,
            RecordingDraft.content["scope"].label("scope"),
            RecordingDraft.content["timestamp"]
            .as_string()
            .cast(BigInteger)
            .label("timestamp"),
        )
    rows = await db_session.execute(
        query.where(RecordingDraft.user_id == current_user.id).order_by(
            RecordingDraft.updated_at.desc()
        )
    )
    allowed = {}
    items = []
    for row in rows:
        if row.protocol_id not in allowed:
            try:
                await authorize(db_session, current_user, row.protocol_id)
                allowed[row.protocol_id] = True
            except HTTPException as exc:
                if exc.status_code not in (403, 404):
                    raise
                allowed[row.protocol_id] = False
        if allowed[row.protocol_id]:
            if protocol_id:
                content = row.content or {"deleted": True}
            else:
                content = (
                    {"scope": row.scope, "timestamp": row.timestamp}
                    if row.timestamp is not None
                    else {"deleted": True}
                )
            items.append(
                {
                    **content,
                    "draftId": row.draft_key,
                    "protocolId": row.protocol_id,
                    "revision": row.revision,
                }
            )
    return {"items": items}


@router.put("/{protocol_id}/{key}")
async def save_draft(
    protocol_id: UUID,
    body: DraftSave,
    current_user: CurrentUser,
    db_session: DBSession,
    key: str = Path(min_length=1, max_length=128),
):
    await authorize(db_session, current_user, protocol_id, write=True)
    row = await db_session.get(RecordingDraft, (current_user.id, protocol_id, key))
    content = body.content.model_dump() if body.content else None
    if (
        content is not None
        and len(json.dumps(content, ensure_ascii=False).encode()) > 4 * 1024 * 1024
    ):
        raise HTTPException(413, "Draft exceeds 4 MiB")
    if row and row.content == content:
        return {"revision": row.revision}
    if body.revision != (row.revision if row else 0):
        raise HTTPException(409, "Another device saved a different draft")
    if not row:
        row = RecordingDraft(
            user_id=current_user.id, protocol_id=protocol_id, draft_key=key, revision=0
        )
        db_session.add(row)
    if content is None:
        # Only change the pin after the revision guard succeeds. A concurrent
        # edit must keep its draft and its shortcut.
        await retire_draft_pin(
            db_session, current_user, protocol_id, key, body.submitted_record_id
        )
    row.revision += 1
    row.content = content
    row.updated_at = datetime.now(UTC)
    revision = row.revision
    await db_session.commit()
    return {"revision": revision}
