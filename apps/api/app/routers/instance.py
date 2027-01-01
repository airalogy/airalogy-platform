import os
import secrets
from datetime import UTC, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)
from sqlalchemy import func, select, text

from app.config import config
from app.database import DBSession
from app.models.account_token import AccountToken, AccountTokenType
from app.models.lab import Lab, LabRole, LabUser, OrganizationType
from app.models.project import Project, ProjectRole
from app.models.user import User
from app.services.account_security import bump_auth_version
from app.services.chat_models import ChatCapabilities, enabled_chat_model_types
from app.services.organization_ai import bind_organization
from app.services.project_guests import (
    INVITATIONS,
    accept_project_invitation,
    exclusive_guest_profile,
)
from app.services.single_lab import (
    account_for_email,
    add_user_to_single_lab,
    create_account_token,
    ensure_default_project,
    find_valid_account_token,
    get_single_lab,
    invitation_url,
    normalize_email,
    password_reset_url,
    user_single_lab_role,
    utcnow,
)

from . import organization_ownership
from .depends import CurrentUser, create_access_token, guest_endpoint
from .utils import OptionalAccountEmail, OrganizationNameStr, UidStr

router = APIRouter(prefix="/instance", tags=["instance"])
router.include_router(organization_ownership.router)


def ensure_single_lab_mode() -> None:
    if not config.is_single_lab:
        raise HTTPException(status_code=404, detail="Not found")


class InstanceLabInfo(BaseModel):
    organization_type: OrganizationType = OrganizationType.LABORATORY
    id: UUID
    uid: str
    name: str


class InstanceStatus(ChatCapabilities):
    deployment_mode: str
    single_lab: bool
    initialized: bool
    signup_mode: str
    bootstrap_token_required: bool
    site_url: str
    lab_structure_mode: str
    documentation_profile: Literal["community", "customer_managed", "vendor_managed"]
    documentation_url: str
    support_url: str
    sms_login_enabled: bool
    sms_signup_required: bool
    lab: InstanceLabInfo | None = None
    single_organization: bool = False
    organization: InstanceLabInfo | None = None
    organization_structure_mode: str = "flat"
    default_organization_uid: str = ""
    default_organization_name: str = ""
    default_organization_type: str = "laboratory"
    default_invitation_project_role: ProjectRole = ProjectRole.RECORDER


@router.get("", response_model=InstanceStatus)
async def get_instance_status(db_session: DBSession):
    lab = await get_single_lab(db_session)
    if lab:
        await bind_organization(db_session, lab.id)
    models = list(enabled_chat_model_types())
    return InstanceStatus(
        single_organization=config.is_single_organization,
        organization=InstanceLabInfo(
            id=lab.id,
            uid=lab.uid,
            name=lab.name,
            organization_type=lab.organization_type,
        )
        if lab
        else None,
        organization_structure_mode=config.effective_lab_structure_mode,
        default_organization_uid=config.SINGLE_LAB_UID if config.is_single_lab else "",
        default_organization_name=config.SINGLE_ORGANIZATION_NAME,
        default_organization_type=config.effective_organization_type,
        default_invitation_project_role=config.default_invitation_project_role,
        deployment_mode=config.DEPLOYMENT_MODE,
        single_lab=config.is_single_lab,
        initialized=not config.is_single_lab or lab is not None,
        signup_mode=config.effective_signup_mode,
        bootstrap_token_required=bool(config.INITIAL_ADMIN_TOKEN),
        site_url=config.SITE_URL,
        lab_structure_mode=config.effective_lab_structure_mode,
        documentation_profile=config.effective_documentation_profile,
        documentation_url=config.effective_documentation_url,
        support_url=config.SUPPORT_URL.strip(),
        ai_enabled=bool(models),
        sms_login_enabled=config.effective_sms_login_enabled,
        sms_signup_required=config.effective_sms_signup_required,
        enabled_chat_models=models,
        lab=(
            InstanceLabInfo(
                id=lab.id,
                uid=lab.uid,
                name=lab.name,
                organization_type=lab.organization_type,
            )
            if lab is not None
            else None
        ),
    )


