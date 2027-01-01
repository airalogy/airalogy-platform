"""Deterministic delegation boundary shared by HTTP and MCP transports.

Lock order: user call gate -> shared Lab policy -> grant -> operation -> Protocol -> Record. The caller
commits once, together with the mutation result and its audit receipt.
"""

import hashlib
import json
import math
import secrets
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import aliased

from app.config import config
from app.models.external_access import (
    ExternalAccessPolicy,
    ExternalAudit,
    ExternalGrant,
    ExternalOperation,
)
from app.models.lab import Lab, LabRole, LabUser
from app.models.project import Project
from app.models.protocol import Protocol
from app.models.protocol_version import ProtocolVersion
from app.models.record import Record
from app.models.user import User
from app.routers.permission import check_user_permission as platform_permission
from app.services.account_security import get_auth_version
from app.services.browser_paths import project_browser_path
from app.services.record_imports import import_fields

DIRECT_PROJECT_DOCUMENT = "documents:create:direct"
DIRECT_PROJECT_DOCUMENT_UPDATE = "documents:update:direct"
DIRECT_DOCUMENT_SCOPES = {DIRECT_PROJECT_DOCUMENT, DIRECT_PROJECT_DOCUMENT_UPDATE}
DIRECT_NEW_PROTOCOL = "protocols:create:direct"
PROTOCOL_AUTHOR_SCOPES = {"protocols:read", "protocols:source", "protocols:candidate", "protocols:publish"}

SCOPES = {
    *DIRECT_DOCUMENT_SCOPES,
    DIRECT_NEW_PROTOCOL,
    "projects:find",
    "projects:create",
    "cash:read",
    "cash:create",
    "contracts:read",
    "contracts:create",
    "cash:link",
    "meetings:upload",
    "meetings:upload:direct",
    "collaboration:read",
    "collaboration:write",
    "review:read",
    "transcripts:search",
    "writing:assist",
    "protocols:read",
    "records:read",
    "records:import",
    "records:revise",
    "records:export",
    "analysis:read",
    "analysis:write",
    "protocols:source",
    "protocols:candidate",
    "protocols:publish",
    "records:complex",
    "knowledge:read",
    "documents:read",
    "materials:read",
    "files:read",
}
MAX_CSV_BYTES = 1024 * 1024
OPERATION_TTL = timedelta(minutes=15)


def now():
    return datetime.now(UTC)


def fail(code, status=403):
    raise HTTPException(status_code=status, detail={"code": code})


async def check_user_permission(*args, **kwargs):
    try:
        return await platform_permission(*args, **kwargs)
    except HTTPException as error:
        if error.status_code in (400, 403):
            fail("external_access_forbidden")
        raise


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class ProjectCoverage(StrictModel):
    project_coverage: Literal["selected", "accessible"] | None = None
    selected_project_ids: list[UUID] | None = Field(
        default=None, min_length=1, max_length=10000
    )


class GrantInput(ProjectCoverage):
    organization_id: UUID | None = None
    project_id: UUID | None = None
    name: str = Field(min_length=1, max_length=100)
    scopes: list[str] = Field(min_length=1, max_length=32)
    expires_in_days: int = Field(default=7, ge=1, le=90)


class PolicyInput(StrictModel):
    enabled: bool
    blocked_fields: list[str] = Field(default_factory=list, max_length=500)
    expected_revision: int = Field(ge=0)


MEETING_TASK_SCOPES = {
    "meeting_materials": ("meetings:upload",),
    "project_meetings": ("collaboration:read", "collaboration:write", "meetings:upload"),
}


class ToolInput(StrictModel):
    q: str = Field(default="", max_length=200)
    date_from: date | None = None
    date_to: date | None = None
    time_zone: str = Field(default="UTC", max_length=64)
    number: int | None = Field(default=None, ge=1, le=2147483647)
    task: Literal["meeting_materials", "project_meetings"] | None = None
    protocol_id: UUID | None = None
    record_id: UUID | None = None
    expected_version: int | None = Field(default=None, ge=1)
    changes: dict | None = None
    reason: str | None = Field(default=None, max_length=2000)
    source_record_ids: list[UUID] | None = Field(default=None, max_length=20)
    csv: str | None = Field(default=None, max_length=MAX_CSV_BYTES)
    request_key: str | None = Field(
        default=None, min_length=8, max_length=100, pattern=r"^[A-Za-z0-9_-]+$"
    )
    operation_id: UUID | None = None
    offset: int = Field(default=0, ge=0, le=100000)


@dataclass
class Access:
    grant: ExternalGrant
    user: User
    project: Project | None
    policy: ExternalAccessPolicy


def audit(db, user_id, event, grant_id=None, **detail):
    # Never include payloads, credentials, or model-controlled exception text.
    db.add(
        ExternalAudit(
            user_id=user_id,
            event=event,
            grant_id=grant_id,
            detail=detail,
            created_at=now(),
        )
    )


async def expire_operations(db, grant_id=None, *, user_id=None):
    statement = update(ExternalOperation).where(
        ExternalOperation.expires_at <= now(),
        ExternalOperation.state.in_(["pending", "approved", "active"]),
    )
    if grant_id is not None:
        statement = statement.where(ExternalOperation.grant_id == grant_id)
    elif user_id is not None:
        statement = statement.where(
            ExternalOperation.grant_id.in_(
                select(ExternalGrant.id).where(ExternalGrant.user_id == user_id)
            )
        )
    else:
        raise ValueError("Expired confirmation cleanup requires an authorized owner")
    await db.execute(statement.values(state="expired", payload={}))


