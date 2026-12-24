"""Confirmed uploads into an existing meeting. Content grants never grant an audience."""

import base64
import binascii
import hashlib
import io
from datetime import UTC, datetime
from pathlib import PurePath
from typing import Literal
from uuid import UUID

from fastapi import HTTPException, UploadFile
from pydantic import Field, field_validator
from sqlalchemy import select

from app.services.aimd_body import stored_body
from app.models.lab import Lab
from app.models.meeting_workspace import MeetingSpace
from app.models.research_document import ResearchDocument
from app.models.research_log import ResearchLogEntry
from app.routers import meetings
from app.services import external_access as boundary
from app.services.browser_paths import project_browser_path
from app.services.external_research_contracts import Strict
from app.services.meeting_transcript import import_original
from app.services.meeting_workspace import add_minutes_edition, sources

SCOPE = "meetings:upload"
DIRECT_SCOPE = "meetings:upload:direct"


class SaveValidatedMeetingUpload(Strict):
    operation_id: UUID
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")


class MeetingUpload(Strict):
    meeting_id: UUID
    request_key: str = Field(min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    filename: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1, max_length=1024 * 1024)

    @field_validator("filename")
    @classmethod
    def filename_only(cls, value):
        value.encode("utf-8")
        if any(c in "/\\" or ord(c) < 32 for c in value):
            raise ValueError("Supply a filename without a path")
        if PurePath(value).suffix.lower() not in {
            ".srt",
            ".vtt",
            ".txt",
            ".md",
            ".aimd",
        }:
            raise ValueError("Choose SRT, VTT, TXT, MD or AIMD")
        return value

    @field_validator("content")
    @classmethod
    def bounded_text(cls, value):
        if (
            not value.strip()
            or "\x00" in value
            or len(value.encode("utf-8")) > 1024 * 1024
        ):
            raise ValueError("Supply non-empty UTF-8 text up to 1 MiB")
        return value


class DirectMeetingUpload(MeetingUpload):
    expected_revision: int | None = Field(default=None, ge=1)


# Base64 with the MCP envelope must fit the 2 MiB external request boundary.
MAX_ATTACHMENT_BYTES = 1024 * 1024
ATTACHMENT_SCOPES = (SCOPE, DIRECT_SCOPE, "collaboration:read", "collaboration:write")