class BootstrapParams(BaseModel):
    # Echo the deployment identity the administrator reviewed, not a rename request.
    # Optional for compatibility with existing single-lab bootstrap clients.
    organization_uid: (
        Annotated[str, StringConstraints(min_length=3, max_length=32)] | None
    ) = None
    organization_name: OrganizationNameStr | None = None
    organization_type: OrganizationType | None = None
    # Omitted by older clients: retain an explicitly configured deployment name.
    # The setup UI sends the chosen name or its localized generic default.
    project_name: (
        Annotated[str, StringConstraints(strip_whitespace=True, max_length=64)] | None
    ) = Field(default_factory=lambda: config.SINGLE_LAB_DEFAULT_PROJECT_NAME)
    setup_token: str = ""
    username: UidStr
    email: OptionalAccountEmail = None
    name: Annotated[str, StringConstraints(min_length=1, max_length=64)]
    password: Annotated[str, StringConstraints(min_length=8, max_length=32)]
    confirm_password: Annotated[str, StringConstraints(min_length=8, max_length=32)]

    @field_validator("project_name")
    @classmethod
    def validate_project_name(cls, value: str | None) -> str | None:
        # Blank is optional; nonblank names follow the normal Project contract.
        if value and len(value) < 3:
            raise ValueError("Project name must contain 3–64 characters")
        return value

    @model_validator(mode="after")
    def validate_passwords(self) -> "BootstrapParams":
        if self.password != self.confirm_password:
            raise ValueError("password and confirm_password do not match")
        return self


@router.post("/bootstrap")
async def bootstrap_single_lab(params: BootstrapParams, db_session: DBSession):
    ensure_single_lab_mode()
    if config.INITIAL_ADMIN_TOKEN and not secrets.compare_digest(
        params.setup_token,
        config.INITIAL_ADMIN_TOKEN,
    ):
        raise HTTPException(status_code=403, detail="Invalid initial setup code")

    # Serialize the one-time setup path on PostgreSQL so two first requests cannot
    # both become instance owners.
    await db_session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext('airalogy-single-lab-bootstrap'))")
    )
    users_count = await db_session.scalar(select(func.count()).select_from(User))
    labs_count = await db_session.scalar(select(func.count()).select_from(Lab))
    if users_count or labs_count:
        raise HTTPException(status_code=409, detail="Instance is already initialized")
    if (
        params.organization_uid is not None
        and params.organization_uid != config.SINGLE_LAB_UID
    ):
        raise HTTPException(
            status_code=409,
            detail="The configured organization identifier has changed. Reload setup and confirm it before continuing.",
        )
    if params.username == config.SINGLE_LAB_UID:
        raise HTTPException(
            status_code=400,
            detail="Administrator username must differ from the single Lab UID",
        )

    user = User(
        username=params.username,
        name=params.name,
        email=normalize_email(params.email) if params.email else None,
        country_code="",
        phone="",
        password=params.password,
        api_key_iv=os.urandom(16).hex(),
    )
    db_session.add(user)
    await db_session.flush()

    lab = Lab(
        uid=config.SINGLE_LAB_UID,
        name=params.organization_name or config.SINGLE_ORGANIZATION_NAME,
        organization_type=params.organization_type
        or config.effective_organization_type,
        description=config.SINGLE_ORGANIZATION_DESCRIPTION,
        create_user_id=user.id,
        users_count=1,
    )
    db_session.add(lab)
    await db_session.flush()
    db_session.add(
        LabUser(
            lab_id=lab.id,
            user_id=user.id,
            role=LabRole.OWNER,
            create_user_id=user.id,
        )
    )
    await ensure_default_project(
        db_session, lab, user, project_name=params.project_name or "General"
    )
    await db_session.commit()

    return {
        "organization": InstanceLabInfo(
            id=lab.id,
            uid=lab.uid,
            name=lab.name,
            organization_type=lab.organization_type,
        ),
        "token": create_access_token(user),
        "user": user,
        "lab": InstanceLabInfo(
            id=lab.id,
            uid=lab.uid,
            name=lab.name,
            organization_type=lab.organization_type,
        ),
    }