async def lab_member(db, lab_id, user_id, manager=False):
    member = await db.scalar(
        select(LabUser).where(LabUser.lab_id == lab_id, LabUser.user_id == user_id)
    )
    if not member or (manager and member.role not in (LabRole.OWNER, LabRole.MANAGER)):
        fail("external_access_forbidden")
    return member


async def policy_for(db, lab_id, lock=False, shared=False):
    query = select(ExternalAccessPolicy).where(ExternalAccessPolicy.lab_id == lab_id)
    if lock:
        query = query.with_for_update(read=shared)
    return await db.scalar(query)


async def lock_user_calls(db, user_id):
    # Serialize quotas/idempotency for one actor, without blocking another Lab member.
    key = int.from_bytes(
        hashlib.sha256(f"external-access:{user_id}".encode()).digest()[:8],
        "big",
        signed=True,
    )
    await db.execute(select(func.pg_advisory_xact_lock(key)))


async def change_policy(db, user, lab_id, params):
    await lab_member(db, lab_id, user.id, manager=True)
    await db.execute(
        insert(ExternalAccessPolicy)
        .values(lab_id=lab_id, enabled=False, blocked_fields=[], revision=0)
        .on_conflict_do_nothing()
    )
    policy = await policy_for(db, lab_id, lock=True)
    if policy.revision != params.expected_revision:
        fail("policy_changed", 409)
    fields = sorted(
        {value.strip().removeprefix("var.") for value in params.blocked_fields}
    )
    if any(not field or len(field) > 200 for field in fields):
        fail("invalid_field_name", 422)
    policy.enabled, policy.blocked_fields = params.enabled, fields
    policy.revision += 1
    audit(
        db,
        user.id,
        "policy.updated",
        lab_id=str(lab_id),
        revision=policy.revision,
        enabled=policy.enabled,
    )
    return {
        "enabled": policy.enabled,
        "blocked_fields": fields,
        "revision": policy.revision,
    }


async def create_grant(db, user, params):
    if not params.name.strip():
        fail("grant_name_required", 422)
    if not set(params.scopes) <= SCOPES:
        fail("invalid_scopes", 422)
    from app.services.external_project_ledger import (
        LEDGER_SCOPES,
        ORG_SCOPES,
        allows_ledger_scope,
        cash_role,
    )

    scopes = set(params.scopes)
    if "transcripts:search" in scopes and "collaboration:read" not in scopes:
        fail("transcript_search_requires_collaboration_read", 422)
    if DIRECT_DOCUMENT_SCOPES & scopes and (
        not params.project_id or params.project_coverage or "documents:read" not in scopes
    ):
        fail("direct_document_requires_single_project_and_document_read", 422)
    if DIRECT_NEW_PROTOCOL in scopes and (
        not params.project_id or params.project_coverage or not PROTOCOL_AUTHOR_SCOPES <= scopes
    ):
        fail("direct_protocol_requires_single_project_and_author_scopes", 422)
    if "meetings:upload:direct" in scopes and (
        not params.project_id or "meetings:upload" not in scopes
    ):
        fail("direct_upload_requires_single_project_and_upload_scope", 422)
    if bool(params.organization_id) == bool(params.project_id):
        fail("choose_one_grant_target", 422)
    multi = params.project_coverage is not None
    if (params.project_coverage == "selected") != (
        params.selected_project_ids is not None
    ) or (multi and not params.organization_id):
        fail("invalid_project_coverage", 422)
    registry = bool(params.organization_id) and not multi
    if (registry and not scopes <= (ORG_SCOPES | {"meetings:upload"})) or (
        not registry and scopes & ORG_SCOPES
    ):
        fail("invalid_scopes_for_target", 422)
    project = None
    lab_id = params.organization_id
    if params.project_id:
        project = await db.scalar(
            select(Project).where(
                Project.id == params.project_id, Project.deleted_at.is_(None)
            )
        )
        if not project:
            fail("project_not_found", 404)
        lab_id = project.lab_id
    await lock_user_calls(db, user.id)
    policy = await policy_for(db, lab_id, lock=True, shared=True)
    await lab_member(db, lab_id, user.id, manager=bool(registry and scopes & ORG_SCOPES))
    if not policy or not policy.enabled:
        fail("lab_external_access_disabled")
    if multi:
        checked = set()
        cash_allowed = False
        async for candidate in accessible_projects(
            db, user, lab_id, params.selected_project_ids
        ):
            checked.add(candidate.id)
            if scopes & LEDGER_SCOPES:
                role = await cash_role(db, user, candidate)
                allowed = all(
                    allows_ledger_scope(role, s) for s in scopes & LEDGER_SCOPES
                )
                if not allowed and params.project_coverage == "selected":
                    fail("cash_role_required")
                cash_allowed |= allowed
        if params.selected_project_ids and checked != set(params.selected_project_ids):
            fail("external_access_forbidden")
        if scopes & LEDGER_SCOPES and not cash_allowed:
            fail("cash_role_required")
    elif project:
        if DIRECT_DOCUMENT_SCOPES & scopes:
            from app.services.research_runtime import has_research_capability

            if not await has_research_capability(db, user=user, project=project, capability="log.write"):
                fail("project_document_write_forbidden")
        if DIRECT_NEW_PROTOCOL in scopes:
            await check_user_permission(db, project, user, "create_protocol")
        await check_user_permission(db, project, user, "read_project")
        if scopes & LEDGER_SCOPES:
            role = await cash_role(db, user, project)
            if not all(allows_ledger_scope(role, s) for s in scopes & LEDGER_SCOPES):
                fail("cash_role_required")
    else:
        from app.services.project_operations import organization

        await organization(db, user, lab_id, manage=bool(scopes & ORG_SCOPES))
    count = await db.scalar(
        select(func.count())
        .select_from(ExternalGrant)
        .where(
            ExternalGrant.user_id == user.id,
            ExternalGrant.revoked_at.is_(None),
            ExternalGrant.expires_at > now(),
        )
    )
    if count >= 50:
        fail("grant_limit", 429)
    token = "apl_" + secrets.token_urlsafe(36)
    grant = ExternalGrant(
        user_id=user.id,
        project_id=params.project_id,
        organization_id=params.organization_id,
        project_coverage=params.project_coverage,
        selected_project_ids=sorted(set(params.selected_project_ids))
        if params.selected_project_ids
        else None,
        name=params.name.strip(),
        scopes=sorted(set(params.scopes)),
        token_hash=hashlib.sha256(token.encode()).hexdigest(),
        token_prefix=token[:12],
        auth_version=await get_auth_version(db, user.id),
        created_at=now(),
        expires_at=now() + timedelta(days=params.expires_in_days),
    )
    db.add(grant)
    await db.flush()
    audit(
        db,
        user.id,
        "grant.created",
        grant.id,
        project_id=str(params.project_id) if project else None,
        organization_id=str(params.organization_id) if params.organization_id else None,
        scopes=grant.scopes,
        project_coverage=grant.project_coverage,
    )
    return {"grant": grant.as_dict(), "token": token}


