"""Feishu calendar over user OAuth. No minutes, project data or private notes leave Platform."""

import hashlib
import json
import time
from datetime import UTC, datetime
from urllib.parse import quote, urlencode, urlsplit

import httpx
from fastapi import HTTPException
from sqlalchemy import select

from app.config import config
from app.models.feishu_meeting import FeishuConnection, FeishuEvent
from app.models.lab import Lab
from app.services.meeting_workspace import member, unavailable
from app.services.meetings import lock_meeting_key
from app.services.organization_ai import decrypt_key, encrypt_key

AUTH = "https://accounts.feishu.cn"
API = "https://open.feishu.cn/open-apis"
SCOPES = "offline_access calendar:calendar"
TOKEN_URL = AUTH + "/oauth/v3/token"


class ProviderError(Exception):
    def __init__(self, kind="provider_error"):
        self.kind = kind


def provider_client():
    return httpx.AsyncClient(timeout=12, follow_redirects=False)


async def request(method, url, *, bearer=None, form=None, json_body=None, params=None):
    """Never include remote response bodies, credentials or arbitrary URLs in errors."""
    try:
        async with provider_client() as http:
            res = await http.request(
                method,
                url,
                params=params,
                data=form,
                json=json_body,
                headers={"Authorization": f"Bearer {bearer}"} if bearer else {},
            )
            if res.status_code == 204 and method == "DELETE":
                return {}
            if res.status_code == 429:
                raise ProviderError("rate_limited")
            if res.is_redirect:
                raise ProviderError()
            data = res.json()
        if not isinstance(data, dict):
            raise ProviderError()
        if (
            res.status_code == 401
            or data.get("error") == "invalid_grant"
            or data.get("code") in (99991677, 99991668, 20037)
        ):
            raise ProviderError("reconnect")
        if data.get("code") == 193003:
            raise ProviderError("event_deleted")
        if res.status_code == 403 or data.get("code") == 99991672:
            raise ProviderError("permission")
        if res.is_error or data.get("code", 0) or data.get("error"):
            raise ProviderError()
        return data.get("data", data)
    except (httpx.HTTPError, ValueError) as exc:
        raise ProviderError("unconfirmed") from exc


async def enabled(db, lab_id):
    uid = await db.scalar(select(Lab.uid).where(Lab.id == lab_id))
    if not configured(uid):
        return False
    from app.services.organization_modules import module_enabled

    return await module_enabled(db, lab_id, "feishu")


def configured(uid):
    allowed = {x.strip() for x in config.FEISHU_MEETING_ORGANIZATIONS.split(",")}
    uri = urlsplit(config.FEISHU_MEETING_REDIRECT_URI)
    return bool(
        uid
        and (uid in allowed or "*" in allowed)
        and config.FEISHU_MEETING_APP_ID
        and config.FEISHU_MEETING_APP_SECRET
        and uri.scheme == "https"
        and uri.netloc
        and not uri.query
        and not uri.fragment
    )


async def connection(db, user, lab_id, *, lock=False):
    if not await db.scalar(select(member(lab_id, user.id))):
        raise unavailable()
    if lock:
        await lock_meeting_key(db, f"{lab_id}/{user.id}", "feishu-account")
    return await db.get(FeishuConnection, (lab_id, user.id), populate_existing=lock)


def binding(row):
    return f"meeting-feishu:{config.FEISHU_MEETING_APP_ID}:{row.lab_id}:{row.user_id}".encode()


def store_tokens(row, result):
    if not result.get("access_token") or not result.get("refresh_token"):
        raise ProviderError("reconnect")
    row.token_ciphertext = encrypt_key(
        json.dumps(
            {
                "access": result["access_token"],
                "refresh": result["refresh_token"],
                "expires": time.time() + int(result.get("expires_in", 0)),
            }
        ),
        binding(row),
    )


async def token_request(grant, **fields):
    return await request(
        "POST",
        TOKEN_URL,
        form=dict(
            grant_type=grant,
            client_id=config.FEISHU_MEETING_APP_ID,
            client_secret=config.FEISHU_MEETING_APP_SECRET,
            **fields,
        ),
    )


async def access_token(db, row):
    if not row or not row.token_ciphertext:
        raise ProviderError("reconnect")
    value = decrypt_key(row.token_ciphertext, binding(row))
    if not value:
        raise ProviderError("reconnect")
    saved = json.loads(value)
    if saved["expires"] > time.time() + 90:
        return saved["access"]
    result = await token_request("refresh_token", refresh_token=saved["refresh"])
    store_tokens(row, result)
    await db.flush()
    return result["access_token"]


def auth_url(state):
    return (
        AUTH
        + "/open-apis/authen/v1/authorize?"
        + urlencode(
            {
                "client_id": config.FEISHU_MEETING_APP_ID,
                "response_type": "code",
                "scope": SCOPES,
                "redirect_uri": config.FEISHU_MEETING_REDIRECT_URI,
                "state": state,
            }
        )
    )


def state_hash(value):
    return hashlib.sha256(value.encode()).hexdigest()


def event_url(row):
    base = f"{API}/calendar/v4/calendars/{quote(row.calendar, safe='')}/events"
    return f"{base}/{quote(row.event, safe='')}" if row.event else base


def desired(title, start, end):
    return {
        "summary": title,
        "start_time": {"timestamp": str(int(start.timestamp()))},
        "end_time": {"timestamp": str(int(datetime.fromisoformat(end).timestamp()))},
    }


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def apply_remote(row, event, expected):
    row.checked_at = datetime.now(UTC)
    if event.get("status") == "cancelled":
        row.state, row.join_url = "cancelled", None
        return
    link = (event.get("vchat") or {}).get("meeting_url", "")
    row.join_url = (
        link if isinstance(link, str) and link.startswith("https://") else None
    )
    shape = {
        "summary": event.get("summary"),
        "start_time": {"timestamp": (event.get("start_time") or {}).get("timestamp")},
        "end_time": {"timestamp": (event.get("end_time") or {}).get("timestamp")},
    }
    row.state = (
        "external_change"
        if shape != expected
        else ("synced" if row.join_url else "link_pending")
    )


async def validate_choice(
    db, identity, lab_id, user, previous, booking, old_status, new_status
):
    old = (previous or {}).get("mode") == "feishu"
    new = booking is not None and booking.mode == "feishu"
    if old and (
        booking is not None
        and not new
        or old_status == "cancelled"
        and new_status != "cancelled"
    ):
        raise HTTPException(
            409,
            "Create a new booking to change the connected service or reopen a cancelled meeting",
        )
    if new and not old:
        row = await connection(db, user, lab_id)
        if not await enabled(db, lab_id) or not row or not row.token_ciphertext:
            raise HTTPException(
                409, "Connect your Feishu account before confirming the booking"
            )
        db.add(
            FeishuEvent(
                meeting_id=identity, subject=row.subject, calendar="", state="pending"
            )
        )