class CreateInvitationParams(BaseModel):
    display_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
    ]
    email: EmailStr | None = None
    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    lab_role: LabRole = LabRole.MEMBER
    project_role: ProjectRole = Field(
        default_factory=lambda: ProjectRole(config.default_invitation_project_role)
    )


async def require_single_lab_manager(
    db_session: DBSession,
    current_user: User,
) -> tuple[Lab, LabRole]:
    lab = await get_single_lab(db_session)
    if lab is None:
        raise HTTPException(status_code=409, detail="Single Lab is not initialized")
    role = await user_single_lab_role(db_session, current_user.id, lab.id)
    if role not in {LabRole.OWNER, LabRole.MANAGER}:
        raise HTTPException(status_code=403, detail="Permission denied")
    return lab, role


@router.post("/invitations")
async def create_invitation(
    params: CreateInvitationParams,
    current_user: CurrentUser,
    db_session: DBSession,
):
    ensure_single_lab_mode()
    lab, current_role = await require_single_lab_manager(db_session, current_user)
    if params.lab_role == LabRole.OWNER:
        raise HTTPException(status_code=400, detail="Owner invitations are not allowed")
    if params.project_role == ProjectRole.OWNER:
        raise HTTPException(
            status_code=400,
            detail="Default Project owner invitations are not allowed",
        )
    if current_role == LabRole.MANAGER and params.lab_role != LabRole.MEMBER:
        raise HTTPException(
            status_code=403,
            detail="Managers can only invite Lab members",
        )

    if not params.email and (
        params.lab_role == LabRole.MANAGER or params.project_role == ProjectRole.MANAGER
    ):
        raise HTTPException(422, "Administrator invitations require a designated email")

    email = normalize_email(str(params.email)) if params.email else ""
    existing_user = (
        await account_for_email(db_session, email) if email else None
    )
    if existing_user is not None:
        existing_membership = await LabUser.find_by(
            db_session,
            [LabUser.lab_id == lab.id, LabUser.user_id == existing_user.id],
        )
        if existing_membership is not None:
            raise HTTPException(status_code=409, detail="User is already in the Lab")

    token, raw_token = await create_account_token(
        db_session,
        token_type=AccountTokenType.INVITATION,
        invitation_display_name=params.display_name,
        invitation_note=params.note or None,
        created_by_user_id=current_user.id,
        expires_in=timedelta(hours=config.INVITATION_TTL_HOURS),
        email=email,
        lab_id=lab.id,
        user_id=existing_user.id if existing_user is not None else None,
        lab_role=params.lab_role,
        project_role=params.project_role,
    )
    await db_session.commit()
    return {
        "id": token.id,
        "email": email,
        "expires_at": token.expires_at.replace(tzinfo=UTC),
        "existing_account": existing_user is not None,
        "url": invitation_url(raw_token),
    }


@router.get("/invitations")
async def list_invitations(
    current_user: CurrentUser, db_session: DBSession, page: int = Query(1, ge=1)
):
    ensure_single_lab_mode()
    lab, role = await require_single_lab_manager(db_session, current_user)
    conditions = (
        AccountToken.lab_id == lab.id,
        AccountToken.token_type == AccountTokenType.INVITATION,
    )
    total = await db_session.scalar(
        select(func.count()).select_from(AccountToken).where(*conditions)
    )
    rows = await db_session.execute(
        select(AccountToken, User.username)
        .outerjoin(User, User.id == AccountToken.user_id)
        .where(*conditions)
        .order_by(AccountToken.created_at.desc(), AccountToken.id.desc())
        .offset((page - 1) * 20)
        .limit(20)
    )
    items = []
    now = utcnow()
    for invite, username in rows:
        status = invite.invitation_status(now)
        items.append(
            {
                "id": invite.id,
                "display_name": invite.invitation_display_name,
                "note": invite.invitation_note,
                "email": invite.email,
                "status": status,
                "expires_at": invite.expires_at.replace(tzinfo=UTC),
                "claimed_by": username if status == "claimed" else None,
                "can_revoke": status == "pending"
                and (role == LabRole.OWNER or invite.lab_role == LabRole.MEMBER),
            }
        )
    return {"items": items, "total": total}