async def authorize(db, token=None, *, grant_id=None, owner_id=None, audience=None):
    from app.services.external_project_ledger import ORG_SCOPES

    query = select(ExternalGrant)
    if token is not None:
        if not token.startswith("apl_") or len(token) > 100:
            fail("invalid_external_token", 401)
        query = query.where(
            ExternalGrant.token_hash == hashlib.sha256(token.encode()).hexdigest()
        )
    else:
        query = query.where(
            ExternalGrant.id == grant_id, ExternalGrant.user_id == owner_id
        )
    grant = await db.scalar(query)
    if not grant or (
        token is not None and grant.audience is not None and grant.audience != audience
    ):
        fail("invalid_external_token", 401)
    project = None
    lab_id = grant.organization_id
    if grant.project_id:
        project = await db.scalar(
            select(Project).where(
                Project.id == grant.project_id, Project.deleted_at.is_(None)
            )
        )
        if not project:
            fail("external_access_forbidden")
        lab_id = project.lab_id
    await lock_user_calls(db, grant.user_id)
    policy = await policy_for(db, lab_id, lock=True, shared=True)
    # Refresh after acquiring the policy lock; revocation may have occurred while waiting.
    grant = await db.scalar(
        query.with_for_update().execution_options(populate_existing=True)
    )
    if not grant or grant.revoked_at or grant.expires_at <= now():
        fail("expired_or_revoked_grant", 401)
    if not policy or not policy.enabled:
        fail("lab_external_access_disabled")
    user = await db.get(User, grant.user_id)
    if not user or user.project_guest or grant.auth_version != await get_auth_version(db, user.id):
        fail("invalid_external_token", 401)
    await lab_member(
        db,
        lab_id,
        user.id,
        manager=bool(ORG_SCOPES.intersection(grant.scopes)),
    )
    if project:
        await check_user_permission(db, project, user, "read_project")
    else:
        from app.routers.labs import require_configured_single_lab

        require_configured_single_lab(await db.get(Lab, lab_id))
    recent = await db.scalar(
        select(func.count())
        .select_from(ExternalAudit)
        .where(
            ExternalAudit.user_id == user.id,
            ExternalAudit.created_at > now() - timedelta(minutes=1),
            ExternalAudit.event.like("tool.%"),
        )
    )
    if recent >= 120:
        fail("external_rate_limit", 429)
    return Access(grant, user, project, policy)


async def accessible_projects(db, user, organization_id, selected_ids=None):
    query = select(Project).where(
        Project.lab_id == organization_id, Project.deleted_at.is_(None)
    )
    if selected_ids is not None:
        query = query.where(Project.id.in_(selected_ids))
    for project in await db.scalars(query.order_by(Project.name, Project.id)):
        try:
            await check_user_permission(db, project, user, "read_project")
        except HTTPException as exc:
            if exc.status_code not in (403, 404):
                raise
            continue
        yield project


async def select_project(db, access, project_id):
    grant = access.grant
    if not grant.project_coverage or (
        grant.project_coverage == "selected"
        and project_id not in grant.selected_project_ids
    ):
        fail("external_access_forbidden")
    async for project in accessible_projects(
        db, access.user, grant.organization_id, [project_id]
    ):
        return Access(grant, access.user, project, access.policy)
    fail("external_access_forbidden")


def scope(access, required):
    if required not in access.grant.scopes:
        raise HTTPException(
            403, {"code": "insufficient_scope", "missing_scopes": [required]}
        )


