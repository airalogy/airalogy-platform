"""Private project meeting materials. The library is a filtered view, never a copy."""

import hashlib
from typing import Annotated, Literal
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import cast, func, or_, select
from sqlalchemy.dialects.postgresql import JSONB

from app.config import config
from app.database import DBSession
from app.libs.file_storage import get_file_content
from app.models.knowledge import ResearchFileBlob
from app.models.meeting import MeetingAsset, MeetingParticipant
from app.models.project_person import ProjectPerson
from app.models.research_log import ResearchLogEntry
from app.models.user import User
from app.routers.depends import CurrentUser
from app.routers.research_materials import cleanup_material_uploads, material_blob
from app.services.aimd_body import stored_body
from app.services.knowledge import (
    assert_research_file_upload_quota,
    safe_download_filename,
)
from app.services.meetings import authorize_meeting, meeting_read_condition
from app.services.project_work import project_context
from app.services.research_runtime import has_research_capability

router = APIRouter()
Kind = Literal["document", "file"]


def readable(user_id):
    # Resolve actual accounts only. Attendance text and names confer no access.
    invited = (
        select(MeetingParticipant.id)
        .outerjoin(ProjectPerson, ProjectPerson.id == MeetingParticipant.person_id)
        .where(
            MeetingParticipant.meeting_id == MeetingAsset.meeting_id,
            MeetingParticipant.attendance_only.is_(False),
            MeetingParticipant.attendance.in_(("invited", "attended")),
            func.coalesce(MeetingParticipant.user_id, ProjectPerson.user_id) == user_id,
        )
        .exists()
    )
    return (
        select(MeetingAsset, ResearchFileBlob, ResearchLogEntry)
        .select_from(MeetingAsset)
        .join(ResearchLogEntry, ResearchLogEntry.id == MeetingAsset.meeting_id)
        .join(ResearchFileBlob, ResearchFileBlob.id == MeetingAsset.blob_id)
        .where(
            ResearchLogEntry.archived_at.is_(None),
            meeting_read_condition(user_id),
            or_(
                MeetingAsset.author_id == user_id,
                ResearchLogEntry.created_by_user_id == user_id,
                MeetingAsset.audience == "meeting",
                (MeetingAsset.audience == "invited") & invited,
                (MeetingAsset.audience == "selected")
                & cast(MeetingAsset.recipients, JSONB).contains([str(user_id)]),
            ),
        )
    )


def describe(asset, blob, entry, user):
    return {
        "id": asset.id,
        "filename": asset.filename,
        "kind": asset.kind,
        "created_at": asset.created_at,
        "size_bytes": blob.size_bytes,
        "meeting_id": entry.id,
        "meeting_title": entry.title,
        "audience": asset.audience,
        "linked": asset.linked,
        "own": user.id in (entry.created_by_user_id, asset.author_id),
    }


async def linked_assets(db, user, entry):
    rows = await db.execute(
        readable(user.id)
        .where(MeetingAsset.meeting_id == entry.id, MeetingAsset.linked)
        .order_by(MeetingAsset.created_at, MeetingAsset.id)
    )
    return [describe(asset, blob, entry, user) for asset, blob, _ in rows]


@router.get("/assets/library")
async def library(
    project_id: UUID,
    kind: Kind,
    current_user: CurrentUser,
    db_session: DBSession,
    q: str = Query("", max_length=200),
    offset: int = Query(0, ge=0),
):
    await project_context(db_session, current_user, project_id)
    query = readable(current_user.id).where(
        ResearchLogEntry.project_id == project_id, MeetingAsset.kind == kind
    )
    if q.strip():
        query = query.where(
            or_(
                MeetingAsset.filename.icontains(q.strip(), autoescape=True),
                ResearchLogEntry.title.icontains(q.strip(), autoescape=True),
            )
        )
    rows = (
        await db_session.execute(
            query.order_by(MeetingAsset.created_at.desc(), MeetingAsset.id)
            .offset(offset)
            .limit(31)
        )
    ).all()
    return {
        "items": [describe(*row, current_user) for row in rows[:30]],
        "more": len(rows) > 30,
    }


@router.post("/{meeting_id}/assets")
async def add_asset(
    meeting_id: UUID,
    current_user: CurrentUser,
    db_session: DBSession,
    file: UploadFile,
    request_id: Annotated[UUID, Form()],
    kind: Annotated[Kind, Form()],
    revision: Annotated[int, Form(ge=1)],
    audience: Annotated[Literal["invited", "meeting", "selected"], Form()] = "invited",
    recipients: Annotated[list[UUID] | None, Form()] = None,
):
    keys = []
    try:
        result = await add_asset_impl(
            meeting_id, current_user, db_session, file, request_id, kind, revision,
            audience, recipients, uploaded_keys=keys,
        )
        await db_session.commit()
        return result
    except Exception:
        await cleanup_material_uploads(db_session, keys)
        raise


