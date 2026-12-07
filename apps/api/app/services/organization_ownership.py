"""Single-organization handover. All transitions take the organization lock first."""

from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, update

from app.config import config
from app.models.lab import Lab, LabRole, LabUser
from app.models.organization_ownership import OrganizationOwnerTransfer as Transfer
from app.models.user import User
from app.services.account_security import bump_auth_version
from app.services.backup_access import revoke_operator_on_demotion
from app.services.single_lab import revoke_lab_account_tokens, utcnow


async def configured_org(db, *, lock=False):
    if not config.is_single_organization:
        raise HTTPException(404, "Not found")
    query = select(Lab).where(Lab.uid == config.SINGLE_LAB_UID)
    lab = await db.scalar(query.with_for_update() if lock else query)
    if lab is None:
        raise HTTPException(404, "Organization not initialized")
    return lab


async def membership(db, lab_id, user_id):
    return await db.scalar(select(LabUser).where(
        LabUser.lab_id == lab_id, LabUser.user_id == user_id,
    ).execution_options(populate_existing=True))


async def pending(db, lab_id):
    return await db.scalar(select(Transfer).where(
        Transfer.lab_id == lab_id, Transfer.status == "pending",
    ))


async def cancel_recipient_request(db, lab_id, user_id, actor_id):
    await db.execute(update(Transfer).where(
        Transfer.lab_id == lab_id, Transfer.successor_id == user_id, Transfer.status == "pending",
    ).values(status="cancelled", closed_at=utcnow(), closed_by_id=actor_id))


def check_password(user, password):
    if len(password.encode("utf-8")) > 72 or not user.verify_password(password):
        raise HTTPException(403, "Password confirmation failed")


async def propose(db, lab, owner_id, successor_id, *, recovery_reference=None):
    old = await membership(db, lab.id, owner_id)
    if old is None or old.role != LabRole.OWNER:
        raise HTTPException(403, "Only the current owner can start a transfer")
    successor = await membership(db, lab.id, successor_id)
    account = await db.get(User, successor_id)
    if successor is None or account is None or account.project_guest or successor_id == owner_id:
        raise HTTPException(400, "Select another internal organization member")
    if successor.role != LabRole.MANAGER and not (recovery_reference and successor.role == LabRole.MEMBER):
        raise HTTPException(400, "The successor must be an organization administrator")
    now = utcnow()
    current = await pending(db, lab.id)
    if current:
        if current.expires_at > now:
            raise HTTPException(409, "An ownership transfer is already pending")
        current.status, current.closed_at = "expired", current.expires_at
        await db.flush()
    request = Transfer(lab_id=lab.id, previous_owner_id=owner_id, successor_id=successor_id,
                       recovery_reference=recovery_reference, status="pending", created_at=now,
                       expires_at=now + timedelta(hours=48))
    db.add(request)
    await db.flush()
    return request


async def decide(db, lab, request_id: UUID, actor: User, *, accept: bool):
    request = await pending(db, lab.id)
    if request is None or request.id != request_id or request.expires_at <= utcnow():
        raise HTTPException(409, "This ownership request is no longer pending")
    if actor.id not in (request.previous_owner_id, request.successor_id):
        raise HTTPException(403, "Only a party to this transfer can respond")
    old = await membership(db, lab.id, request.previous_owner_id)
    new = await membership(db, lab.id, request.successor_id)
    if accept:
        if actor.id != request.successor_id:
            raise HTTPException(403, "The successor must confirm with their own account")
        eligible = (LabRole.MEMBER, LabRole.MANAGER) if request.recovery_reference else (LabRole.MANAGER,)
        if old is None or old.role != LabRole.OWNER or new is None or new.role not in eligible or actor.project_guest:
            raise HTTPException(409, "Organization roles have changed")
        await revoke_operator_on_demotion(db, lab.id, old.user_id, actor.id)
        old.role, new.role = LabRole.MEMBER, LabRole.OWNER
        for user_id in (old.user_id, new.user_id):
            await revoke_lab_account_tokens(db, lab_id=lab.id, user_id=user_id, include_targeted_tokens=True)
            await bump_auth_version(db, user_id)
        request.status = "accepted"
    else:
        request.status = "cancelled" if actor.id == request.previous_owner_id else "declined"
    request.closed_at, request.closed_by_id = utcnow(), actor.id
