"""User-authorized scheduling. OAuth completion alone never creates a calendar event."""

import base64
import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.display_names import member_name
from app.config import config
from app.database import DBSession
from app.models.feishu_meeting import FeishuConnection, FeishuEvent
from app.models.meeting_workspace import MeetingSpace
from app.routers import meetings
from app.routers.depends import CurrentUser, guest_endpoint
from app.services import feishu_meeting as fs
from app.services.meeting_workspace import sources, unavailable
from app.services.meetings import lock_meeting_key

router = APIRouter(prefix="/meeting-integrations/feishu", tags=["meetings"])


class Finish(BaseModel):
    state: str = Field(min_length=30, max_length=256)
    code: str = Field(min_length=1, max_length=1024)


def verifier(state):
    digest = hmac.digest(
        config.FEISHU_MEETING_APP_SECRET.encode(), ("pkce/" + state).encode(), "sha256"
    )
    return base64.urlsafe_b64encode(digest).decode().rstrip("=")


@router.get("/organizations/{lab_id}")
async def account(lab_id: UUID, user: CurrentUser, db: DBSession):
    row = await fs.connection(db, user, lab_id)
    return {
        "enabled": await fs.enabled(db, lab_id),
        "connected": bool(row and row.token_ciphertext),
        "name": row.account_name if row and row.token_ciphertext else None,
    }


@router.post("/organizations/{lab_id}/connect")
async def connect(lab_id: UUID, user: CurrentUser, db: DBSession):
    row = await fs.connection(db, user, lab_id, lock=True)
    if not await fs.enabled(db, lab_id):
        raise unavailable()
    from app.services.organization_ai import cipher_key

    cipher_key()
    if not row:
        row = FeishuConnection(lab_id=lab_id, user_id=user.id)
        db.add(row)
    state = secrets.token_urlsafe(32)
    row.state_hash = fs.state_hash(state)
    row.state_until = datetime.now(UTC) + timedelta(minutes=5)
    await db.commit()
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier(state).encode()).digest())
        .decode()
        .rstrip("=")
    )
    return {
        "url": fs.auth_url(state)
        + "&code_challenge_method=S256&code_challenge="
        + challenge,
        "state": state,
    }


@router.post("/organizations/{lab_id}/finish")
async def finish(lab_id: UUID, data: Finish, user: CurrentUser, db: DBSession):
    row = await fs.connection(db, user, lab_id, lock=True)
    if (
        not await fs.enabled(db, lab_id)
        or not row
        or not row.state_hash
        or not row.state_until
        or (
            row.state_until <= datetime.now(UTC)
            or not hmac.compare_digest(row.state_hash, fs.state_hash(data.state))
        )
    ):
        raise HTTPException(400, "Authorization expired")
    row.state_hash = row.state_until = None
    try:
        token = await fs.token_request(
            "authorization_code",
            code=data.code,
            code_verifier=verifier(data.state),
            redirect_uri=config.FEISHU_MEETING_REDIRECT_URI,
        )
        profile = await fs.request(
            "GET", fs.API + "/authen/v1/user_info", bearer=token["access_token"]
        )
        if not profile.get("open_id"):
            raise fs.ProviderError("reconnect")
        fs.store_tokens(row, token)
        row.subject, row.tenant = profile["open_id"], profile.get("tenant_key")
        row.account_name = profile.get("name") or profile["open_id"]
    except (fs.ProviderError, KeyError) as exc:
        await db.commit()
        raise HTTPException(409, "Could not connect the Feishu account") from exc
    await db.commit()
    return {"connected": True, "name": row.account_name}


@router.post("/organizations/{lab_id}/disconnect")
async def disconnect(lab_id: UUID, user: CurrentUser, db: DBSession):
    row = await fs.connection(db, user, lab_id, lock=True)
    if row:
        row.token_ciphertext = row.state_hash = row.state_until = None
        row.account_name = row.subject = row.tenant = None
    await db.commit()
    return {"connected": False}


async def reservation(db, user, identity, *, manage=False):
    # Both kinds must pass their original source/participant access rules. A shared edition never qualifies.
    await sources(db, user, identity, write=manage, initialize=False)
    space = await db.get(MeetingSpace, identity)
    if space and not space.project_meeting_id:
        booking, title, start, status, lab, owner = (
            space.booking,
            space.title,
            space.occurred_at,
            space.booking_status,
            space.lab_id,
            space.owner_id,
        )
    else:
        entry, meeting, project = await meetings.context(
            db, user, identity, "manage" if manage else "read", lock=manage
        )
        booking, title, start, status, lab, owner = (
            meeting.booking,
            entry.title,
            meeting.scheduled_at,
            meeting.status,
            project.lab_id,
            entry.created_by_user_id,
        )
    if not booking or booking["mode"] != "feishu":
        raise unavailable()
    return fs.desired(title, start, booking["ends_at"]), status, lab, owner