async def protocol_context(
    db, access, protocol_id, action="read_protocol", version=None
):
    if not protocol_id:
        fail("protocol_id_required", 422)
    protocol = await db.scalar(
        select(Protocol)
        .where(
            Protocol.id == protocol_id,
            Protocol.project_id == access.project.id,
            Protocol.deleted_at.is_(None),
        )
        .with_for_update()
    )
    if not protocol:
        fail("protocol_not_found", 404)
    await check_user_permission(
        db, access.project, access.user, action, protocol=protocol
    )
    pv = await db.scalar(
        select(ProtocolVersion).where(
            ProtocolVersion.protocol_id == protocol.id,
            ProtocolVersion.version == (version or protocol.latest_version),
        )
    )
    if not pv:
        fail("protocol_version_not_found", 404)
    return protocol, pv


def primitive_schema(schema):
    # Pydantic spells Optional[T] as anyOf(T, null); that is still a scalar.
    if isinstance(schema, dict) and isinstance(schema.get("anyOf"), list):
        variants = schema["anyOf"]
        if len(variants) == 2 and {"type": "null"} in variants:
            other = next((item for item in variants if item != {"type": "null"}), {})
            if isinstance(other, dict) and isinstance(other.get("type"), str):
                nullable = {**other, "type": [other["type"], "null"]}
                if "const" in nullable:
                    nullable["enum"] = [nullable.pop("const"), None]
                elif isinstance(nullable.get("enum"), list):
                    nullable["enum"] = [*nullable["enum"], None]
                return {
                    **nullable,
                    **{key: value for key, value in schema.items() if key != "anyOf"},
                }
    return schema


def scalar_field(schema):
    """Only ordinary scalar values may be disclosed through the variable listing."""
    if not isinstance(schema, dict):
        return False
    schema = primitive_schema(schema)
    text = json.dumps(schema).lower()
    if any(
        marker in text
        for marker in (
            '"$ref"',
            "airalogy_type",
            "airalogy_built_in_type",
            "contentmedia",
            '"object"',
            '"array"',
        )
    ):
        return False
    if schema.get("format") not in (
        None,
        "date",
        "date-time",
        "time",
        "duration",
        "uuid",
        "email",
    ):
        return False
    types = schema.get("type")
    return (
        types in ("string", "number", "integer", "boolean", "null")
        if isinstance(types, str)
        else (
            isinstance(types, list)
            and bool(types)
            and all(isinstance(item, str) for item in types)
            and set(types) <= {"string", "number", "integer", "boolean", "null"}
        )
    )


def structured_field(spec, depth=0):
    if depth > 4 or not isinstance(spec, dict):
        return False
    if scalar_field(spec):
        return True
    if any(
        key in spec
        for key in (
            "$ref",
            "airalogy_type",
            "airalogy_built_in_type",
            "contentMediaType",
        )
    ):
        return False
    if spec.get("type") == "array":
        return structured_field(spec.get("items"), depth + 1)
    if spec.get("type") == "object":
        props = spec.get("properties")
        return (
            isinstance(props, dict)
            and len(props) <= 100
            and all(structured_field(v, depth + 1) for v in props.values())
            and not spec.get("additionalProperties")
        )
    return False


def safe_field_value(access, value, spec, depth=0):
    if depth > 4:
        return None
    if scalar_field(spec):
        return safe_value(value)
    if "records:complex" not in access.grant.scopes:
        return None
    if spec.get("type") == "array" and isinstance(value, list) and len(value) <= 256:
        checked = [
            safe_field_value(access, item, spec["items"], depth + 1) for item in value
        ]
        return checked if checked == value else None
    if spec.get("type") == "object" and isinstance(value, dict) and len(value) <= 100:
        props = spec.get("properties", {})
        if set(value) - props.keys():
            return None
        checked = {
            k: safe_field_value(access, v, props[k], depth + 1)
            for k, v in value.items()
        }
        return checked if checked == value else None
    return None


def external_fields(access, version):
    return {
        key: primitive_schema(spec)
        for key, spec in version.json_schema.get("vars", {})
        .get("properties", {})
        .items()
        if not any(
            key == blocked or blocked.startswith(key + ".")
            for blocked in access.policy.blocked_fields
        )
        and (
            scalar_field(spec)
            or ("records:complex" in access.grant.scopes and structured_field(spec))
        )
    }


def safe_value(value):
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if (
        isinstance(value, str)
        and len(value) <= 20000
        and not any(
            marker in value.lower()
            for marker in (
                "http://",
                "https://",
                "airalogy.id.file.",
                "/attachments/",
                "/download/",
                "/airalogy_files/",
            )
        )
    ):
        return value
    return None


def record_view(access, version, record):
    from app.services.external_record_imports import execution_columns

    fields = external_fields(access, version)
    data = record.data or {}
    variables = data.get("var", {})
    execution = {"step": {}, "check": {}}
    for column in execution_columns(version, access.policy.blocked_fields):
        section, field_path = column.split(".", 1)
        key, attribute = field_path.rsplit(".", 1)
        stored = data.get(section)
        if not isinstance(stored, dict):
            continue
        state = stored.get(key)
        if not isinstance(state, dict) or attribute not in state:
            continue
        value = state[attribute]
        if attribute == "checked" and not isinstance(value, bool):
            continue
        if attribute == "annotation" and (
            not isinstance(value, str) or safe_value(value) is None
        ):
            continue
        execution[section].setdefault(key, {})[attribute] = value
    return {
        "id": str(record.id),
        "version": record.version,
        "protocol_version": record.protocol_version,
        **execution,
        "var": {
            key: value
            for key, value in variables.items()
            if key in fields and safe_field_value(access, value, fields[key]) == value
        },
        "withheld_fields": [
            key
            for key, value in variables.items()
            if key in fields and safe_field_value(access, value, fields[key]) != value
        ],
    }


