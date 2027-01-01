from datetime import UTC
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import aliased

from app.services.display_names import organization_display_name
from app.database import DBSession
from app.models.lab import LabRole, LabUser
from app.models.organization_ownership import OrganizationOwnerTransfer as Transfer
from app.models.user import User
from app.routers.depends import CurrentUser
from app.services import organization_ownership as ownership
from app.services.single_lab import utcnow

router = APIRouter(prefix="/ownership")


@router.get("")
async def status(current_user: CurrentUser, db: DBSession):
    lab = await ownership.configured_org(db)
    member = await ownership.membership(db, lab.id, current_user.id)
    if member is None:
        raise HTTPException(403, "Internal membership required")
    owner = member.role == LabRole.OWNER
    candidates = []
    if owner:
        candidates = (await db.execute(
            select(User.id, User.username, organization_display_name().label("name")).join(LabUser, LabUser.user_id == User.id)
            .where(LabUser.lab_id == lab.id, LabUser.role == LabRole.MANAGER, User.project_guest.is_(False))
            .order_by(User.username)
        )).mappings().all()
    previous, successor = aliased(User), aliased(User)
    query = (select(Transfer, previous.username, successor.username)
             .join(previous, previous.id == Transfer.previous_owner_id)
             .join(successor, successor.id == Transfer.successor_id)
             .where(Transfer.lab_id == lab.id))
    if not owner:
        query = query.where(Transfer.successor_id == current_user.id, Transfer.status == "pending")
    rows = (await db.execute(query.order_by(Transfer.created_at.desc(), Transfer.id.desc()).limit(10))).all()
    events = []
    for transfer, from_name, to_name in rows:
        state = transfer.status
        if state == "pending" and transfer.expires_at <= utcnow():
            state = "expired"
        if not owner and state != "pending":
            continue
        events.append({
            "id": transfer.id, "previous_owner": from_name, "successor": to_name,
            "is_recipient": transfer.successor_id == current_user.id, "status": state,
            "recovery": bool(transfer.recovery_reference),
            "created_at": transfer.created_at.replace(tzinfo=UTC),
            "expires_at": transfer.expires_at.replace(tzinfo=UTC),
            "closed_at": transfer.closed_at.replace(tzinfo=UTC) if transfer.closed_at else None,
        })
    return {"can_start": owner, "candidates": candidates, "transfers": events}


class PasswordConfirmation(BaseModel):
    password: SecretStr = Field(min_length=1, max_length=32)


class Proposal(PasswordConfirmation):
    successor_id: UUID


@router.post("")
async def propose(params: Proposal, current_user: CurrentUser, db: DBSession):
    lab = await ownership.configured_org(db, lock=True)
    ownership.check_password(current_user, params.password.get_secret_value())
    transfer = await ownership.propose(db, lab, current_user.id, params.successor_id)
    await db.commit()
    return {"id": transfer.id}


@router.post("/{transfer_id}/accept")
async def accept(transfer_id: UUID, params: PasswordConfirmation, current_user: CurrentUser, db: DBSession):
    lab = await ownership.configured_org(db, lock=True)
    ownership.check_password(current_user, params.password.get_secret_value())
    await ownership.decide(db, lab, transfer_id, current_user, accept=True)
    await db.commit()
    return {"success": True}


@router.post("/{transfer_id}/cancel")
async def cancel(transfer_id: UUID, current_user: CurrentUser, db: DBSession):
    lab = await ownership.configured_org(db, lock=True)
    await ownership.decide(db, lab, transfer_id, current_user, accept=False)
    await db.commit()
    return {"success": True}