@router.post("/invitations/{invitation_id}/revoke")
async def revoke_invitation(
    invitation_id: UUID, current_user: CurrentUser, db_session: DBSession
):
    ensure_single_lab_mode()
    lab, role = await require_single_lab_manager(db_session, current_user)
    invite = await db_session.scalar(
        select(AccountToken)
        .where(
            AccountToken.id == invitation_id,
            AccountToken.lab_id == lab.id,
            AccountToken.token_type == AccountTokenType.INVITATION,
        )
        .with_for_update()
    )
    if invite is None:
        raise HTTPException(404, "Invitation not found")
    if role != LabRole.OWNER and invite.lab_role != LabRole.MEMBER:
        raise HTTPException(403, "Only the owner can revoke administrator invitations")
    now = utcnow()
    status = invite.invitation_status(now)
    if status == "pending":
        invite.consumed_at = now
        invite.invitation_outcome = "revoked"
        await db_session.commit()
    elif status != "revoked":
        raise HTTPException(409, "Invitation is no longer pending")
    return {"success": True}


@router.get("/invitations/{raw_token}")
async def get_invitation(raw_token: str, db_session: DBSession):
    ensure_single_lab_mode()
    token = await find_valid_account_token(
        db_session,
        raw_token,
        INVITATIONS,
    )
    if token is None:
        raise HTTPException(status_code=404, detail="Invitation is invalid or expired")
    lab = await Lab.find(db_session, token.lab_id)
    project = await Project.find(db_session, token.project_id) if token.project_id else None
    if token.project_id and not project:
        raise HTTPException(404, "Project not found")
    return {
        "project": {"id": project.id, "name": project.name} if project else None,
        "email": token.email,
        "expires_at": token.expires_at.replace(tzinfo=UTC),
        "lab": InstanceLabInfo(
            id=lab.id,
            uid=lab.uid,
            name=lab.name,
            organization_type=lab.organization_type,
        ),
        "has_display_name": bool((token.invitation_display_name or "").strip()),
        "existing_account": token.user_id is not None or bool(
            token.email and await account_for_email(db_session, token.email)
        ),
    }


@router.post("/invitations/{raw_token}/accept")
@guest_endpoint
async def accept_invitation(
    raw_token: str,
    current_user: CurrentUser,
    db_session: DBSession,
):
    ensure_single_lab_mode()
    token = await find_valid_account_token(
        db_session,
        raw_token,
        INVITATIONS,
        for_update=True,
    )
    if token is None:
        raise HTTPException(status_code=404, detail="Invitation is invalid or expired")
    if (token.user_id and token.user_id != current_user.id) or (
        token.email and normalize_email(current_user.email or "") != token.email
    ):
        raise HTTPException(
            status_code=403,
            detail="Invitation email does not match the signed-in account",
        )
    lab = await get_single_lab(db_session)
    if lab is None or lab.id != token.lab_id:
        raise HTTPException(404, "Invitation not found")
    if token.token_type == AccountTokenType.PROJECT_INVITATION:
        await accept_project_invitation(db_session, token, current_user)
        await db_session.commit()
        return {"success": True, "project_id": token.project_id}
    if current_user.project_guest:
        raise HTTPException(403, "Project guests cannot claim organization membership here")
    joined = await add_user_to_single_lab(
        db_session,
        lab=lab,
        user=current_user,
        created_by_user_id=token.created_by_user_id or current_user.id,
        display_name=token.invitation_display_name,
        lab_role=LabRole(token.lab_role or LabRole.MEMBER),
        project_role=ProjectRole(token.project_role or ProjectRole.RECORDER),
    )
    if not joined:
        raise HTTPException(409, "Account is already a member")
    token.claim_invitation(current_user.id, utcnow())
    await db_session.commit()
    return {
        "success": True,
        "lab": InstanceLabInfo(
            id=lab.id,
            uid=lab.uid,
            name=lab.name,
            organization_type=lab.organization_type,
        ),
    }


class CreatePasswordResetParams(BaseModel):
    user_id: UUID