def validation_errors(errors, fields):
    """Custom validators may echo secrets or inputs. Expose bounded locations/codes only."""
    allowed = {
        "required",
        "missing_required",
        "unknown_field",
        "duplicate_header",
        "duplicate_target",
        "blank_header",
        "row_width",
        "invalid_csv",
        "empty_file",
        "spreadsheet_error",
        "too_many_rows",
        "invalid_encoding",
        "invalid_type",
        "out_of_range",
        "invalid_value",
        "integer",
        "boolean",
        "number",
        "string",
        "pattern",
        "range",
        "validation",
    }
    result = []
    for error in errors[:100]:
        if not isinstance(error, dict):
            continue
        loc = error.get("loc", [])
        column = error.get("column") or (
            loc[0] if isinstance(loc, (list, tuple)) and loc else None
        )
        column = column.removeprefix("var.") if isinstance(column, str) else None
        item = {
            "column": column if column in fields else None,
            "code": error.get("code")
            if error.get("code") in allowed
            else "invalid_value",
            "message": "Check this value against the Protocol field type, required status and limits; do not guess a replacement.",
        }
        for key in ("row_number", "line_number"):
            value = error.get(key)
            if (
                isinstance(value, int)
                and not isinstance(value, bool)
                and 0 < value <= 1000000
            ):
                item[key] = value
        result.append(item)
    return result


def require_writable_schema(access, version):
    properties = version.json_schema.get("vars", {}).get("properties", {})
    if set(properties) != set(external_fields(access, version)):
        # No validation error, report or computed value may disclose a hidden field.
        fail("restricted_or_complex_protocol_use_platform", 422)


async def read_record(db, access, protocol, record_id):
    record = await db.scalar(
        select(Record)
        .where(Record.id == record_id, Record.protocol_id == protocol.id)
        .order_by(Record.version.desc())
        .limit(1)
    )
    if not record or record.deleted_at is not None:
        fail("record_not_found", 404)
    await check_user_permission(
        db, access.project, access.user, "read_record", protocol=protocol, record=record
    )
    return record


def operation_view(op):
    state = (
        "expired"
        if op.state in ("pending", "approved") and op.expires_at <= now()
        else op.state
    )
    return {
        "id": str(op.id),
        "kind": op.kind,
        "protocol_id": str(op.protocol_id) if op.protocol_id else None,
        "digest": op.digest,
        "state": state,
        "summary": op.summary,
        "result": op.result,
        "expires_at": op.expires_at.isoformat(),
    }


async def preview_operation(db, access, args, kind):
    scope(access, "records:import" if kind == "import" else "records:revise")
    if not args.request_key:
        fail("request_key_required", 422)
    protocol, version = await protocol_context(
        db, access, args.protocol_id, "create_record"
    )
    payload = args.model_dump(mode="json", exclude_none=True)
    fingerprint = digest({"kind": kind, "payload": payload})
    existing = await db.scalar(
        select(ExternalOperation).where(
            ExternalOperation.grant_id == access.grant.id,
            ExternalOperation.request_key == args.request_key,
        )
    )
    if existing:
        if (
            existing.project_id or access.grant.project_id
        ) != access.project.id or existing.digest != fingerprint:
            fail("idempotency_key_conflict", 409)
        if existing.policy_revision != access.policy.revision:
            fail("policy_changed_preview_again", 409)
        if kind == "revision":
            scope(access, "records:read")
            record = await read_record(db, access, protocol, args.record_id)
            if record.user_id != access.user.id:
                fail("record_revision_forbidden")
        return operation_view(existing)
    await expire_operations(db, access.grant.id)
    count = await db.scalar(
        select(func.count())
        .select_from(ExternalOperation)
        .where(
            ExternalOperation.grant_id == access.grant.id,
            ExternalOperation.state.in_(["pending", "approved"]),
        )
    )
    if count >= 10:
        fail("pending_operation_limit", 429)
    if kind == "import":
        from app.services.external_record_imports import (
            execution_columns,
            import_file_fields,
            import_records,
        )

        result = await import_records(db, access, protocol, version, args)
        if result.get("errors"):
            fields = set(external_fields(access, version)) | set(
                execution_columns(version, access.policy.blocked_fields)
            )
            if "files:read" in access.grant.scopes:
                fields.update(import_file_fields(access, version))
            return {
                "state": "invalid",
                "errors": validation_errors(result["errors"], fields),
                "created_records": 0,
            }
        summary = {
            "protocol_name": protocol.name,
            "protocol_version": version.version,
            "row_count": result["row_count"],
            "project_name": access.project.name,
        }
    else:
        scope(access, "records:read")
        record = await read_record(db, access, protocol, args.record_id)
        if record.user_id != access.user.id:
            fail("record_revision_forbidden")
        _, version = await protocol_context(
            db, access, protocol.id, "create_record", record.protocol_version
        )
        require_writable_schema(access, version)
        if args.expected_version != record.version:
            fail("record_changed", 409)
        if not args.reason or not args.reason.strip() or not args.changes:
            fail("revision_reason_and_changes_required", 422)
        if not set(args.changes) <= set(external_fields(access, version)):
            fail("unknown_or_restricted_field", 422)
        values = {**record.data.get("var", {}), **args.changes}
        if any(
            safe_value(value) != value
            for value in [*record.data.get("var", {}).values(), *args.changes.values()]
        ):
            fail("restricted_or_complex_record_use_platform", 422)
        await validate_revision(version, values)
        summary = {
            "project_name": access.project.name,
            "protocol_name": protocol.name,
            "record_id": str(record.id),
            "expected_version": record.version,
            "changes": {
                key: {"before": record.data.get("var", {}).get(key), "after": value}
                for key, value in args.changes.items()
            },
            "reason": args.reason,
        }
    op = ExternalOperation(
        project_id=access.project.id,
        grant_id=access.grant.id,
        request_key=args.request_key,
        kind=kind,
        protocol_id=protocol.id,
        protocol_version_id=version.id,
        policy_revision=access.policy.revision,
        digest=fingerprint,
        payload=payload,
        summary=summary,
        created_at=now(),
        expires_at=now() + OPERATION_TTL,
    )
    db.add(op)
    await db.flush()
    audit(
        db,
        access.user.id,
        "operation.previewed",
        access.grant.id,
        operation_id=str(op.id),
        digest=op.digest,
    )
    from app.services.external_research import confirmation_url

    return {
        **operation_view(op),
        "confirmation_url": await confirmation_url(db, access, op),
        "instruction": "The user must review and approve in Platform. Agent tokens cannot approve operations.",
    }