async def add_asset_impl(
    meeting_id, current_user, db_session, file: UploadFile, request_id, kind: Kind,
    revision, audience, recipients, *, uploaded_keys, project_id=None,
):
    """Stage an attachment. The caller commits it with its audit record."""
    from app.routers.meetings import context

    entry, _, project = await context(
        db_session, current_user, meeting_id, "edit", lock=True
    )
    if project_id is not None and project.id != project_id:
        raise HTTPException(404, "Meeting unavailable")
    targets = sorted(set(recipients or []))
    if bool(targets) != (audience == "selected") or len(targets) > 100:
        raise HTTPException(422, "Check the material audience")
    if entry.revision != revision:
        raise HTTPException(409, "Recheck the meeting audience")
    for identity in targets:
        member = await db_session.get(User, identity)
        if not member or not await has_research_capability(
            db_session, user=member, project=project, capability="log.read"
        ):
            raise HTTPException(422, "Choose accounts with meeting access")
        try:
            await authorize_meeting(db_session, member, entry)
        except HTTPException as exc:
            raise HTTPException(422, "Choose accounts with meeting access") from exc
    filename = safe_download_filename(file.filename or "meeting.bin")
    data = await file.read(config.KNOWLEDGE_PDF_MAX_BYTES + 1)
    if not data or len(data) > config.KNOWLEDGE_PDF_MAX_BYTES:
        raise HTTPException(413, "Empty or oversized material")
    if kind == "document":
        try:
            body = data.decode("utf-8-sig")
        except UnicodeError as exc:
            raise HTTPException(422, "Expected UTF-8 AIMD") from exc
        if filename.lower().endswith(".md"):
            body = stored_body(body, "md")
            filename = filename[:-3] + ".aimd"
            data = body.encode("utf-8")
            if len(data) > config.KNOWLEDGE_PDF_MAX_BYTES:
                raise HTTPException(413, "Oversized material")
        if (
            not filename.lower().endswith(".aimd")
            or not body.strip()
            or len(body) > 200000
            or "\x00" in body
        ):
            raise HTTPException(422, "Expected an AIMD document")
    values = dict(
        meeting_id=meeting_id,
        author_id=current_user.id,
        filename=filename,
        audience=audience,
        recipients=[str(t) for t in targets],
        kind=kind,
    )
    old = await db_session.get(MeetingAsset, request_id)
    if old:
        blob = await db_session.get(ResearchFileBlob, old.blob_id)
        if (
            any(getattr(old, k) != v for k, v in values.items())
            or blob.checksum_sha256 != hashlib.sha256(data).hexdigest()
        ):
            raise HTTPException(409, "Material request already used")
        return describe(old, blob, entry, current_user)
    await assert_research_file_upload_quota(db_session, current_user.id, len(data))
    try:
        blob = await material_blob(db_session, filename, data, uploaded_keys)
    except (ValueError, SyntaxError, OSError) as exc:
        raise HTTPException(415, "Invalid material format") from exc
    asset = MeetingAsset(id=request_id, blob_id=blob.id, **values)
    db_session.add(asset)
    await db_session.flush()
    return describe(asset, blob, entry, current_user)


@router.get("/{meeting_id}/assets/{asset_id}")
async def download(
    meeting_id: UUID, asset_id: UUID, current_user: CurrentUser, db_session: DBSession
):
    from app.routers.meetings import context

    await context(db_session, current_user, meeting_id)
    row = (
        await db_session.execute(
            readable(current_user.id).where(
                MeetingAsset.id == asset_id, MeetingAsset.meeting_id == meeting_id
            )
        )
    ).one_or_none()
    if not row:
        raise HTTPException(404, "Material unavailable")
    asset, blob, _ = row
    data = await get_file_content(blob.storage_object_key, backend=blob.storage_backend)
    if hashlib.sha256(data).hexdigest() != blob.checksum_sha256:
        raise HTTPException(502, "Material integrity check failed")
    return Response(
        data,
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(asset.filename, safe='')}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.put("/{meeting_id}/assets/{asset_id}/link")
async def set_link(
    meeting_id: UUID,
    asset_id: UUID,
    linked: bool,
    current_user: CurrentUser,
    db_session: DBSession,
):
    from app.routers.meetings import context

    entry, _, _ = await context(db_session, current_user, meeting_id, "edit", lock=True)
    asset = await db_session.get(MeetingAsset, asset_id)
    if (
        not asset
        or asset.meeting_id != meeting_id
        or current_user.id not in (asset.author_id, entry.created_by_user_id)
    ):
        raise HTTPException(404, "Material unavailable")
    asset.linked = linked
    await db_session.commit()
    return {"linked": linked}