async def ensure_reset_target(db, lab_id, issuer_id, target):
    actor_role = await user_single_lab_role(db, issuer_id, lab_id)
    if actor_role not in (LabRole.OWNER, LabRole.MANAGER):
        raise HTTPException(403, "Organization administrator required")
    if target is None:
        raise HTTPException(404, "Account unavailable")
    target_role = await user_single_lab_role(db, target.id, lab_id)
    if target_role is not None and not target.project_guest:
        if actor_role == LabRole.MANAGER and target_role != LabRole.MEMBER:
            raise HTTPException(403, "Managers can only reset ordinary accounts")
        return
    if await exclusive_guest_profile(db, lab_id, target):
        return
    raise HTTPException(404, "Account unavailable")


@router.post("/password-reset-links")
async def create_password_reset_link(
    params: CreatePasswordResetParams,
    current_user: CurrentUser,
    db_session: DBSession,
):
    ensure_single_lab_mode()
    lab, _ = await require_single_lab_manager(db_session, current_user)
    target_user = await db_session.get(User, params.user_id, with_for_update=True)
    await ensure_reset_target(db_session, lab.id, current_user.id, target_user)
    token, raw_token = await create_account_token(
        db_session,
        token_type=AccountTokenType.PASSWORD_RESET,
        created_by_user_id=current_user.id,
        expires_in=timedelta(minutes=config.PASSWORD_RESET_TTL_MINUTES),
        email=target_user.email,
        lab_id=lab.id,
        user_id=target_user.id,
    )
    await db_session.commit()
    return {
        "id": token.id,
        "email": target_user.email,
        "expires_at": token.expires_at,
        "url": password_reset_url(raw_token),
    }


@router.get("/password-resets/{raw_token}")
async def get_password_reset(raw_token: str, db_session: DBSession):
    ensure_single_lab_mode()
    token = await find_valid_account_token(
        db_session,
        raw_token,
        AccountTokenType.PASSWORD_RESET,
    )
    if token is None:
        raise HTTPException(
            status_code=404, detail="Password reset is invalid or expired"
        )
    return {"email": token.email, "expires_at": token.expires_at}


class ResetPasswordParams(BaseModel):
    password: Annotated[str, StringConstraints(min_length=8, max_length=32)]
    confirm_password: Annotated[str, StringConstraints(min_length=8, max_length=32)]

    @model_validator(mode="after")
    def validate_passwords(self) -> "ResetPasswordParams":
        if self.password != self.confirm_password:
            raise ValueError("password and confirm_password do not match")
        return self


@router.post("/password-resets/{raw_token}")
async def reset_password(
    raw_token: str,
    params: ResetPasswordParams,
    db_session: DBSession,
):
    ensure_single_lab_mode()
    token = await find_valid_account_token(
        db_session,
        raw_token,
        AccountTokenType.PASSWORD_RESET,
        for_update=True,
    )
    if token is None or token.user_id is None:
        raise HTTPException(
            status_code=404, detail="Password reset is invalid or expired"
        )
    user = await User.find(db_session, token.user_id, with_for_update=True)
    if token.created_by_user_id is None:
        if user.project_guest or await user_single_lab_role(db_session, user.id, token.lab_id) is None:
            raise HTTPException(404, "Account unavailable")
    else:
        await ensure_reset_target(db_session, token.lab_id, token.created_by_user_id, user)
    user.password = params.password
    await bump_auth_version(db_session, user.id)
    token.consumed_at = utcnow()
    await db_session.commit()
    return {"success": True}


class ChangeOwnPasswordParams(BaseModel):
    current_password: Annotated[str, StringConstraints(min_length=8, max_length=32)]
    password: Annotated[str, StringConstraints(min_length=8, max_length=32)]
    confirm_password: Annotated[str, StringConstraints(min_length=8, max_length=32)]

    @model_validator(mode="after")
    def validate_passwords(self) -> "ChangeOwnPasswordParams":
        if self.password != self.confirm_password:
            raise ValueError("password and confirm_password do not match")
        return self


@router.put("/account/password")
async def change_own_password(
    params: ChangeOwnPasswordParams,
    current_user: CurrentUser,
    db_session: DBSession,
):
    ensure_single_lab_mode()
    if not current_user.verify_password(params.current_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect")
    current_user.password = params.password
    auth_version = await bump_auth_version(db_session, current_user.id)
    await db_session.commit()
    return {
        "success": True,
        "token": create_access_token(current_user, auth_version),
    }