async def validate_revision(version, values):
    from app.libs.protocol_agent import prepare_protocol_package, protocol_exec

    await prepare_protocol_package(version)
    result = await protocol_exec("var_validate", version.package_name, values)
    if not result.get("success") or result.get("data", {}).get("errors"):
        raise HTTPException(
            422,
            detail={
                "code": "invalid_record",
                "errors": validation_errors(
                    result.get("data", {}).get("errors", []),
                    version.json_schema.get("vars", {}).get("properties", {}),
                ),
            },
        )


async def execute_operation(db, access, op):
    if op.kind == "meeting_upload":
        from app.services.external_meeting_uploads import execute

        return await execute(db, access, op)
    if op.kind not in ("import", "revision"):
        from app.services.external_research import execute_analysis

        return await execute_analysis(db, access, op)
    required = "records:import" if op.kind == "import" else "records:revise"
    scope(access, required)
    if op.state == "succeeded":
        return operation_view(op)
    if op.state != "approved" or op.expires_at <= now():
        fail("operation_not_approved_or_expired", 409)
    if access.policy.revision != op.policy_revision:
        fail("policy_changed_preview_again", 409)
    args = ToolInput.model_validate(op.payload)
    protocol, version = await protocol_context(
        db, access, op.protocol_id, "create_record"
    )
    if op.kind == "revision":
        scope(access, "records:read")
        record = await read_record(db, access, protocol, args.record_id)
        _, version = await protocol_context(
            db, access, protocol.id, "create_record", record.protocol_version
        )
    if version.id != op.protocol_version_id:
        fail("protocol_changed_preview_again", 409)
    if op.kind == "import":
        from app.services.external_record_imports import import_records

        result = await import_records(db, access, protocol, version, args, preview=False)
        ids = result["record_ids"]
        record_version = 1
    else:
        from app.routers.records import RecordCreateParams, revise_record_transaction

        require_writable_schema(access, version)

        if record.version != args.expected_version:
            fail("record_changed", 409)
        params = RecordCreateParams(
            **{
                **record.data,
                "var": {**record.data.get("var", {}), **args.changes},
                "report": "",
                "revision_reason": args.reason,
                "expected_version": args.expected_version,
            }
        )
        revised = await revise_record_transaction(
            protocol.id, record.id, params, access.user, db, commit=False
        )
        ids, record_version = [str(revised.id)], revised.version
        result = {"record_id": str(revised.id), "version": revised.version}
    lab = await db.get(Lab, access.project.lab_id)
    result["links"] = [
        f"{project_browser_path(lab.uid, access.project.uid)}/protocols/{protocol.uid}/v{version.version}/record/{rid}/v{record_version}"
        for rid in ids
    ]
    op.state, op.result, op.payload = "succeeded", result, {}
    audit(
        db,
        access.user.id,
        "operation.executed",
        access.grant.id,
        operation_id=str(op.id),
        result=result,
    )
    return operation_view(op)


async def operation_request(db, access, operation_id, *, execute, direct_digest=None):
    await expire_operations(db, access.grant.id)
    op = await db.scalar(
        select(ExternalOperation)
        .where(
            ExternalOperation.id == operation_id,
            ExternalOperation.grant_id == access.grant.id,
        )
        .with_for_update()
    )
    project_id = access.project.id if access.project else None
    if not op or (op.project_id or access.grant.project_id) != project_id:
        fail("operation_not_found", 404)
    if direct_digest is not None and op.kind != "meeting_upload":
        fail("operation_not_found", 404)
    if op.kind == "document_edit":
        # Applying a diff requires the browser decision endpoint.
        fail("operation_not_found", 404)
    if op.kind != "meeting_upload":
        scope(access, "protocols:read")
        if not access.project:
            fail("operation_not_found", 404)
    if op.kind not in ("import", "revision"):
        from app.services.external_research import authorize_operation

        await authorize_operation(db, access, op)
        if direct_digest is not None:
            from app.services.external_meeting_uploads import execute as save_upload

            return await save_upload(db, access, op, direct_digest=direct_digest)
        return (
            await execute_operation(db, access, op)
            if execute
            else operation_view(op)
        )
    protocol, _ = await protocol_context(db, access, op.protocol_id)
    if op.kind == "revision":
        scope(access, "records:read")
        record = await read_record(
            db, access, protocol, UUID(op.summary["record_id"])
        )
        if record.user_id != access.user.id:
            fail("record_revision_forbidden")
    if op.policy_revision != access.policy.revision:
        fail("policy_changed_preview_again", 409)
    return (
        await execute_operation(db, access, op)
        if execute
        else operation_view(op)
    )