class MeetingAttachment(Strict):
    meeting_id: UUID
    request_id: UUID
    expected_revision: int = Field(ge=1)
    filename: str = Field(min_length=1, max_length=255)
    content_base64: str = Field(min_length=4, max_length=4 * ((MAX_ATTACHMENT_BYTES + 2) // 3))
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    audience: Literal["invited", "meeting", "selected"] = "invited"
    recipients: list[UUID] = Field(default_factory=list, max_length=100)

    @field_validator("filename")
    @classmethod
    def filename_only(cls, value):
        from app.services.knowledge import safe_download_filename

        name = safe_download_filename(value)
        if (
            not value.strip() or name in {".", ".."} or len(name.encode("utf-8")) > 255
            or any(c in "/\\" or ord(c) < 32 or ord(c) == 127 for c in value + name)
        ):
            raise ValueError("Supply a filename without a path")
        return name


TOOLS = {
    "upload_meeting_attachment": (
        "Attach one unchanged file (up to 1 MiB) with standard Base64, lowercase SHA-256, a stable request_id "
        "and the meeting revision from get_meeting. Defaults to invited participants. Only use audience=meeting "
        "or selected with explicit instructions. Only selected takes recipient account IDs. For transcripts "
        "or minutes use upload_meeting_material instead.",
        MeetingAttachment,
        False,
    ),
    "upload_meeting_material": (
        "Validate and save one file atomically in the explicitly authorized project. "
        "Use a stable request_key. To replace existing minutes, supply the meeting's expected_revision. "
        "Markdown minutes become AIMD with literal examples. A different original transcript cannot be overwritten.",
        DirectMeetingUpload,
        False,
    ),
    "preview_meeting_upload": (
        "Preview one UTF-8 file for an existing meeting ID from its Platform link. "
        "SRT/VTT/TXT imports an original transcript. MD/AIMD saves an AIMD minutes revision. "
        "Supply the actual file text and a stable request_key. Never send a URL or change the audience. "
        "Follow the authorization instructions in the returned preview.",
        MeetingUpload,
        False,
    ),
    "save_validated_meeting_upload": (
        "Save the exact validated meeting file under an explicit direct-upload grant for this project. "
        "Use the id and digest from preview_meeting_upload. Repeat the same call safely.",
        SaveValidatedMeetingUpload,
        False,
    ),
}


def available_tools(access, *, can_attach=False):
    if SCOPE not in access.grant.scopes or (
        access.grant.project_coverage and not access.project
    ):
        return []
    names = ["preview_meeting_upload", "operation_status", "execute_operation"]
    if (
        DIRECT_SCOPE in access.grant.scopes
        and access.grant.project_id
        and access.project
    ):
        names.extend(["upload_meeting_material", "save_validated_meeting_upload"])
        if can_attach and attachment_allowed(access):
            names.append("upload_meeting_attachment")
    return names


def attachment_allowed(access):
    return (
        access.project is not None
        and not access.grant.project_coverage
        and access.grant.project_id == access.project.id
        and set(ATTACHMENT_SCOPES) <= set(access.grant.scopes)
    )


async def upload_attachment(db, access, args: MeetingAttachment):
    from app.routers.meeting_assets import add_asset_impl

    for required in ATTACHMENT_SCOPES:
        boundary.scope(access, required)
    if not attachment_allowed(access):
        boundary.fail("single_project_required", 403)
    try:
        data = base64.b64decode(args.content_base64, validate=True)
    except (ValueError, binascii.Error):
        boundary.fail("invalid_attachment_base64", 422)
    if not data or len(data) > MAX_ATTACHMENT_BYTES:
        boundary.fail("invalid_attachment_size", 413)
    if hashlib.sha256(data).hexdigest() != args.sha256:
        boundary.fail("attachment_checksum_mismatch", 422)
    try:
        with io.BytesIO(data) as body:
            asset = await add_asset_impl(
                args.meeting_id, access.user, db, UploadFile(file=body, filename=args.filename),
                args.request_id, "file", args.expected_revision, args.audience, args.recipients,
                uploaded_keys=db.info.setdefault("external_uploaded_keys", []),
                project_id=access.project.id,
            )
    except HTTPException as error:
        codes = {
            403: "meeting_attachment_forbidden",
            404: "meeting_unavailable",
            409: "meeting_attachment_conflict_recheck_meeting_and_request",
            413: "invalid_attachment_size",
            415: "invalid_attachment_format",
            422: "invalid_attachment_audience",
        }
        boundary.fail(codes.get(error.status_code, "meeting_attachment_failed"), error.status_code)
    return {"saved": True, "asset": asset, "sha256": args.sha256, "project_id": access.project.id}


async def target(db, access, identity, transcript, *, initialize=False):
    boundary.scope(access, SCOPE)
    try:
        if access.project:
            pid = await db.scalar(
                select(ResearchLogEntry.project_id).where(
                    ResearchLogEntry.id == identity
                )
            )
            if pid != access.project.id:
                boundary.fail("meeting_unavailable", 404)
            if transcript:
                await sources(
                    db, access.user, identity, write=True, initialize=initialize
                )
            entry, meeting, _ = await meetings.context(
                db, access.user, identity, "edit", lock=True
            )
            return entry, meeting
        room = await db.scalar(
            select(MeetingSpace.id).where(
                MeetingSpace.id == identity,
                MeetingSpace.lab_id == access.grant.organization_id,
                MeetingSpace.project_meeting_id.is_(None),
            )
        )
        if access.grant.project_coverage or room is None:
            boundary.fail("meeting_unavailable", 404)
        return await sources(db, access.user, identity, write=True), None
    except HTTPException as error:
        if error.status_code in (403, 404):
            boundary.fail("meeting_unavailable", 404)
        raise


async def prepare_original(db, identity, filename, content, *, save):
    try:
        return await import_original(
            db, identity, filename, content.encode("utf-8"), save=save
        )
    except HTTPException as error:
        if error.status_code == 422:
            raise HTTPException(
                422, {"code": "invalid_transcript", "reason": error.detail}
            ) from None
        if error.status_code == 409:
            boundary.fail("original_transcript_exists", 409)
        raise


async def preview(db, access, args):
    from app.services.external_research import new_operation

    suffix = PurePath(args.filename).suffix.lower()
    transcript = suffix not in (".md", ".aimd")
    entry, meeting = await target(db, access, args.meeting_id, transcript)
    metadata = {}
    if transcript:
        metadata = await prepare_original(
            db, args.meeting_id, args.filename, args.content, save=False
        )
        metadata.pop("revision")
    elif len(args.content) > 200000:
        boundary.fail("minutes_too_long", 422)
    else:
        body = stored_body(args.content, suffix[1:])
        metadata = {"body_format": "aimd", "protected_examples": body != args.content}
    if access.project:
        lab = await db.get(Lab, access.project.lab_id)
        url = (
            project_browser_path(lab.uid, access.project.uid)
            + f"/meetings?meeting={args.meeting_id}"
        )
    else:
        url = f"/my-work?room={args.meeting_id}"
    view = await new_operation(
        db,
        access,
        key=args.request_key,
        kind="meeting_upload",
        payload=args.model_dump(mode="json"),
        summary=dict(
            meeting_id=str(args.meeting_id),
            title=entry.title,
            meeting_url=url,
            filename=args.filename,
            material="transcript" if transcript else "minutes",
            audience="participants"
            if transcript or not meeting
            else meeting.visibility,
            expected_version=entry.revision,
            replaces_minutes=bool(not transcript and entry.body and entry.body.strip()),
            **metadata,
        ),
    )

    if (
        view["state"] == "pending"
        and DIRECT_SCOPE in access.grant.scopes
        and access.grant.project_id
    ):
        view["instruction"] = (
            "This project connection permits direct saving. Call save_validated_meeting_upload with this id and digest."
        )
    return view


async def upload_direct(db, access, args):
    boundary.scope(access, DIRECT_SCOPE)
    if not access.project or access.grant.project_id != access.project.id:
        boundary.fail("single_project_required", 403)
    material = MeetingUpload.model_validate(
        args.model_dump(exclude={"expected_revision"})
    )
    view = await preview(db, access, material)
    version = view["summary"]["expected_version"]
    if args.expected_revision is not None and args.expected_revision != version:
        boundary.fail("meeting_changed_preview_again", 409)
    if (
        view["state"] != "succeeded"
        and args.expected_revision is None
        and view["summary"]["material"] == "minutes"
        and view["summary"].get("replaces_minutes", True)
    ):
        raise HTTPException(
            409,
            {"code": "existing_minutes_require_revision", "current_revision": version},
        )
    return await boundary.operation_request(
        db, access, UUID(view["id"]), execute=True, direct_digest=view["digest"]
    )


async def authorized_target(db, access, op, *, initialize=False):
    return await target(
        db,
        access,
        UUID(op.summary["meeting_id"]),
        op.summary["material"] == "transcript",
        initialize=initialize,
    )


async def execute(db, access, op, *, direct_digest=None):
    direct = direct_digest is not None
    if direct:
        boundary.scope(access, DIRECT_SCOPE)
        if not access.project or access.grant.project_id != access.project.id:
            boundary.fail("single_project_required", 403)
        if direct_digest != op.digest:
            boundary.fail("operation_digest_mismatch", 409)
    allowed_states = {"pending", "approved"} if direct else {"approved"}
    if op.state != "succeeded" and (
        op.state not in allowed_states or op.expires_at <= boundary.now()
    ):
        boundary.fail("operation_not_approved_or_expired", 409)
    entry, meeting = await authorized_target(
        db, access, op, initialize=op.state != "succeeded"
    )
    if op.state == "succeeded":
        return boundary.operation_view(op)
    if entry.revision != op.summary["expected_version"]:
        boundary.fail("meeting_changed_preview_again", 409)
    args = MeetingUpload.model_validate(op.payload)
    if op.summary["material"] == "transcript":
        receipt = await prepare_original(
            db, entry.id, args.filename, args.content, save=True
        )
    else:
        fmt = PurePath(args.filename).suffix[1:].lower()
        entry.body = stored_body(args.content, fmt)
        entry.revision += 1
        if meeting:
            doc = await db.get(ResearchDocument, entry.id)
            doc.format_version = "aimd.v1"
            entry.updated_at = datetime.now(UTC)
            await meetings.revision(
                db, access.user, entry, meeting, "Meeting minutes uploaded"
            )
        else:
            entry.body_format = "aimd"
            entry.digest = op.digest
            add_minutes_edition(db, entry)
        receipt = {"revision": entry.revision, "body_format": "aimd"}
    op.result = {
        "meeting_id": str(entry.id),
        "filename": args.filename,
        "links": [op.summary["meeting_url"]],
        **receipt,
    }
    op.state, op.payload = "succeeded", {}
    boundary.audit(
        db,
        access.user.id,
        "operation.executed",
        access.grant.id,
        operation_id=str(op.id),
        kind=op.kind,
        authorization="project_direct_grant" if direct else "user_confirmation",
    )
    return boundary.operation_view(op)