def snapshot(row, content, status):
    if not row:
        return {
            "state": "cancelled" if status == "cancelled" else "pending",
            "join_url": None,
            "checked_at": None,
        }
    state = row.state
    if status == "cancelled" and state != "cancelled":
        state = "pending_cancel"
    elif (
        status != "cancelled"
        and state in ("synced", "link_pending")
        and row.fingerprint != fs.fingerprint(content)
    ):
        state = "pending"
    return {
        "state": state,
        "join_url": row.join_url
        if status != "cancelled" and state in ("synced", "link_pending")
        else None,
        "checked_at": row.checked_at,
    }


@router.get("/meetings/{identity}")
@guest_endpoint
async def receipt(identity: UUID, user: CurrentUser, db: DBSession):
    content, status, _, _ = await reservation(db, user, identity)
    return snapshot(await db.get(FeishuEvent, identity), content, status)


async def sync_saved_booking(identity, booking, user, db):
    """The local transaction is durable before initiating any external write."""
    if not booking or booking.mode != "feishu":
        return
    try:
        content, status, _, owner = await reservation(db, user, identity)
        row = await db.get(FeishuEvent, identity)
        if owner != user.id or not row or row.state == "cancelled":
            return
        # Saving notes must not overwrite calendar changes discovered during refresh.
        if status != "cancelled" and row.fingerprint == fs.fingerprint(content):
            return
        await sync(identity, "sync", user, db)
    except HTTPException:
        # Local permissions or a disconnected account can change after the first commit.
        # The organizer can still read the booking and retry from its receipt.
        await db.rollback()


@router.post("/meetings/{identity}/{action}")
async def sync(
    identity: UUID, action: Literal["sync", "refresh"], user: CurrentUser, db: DBSession
):
    await lock_meeting_key(db, identity, "feishu-sync")
    content, status, lab, owner = await reservation(db, user, identity, manage=True)
    if user.id != owner or not await fs.enabled(db, lab):
        raise unavailable()
    row = await db.get(FeishuEvent, identity, populate_existing=True)
    conn = await fs.connection(db, user, lab, lock=True)
    observed = None
    try:
        if row and row.state == "cancelled":
            return snapshot(row, content, status)
        if not row and (status == "cancelled" or action == "refresh"):
            return snapshot(None, content, status)
        if row and not row.calendar and (status == "cancelled" or action == "refresh"):
            if status == "cancelled":
                row.state = "cancelled"
                await db.commit()
            return snapshot(row, content, status)
        token = await fs.access_token(db, conn)
        if row and row.subject != conn.subject:
            raise fs.ProviderError("original_account")
        if not row:
            raise fs.ProviderError("unconfirmed")
        if not row.calendar:
            primary = await fs.request(
                "POST",
                fs.API + "/calendar/v4/calendars/primary",
                bearer=token,
                json_body={},
            )
            row.calendar = primary["calendars"][0]["calendar"]["calendar_id"]
            row.creation = content
            # Persist the exact account, calendar, payload and retry key BEFORE sending a remote mutation.
            await db.commit()
            return await sync(identity, action, user, db)
        if not row.event:
            if action == "refresh":
                await db.commit()
                return snapshot(row, content, status)
            # The key is stable across timeouts and process crashes; recover the same event before cancelling.
            result = await fs.request(
                "POST",
                fs.event_url(row),
                bearer=token,
                params={"idempotency_key": str(identity)},
                json_body={
                    **row.creation,
                    "vchat": {"vc_type": "vc"},
                    "visibility": "private",
                },
            )
            event = result["event"]
            row.event = event["event_id"]
            row.fingerprint = fs.fingerprint(row.creation)
            fs.apply_remote(row, event, row.creation)
            if status != "cancelled" and row.creation != content:
                result = await fs.request(
                    "PATCH", fs.event_url(row), bearer=token, json_body=content
                )
                fs.apply_remote(row, result["event"], content)
                row.fingerprint = fs.fingerprint(content)
        elif action == "refresh":
            result = await fs.request("GET", fs.event_url(row), bearer=token)
            fs.apply_remote(row, result["event"], content)
            if row.state == "external_change":
                event = result["event"]
                observed = {
                    "title": event.get("summary"),
                    "start": (event.get("start_time") or {}).get("timestamp"),
                    "end": (event.get("end_time") or {}).get("timestamp"),
                }
            if row.state in ("synced", "link_pending"):
                row.fingerprint = fs.fingerprint(content)
        elif status != "cancelled" and (
            row.fingerprint != fs.fingerprint(content) or row.state == "external_change"
        ):
            result = await fs.request(
                "PATCH", fs.event_url(row), bearer=token, json_body=content
            )
            fs.apply_remote(row, result["event"], content)
            row.fingerprint = fs.fingerprint(content)
        elif status != "cancelled":
            result = await fs.request("GET", fs.event_url(row), bearer=token)
            fs.apply_remote(row, result["event"], content)
        if status == "cancelled" and action == "sync" and row.state != "cancelled":
            await fs.request("DELETE", fs.event_url(row), bearer=token)
            row.state, row.join_url, row.checked_at = (
                "cancelled",
                None,
                datetime.now(UTC),
            )
        await db.commit()
        return {**snapshot(row, content, status), "observed": observed}
    except (fs.ProviderError, KeyError, IndexError, TypeError) as exc:
        kind = exc.kind if isinstance(exc, fs.ProviderError) else "provider_error"
        if row and row.event and kind == "event_deleted":
            row.state, row.join_url, row.checked_at = (
                "cancelled",
                None,
                datetime.now(UTC),
            )
            await db.commit()
            return snapshot(row, content, status)
        if row and kind != "original_account":
            row.state = kind
        # Preserve rotated tokens and external identities for safe retries.
        await db.commit()
        return {
            "state": kind,
            "join_url": None,
            "checked_at": row.checked_at if row else None,
        }