async def tool_call(db, access, name, args):
    from app.services import external_writing
    from app.services import external_meeting_uploads as meeting_uploads
    from app.services import external_project_ledger as ledger
    from app.services.external_collaboration import COLLABORATION_TOOLS

    if name == "access_context" and args.task:
        if args.task == "project_meetings" and access.project is None:
            fail("project_target_required", 422)
        missing = sorted(set(MEETING_TASK_SCOPES[args.task]) - set(access.grant.scopes))
        if missing:
            raise HTTPException(403, {
                "code": "insufficient_scope",
                "missing_scopes": missing,
                "connection_reference": str(access.grant.id),
            })
    if name in external_writing.TOOLS:
        return await external_writing.call(db, access, name, args)
    if name in ledger.TOOLS:
        try:
            return await ledger.call(db, access, name, args)
        except HTTPException as error:
            if isinstance(error.detail, dict):
                raise
            fail(
                {
                    403: "project_access_forbidden",
                    404: "project_resource_unavailable",
                    409: "project_write_conflict",
                    422: "invalid_project_data",
                }.get(error.status_code, "project_request_failed"),
                error.status_code,
            )
    if name == "upload_meeting_attachment":
        return await meeting_uploads.upload_attachment(db, access, args)
    if name == "upload_meeting_material":
        return await meeting_uploads.upload_direct(db, access, args)
    if name == "save_validated_meeting_upload":
        scope(access, meeting_uploads.DIRECT_SCOPE)
        return await operation_request(
            db, access, args.operation_id, execute=True, direct_digest=args.digest
        )
    if name == "preview_meeting_upload":
        return await meeting_uploads.preview(db, access, args)
    if name in ("operation_status", "execute_operation"):
        return await operation_request(
            db, access, args.operation_id, execute=name == "execute_operation"
        )
    if access.project is None:
        if name != "access_context":
            fail("insufficient_scope")
        org = await db.get(Lab, access.grant.organization_id)
        return {
            "organization": {"id": str(org.id), "name": org.name},
            "user": {"id": str(access.user.id), "username": access.user.username},
            "instance": {"site_url": config.SITE_URL},
            "scopes": access.grant.scopes,
            "tools": [
                t for t, s in ledger.REQUIRED.items() if s in access.grant.scopes
            ] + meeting_uploads.available_tools(access),
            "expires_at": access.grant.expires_at.isoformat(),
        }
    document_read = name in ("list_context_assets", "read_context_asset") and args.kind == "document"
    if name not in COLLABORATION_TOOLS and name != "access_context" and not document_read:
        scope(access, "protocols:read")
    await expire_operations(db, access.grant.id)
    if name in COLLABORATION_TOOLS:
        from app.services.external_collaboration import tool_call as collaboration_call

        try:
            return await collaboration_call(db, access, name, args)
        except HTTPException as error:
            if isinstance(error.detail, dict):
                raise
            codes = {
                409: "collaboration_conflict_read_current_before_retry",
                422: "invalid_collaboration_fields",
                403: "collaboration_forbidden",
                404: "collaboration_unavailable",
            }
            raise HTTPException(
                error.status_code,
                {"code": codes.get(error.status_code, "collaboration_request_failed")},
            ) from None
    from app.services.external_research_contracts import RESEARCH_TOOLS

    if name in RESEARCH_TOOLS:
        from app.services.external_research import call

        return await call(db, access, name, args)
    if name == "access_context":
        from app.build_info import resolve_build_info
        from app.services.research_runtime import has_research_capability

        ledger_role = await ledger.cash_role(db, access.user, access.project)
        collaboration_read = await has_research_capability(
            db, user=access.user, project=access.project, capability="research.read"
        )
        collaboration_write = await has_research_capability(
            db, user=access.user, project=access.project, capability="log.write"
        )
        return {
            "contract_version": 1,
            "instance": {
                "site_url": config.SITE_URL,
                "version": resolve_build_info().version,
            },
            "user": {"id": str(access.user.id), "username": access.user.username},
            "snapshot_limits": {"max_records": 2000, "page_size": 50, "ttl_hours": 24},
            "result_limit_bytes": 1024 * 1024,
            "project": {"id": str(access.project.id), "name": access.project.name},
            "scopes": access.grant.scopes,
            "cash_tools": available_cash_tools(access, ledger_role),
            "contract_receipt_access": ledger.contract_receipt_access(
                access, ledger_role
            ),
            "meeting_upload_tools": meeting_uploads.available_tools(
                access, can_attach=collaboration_read and collaboration_write
            ),
            "writing_tools": external_writing.available_tools(access, collaboration_read, collaboration_write),
            "collaboration_tools": [
                name
                for name, (_, _, readonly) in COLLABORATION_TOOLS.items()
                if ("collaboration:read" if readonly else "collaboration:write")
                in access.grant.scopes
                and (name != "search_meeting_transcripts" or "transcripts:search" in access.grant.scopes)
                and (collaboration_read if readonly else collaboration_write)
            ],
            "expires_at": access.grant.expires_at.isoformat(),
            "blocked_fields": access.policy.blocked_fields,
            "attachments": "explicit_scope_and_parent_authorization"
            if "files:read" in access.grant.scopes
            else "not_authorized",
            "file_limits": {"max_bytes": 16 * 1024 * 1024, "chunk_bytes": 256 * 1024},
            "candidate_limits": {"max_files": 50, "max_uncompressed_bytes": 1_000_000},
        }
    if name == "list_protocols":
        query = select(Protocol).where(
            Protocol.project_id == access.project.id, Protocol.deleted_at.is_(None)
        )
        if keyword := args.q.strip():
            query = query.where(
                Protocol.name.icontains(keyword, autoescape=True)
                | Protocol.uid.icontains(keyword, autoescape=True)
            )
        protocols = (await db.scalars(
            query.order_by(Protocol.id).offset(args.offset).limit(50)
        )).all()
        items = []
        for protocol in protocols:
            try:
                await check_user_permission(
                    db, access.project, access.user, "read_protocol", protocol=protocol
                )
            except HTTPException:
                continue
            items.append(
                {
                    "id": str(protocol.id),
                    "name": protocol.name,
                    "uid": protocol.uid,
                    "version": protocol.latest_version,
                }
            )
        return {
            "items": items,
            "next_offset": args.offset + 50 if len(protocols) == 50 else None,
        }
    if name == "search_records":
        return await search_records(db, access, args)
    if name in ("get_protocol", "list_records"):
        protocol, version = await protocol_context(db, access, args.protocol_id)
        if name == "get_protocol":
            fields = external_fields(access, version)
            # Only structural field metadata; no defaults, examples, AIMD, files or secrets.
            metadata = [
                {k: v for k, v in field.items() if k in ("id", "title", "required")}
                for field in import_fields(version.json_schema)
                if field["id"] in fields
            ]
            from app.services.external_research import dictionary_schema

            schema = {
                "vars": {
                    "properties": {
                        key: dictionary_schema(value) for key, value in fields.items()
                    },
                    "required": [
                        key
                        for key in version.json_schema.get("vars", {}).get(
                            "required", []
                        )
                        if key in fields
                    ],
                }
            }
            from app.services.external_record_imports import import_contract

            template, contract = import_contract(access, version)
            return {
                "id": str(protocol.id),
                "version": version.version,
                "name": protocol.name,
                "fields": metadata,
                "schema": schema,
                "csv_template": template,
                "record_import": contract,
            }
        return await search_records(db, access, args, protocol)
    if name in ("preview_import", "preview_revision"):
        return await preview_operation(
            db, access, args, "import" if name == "preview_import" else "revision"
        )
    fail("unknown_tool", 404)


async def search_records(db, access, args, protocol=None):
    """Apply content filters to the exact permitted projection, never to raw JSON."""
    from app.models.activity_time import activity_instant
    from app.services.document_browse import date_bounds

    scope(access, "records:read")
    start, end = date_bounds(args.date_from, args.date_to, args.time_zone)
    candidates = select(Record).join(Protocol, Protocol.id == Record.protocol_id).where(
        Protocol.project_id == access.project.id, Protocol.deleted_at.is_(None)
    )
    if args.protocol_id:
        candidates = candidates.where(Record.protocol_id == args.protocol_id)
    # Latest revision first, then soft deletion, time and number. Never resurrect old values.
    latest = aliased(Record, candidates.distinct(Record.id).order_by(
        Record.id, Record.version.desc()
    ).subquery())
    instant = activity_instant(latest)
    query = select(latest, instant, Protocol, ProtocolVersion).select_from(latest).join(
        Protocol, Protocol.id == latest.protocol_id
    ).join(ProtocolVersion, (ProtocolVersion.protocol_id == latest.protocol_id)
           & (ProtocolVersion.version == latest.protocol_version)).where(latest.deleted_at.is_(None))
    if start:
        query = query.where(instant >= start)
    if end:
        query = query.where(instant < end)
    if args.number is not None:
        query = query.where(latest.number == args.number)
    query = query.order_by(latest.id) if protocol else query.order_by(instant.desc(), latest.id)
    rows = (await db.execute(query.offset(args.offset).limit(51))).all()
    if protocol is None:
        lab = await db.get(Lab, access.project.lab_id)
        base = config.SITE_URL.rstrip("/") + project_browser_path(lab.uid, access.project.uid)
    items = []
    keyword = args.q.strip().casefold()
    for record, created, parent, version in rows[:50]:
        try:
            if protocol is None:
                await check_user_permission(db, access.project, access.user, "read_protocol", protocol=parent)
            await check_user_permission(db, access.project, access.user, "read_record",
                                        protocol=parent, record=record)
        except HTTPException as exc:
            if exc.status_code not in (403, 404):
                raise
            continue
        view = record_view(access, version, record)
        visible = {field: view[field] for field in ("var", "step", "check")}
        if keyword and keyword not in json.dumps(visible, ensure_ascii=False).casefold():
            continue
        if protocol:
            items.append(view)
        else:
            url = f"{base}/protocols/{parent.uid}/v{record.protocol_version}/record/{record.id}/v{record.version}"
            items.append({**view, "number": record.number, "created_at": created.isoformat(), "url": url,
                          "protocol_id": str(parent.id), "protocol_name": parent.name})
    return {"items": items, "next_offset": args.offset + 50 if len(rows) > 50 else None}


def available_cash_tools(access, role):
    from app.services.external_project_ledger import (
        LEDGER_SCOPES,
        REQUIRED,
        allows_ledger_scope,
    )

    scopes = LEDGER_SCOPES.intersection(access.grant.scopes)
    return [
        name
        for name, permission in REQUIRED.items()
        if permission in scopes and allows_ledger_scope(role, permission)
    ]