class Invite(BaseModel):
    users: list[UUID] = Field(min_length=1, max_length=100)


async def invite_candidates(db, user, identity, lab, conn):
    from sqlalchemy import select

    from app.models.meeting_workspace import MeetingSpacePerson
    from app.models.user import User
    from app.services.meeting_workspace import member
    from app.services.meetings import attending_account

    if not conn or not conn.tenant:
        return []
    # Use the selected accounts only. Never infer a Feishu identity from a name or email.
    space = await db.get(MeetingSpace, identity)
    attending = (
        FeishuConnection.user_id.in_(
            select(MeetingSpacePerson.user_id).where(
                MeetingSpacePerson.meeting_id == identity
            )
        )
        if space and not space.project_meeting_id
        else attending_account(identity, FeishuConnection.user_id)
    )
    result = await db.execute(
        select(FeishuConnection, member_name(lab), User.username)
        .join(User, User.id == FeishuConnection.user_id)
        .where(
            FeishuConnection.lab_id == lab,
            FeishuConnection.tenant == conn.tenant,
            FeishuConnection.token_ciphertext.is_not(None),
            FeishuConnection.user_id != user.id,
            member(lab, FeishuConnection.user_id),
            attending,
        )
    )
    return [(c.user_id, name or username, c.subject) for c, name, username in result]


@router.get("/meetings/{identity}/invitees")
async def invitees(identity: UUID, user: CurrentUser, db: DBSession):
    _, _, lab, _ = await reservation(db, user, identity, manage=True)
    conn = await fs.connection(db, user, lab)
    return [
        {"id": uid, "name": name}
        for uid, name, _ in await invite_candidates(db, user, identity, lab, conn)
    ]


@router.post("/meetings/{identity}/invitations/send")
async def invite(identity: UUID, data: Invite, user: CurrentUser, db: DBSession):
    await lock_meeting_key(db, identity, "feishu-sync")
    _, status, lab, _ = await reservation(db, user, identity, manage=True)
    conn = await fs.connection(db, user, lab, lock=True)
    row = await db.get(FeishuEvent, identity)
    if (
        not row
        or not row.event
        or not await fs.enabled(db, lab)
        or status != "planned"
        or row.state == "cancelled"
    ):
        raise HTTPException(409, "No active Feishu meeting")
    if not conn or row.subject != conn.subject:
        raise HTTPException(409, "Reconnect the original Feishu account")
    ids = set(data.users)
    choices = {
        uid: sub
        for uid, _, sub in await invite_candidates(db, user, identity, lab, conn)
    }
    if not ids.issubset(choices):
        raise HTTPException(422, "Choose connected attendees in this organization")
    try:
        token = await fs.access_token(db, conn)
        await fs.request(
            "POST",
            fs.event_url(row) + "/attendees",
            bearer=token,
            params={"user_id_type": "open_id"},
            json_body={
                "attendees": [
                    {"type": "user", "user_id": choices[uid]} for uid in sorted(ids)
                ],
                "need_notification": True,
            },
        )
    except fs.ProviderError as exc:
        await db.commit()
        raise HTTPException(
            409, "Invitation not confirmed. Check the Feishu calendar."
        ) from exc
    await db.commit()
    return {"sent": len(ids)}
