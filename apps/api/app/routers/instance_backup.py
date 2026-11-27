from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select

from app.database import DBSession
from app.models.access_control import (
    AccessAuditAction,
    AccessGrant,
    AccessScopeType,
    AccessSubjectType,
)
from app.models.lab import LabRole, LabUser
from app.models.user import User
from app.routers.access import add_audit, grant_state
from app.routers.depends import CurrentUser
from app.routers.instance import ensure_single_lab_mode, require_single_lab_manager
from app.services.access_control import utcnow_naive
from app.services.backup_access import (
    BACKUP_OPERATOR,
    backup_access_source,
    deployment_operators,
    operator_grants,
)
from app.services.backup_console import (
    BackupRequest,
    Conflict,
    PolicyChange,
    queue,
    set_policy,
    state,
)


async def require_backup_operator(current_user: CurrentUser, db_session: DBSession):
    ensure_single_lab_mode()
    lab, role = await require_single_lab_manager(db_session, current_user)
    source = await backup_access_source(db_session, lab.id, current_user.id, role)
    if source is None:
        raise HTTPException(
            403, detail="Organization owner must delegate backup management"
        )
    return lab, source


router = APIRouter(prefix="/instance/backups", tags=["instance"])


async def require_backup_owner(current_user: CurrentUser, db_session: DBSession):
    ensure_single_lab_mode()
    lab, role = await require_single_lab_manager(db_session, current_user)
    if role != LabRole.OWNER:
        raise HTTPException(403, "Organization owner required")
    return lab


@router.get("/operators")
async def get_operators(db_session: DBSession, lab=Depends(require_backup_owner)):
    delegated = set(
        await db_session.scalars(
            operator_grants(lab.id).with_only_columns(AccessGrant.user_id)
        )
    )
    configured = deployment_operators()
    managers = await db_session.execute(
        select(User.id, User.username, User.name, LabUser.alias)
        .join(LabUser, LabUser.user_id == User.id)
        .where(LabUser.lab_id == lab.id, LabUser.role == LabRole.MANAGER)
        .order_by(User.username)
    )
    return [
        {
            "id": uid,
            "name": alias or name or username,
            "username": username,
            "delegated": uid in delegated,
            "deployment": str(uid) in configured,
        }
        for uid, username, name, alias in managers
    ]


class OperatorChange(BaseModel):
    enabled: bool


@router.put("/operators/{user_id}")
async def set_operator(
    user_id: UUID,
    body: OperatorChange,
    current_user: CurrentUser,
    db_session: DBSession,
    lab=Depends(require_backup_owner),
):
    membership = await db_session.scalar(
        select(LabUser)
        .where(
            LabUser.lab_id == lab.id,
            LabUser.user_id == user_id,
        )
        .with_for_update()
    )
    if not membership or membership.role != LabRole.MANAGER:
        raise HTTPException(422, "Choose a current organization administrator")
    if str(user_id) in deployment_operators():
        raise HTTPException(
            409, "This administrator is configured by the deployment operator"
        )
    grants = (
        await db_session.scalars(
            operator_grants(lab.id).where(AccessGrant.user_id == user_id)
        )
    ).all()
    if body.enabled and not grants:
        grant = AccessGrant(
            lab_id=lab.id,
            subject_type=AccessSubjectType.USER,
            user_id=user_id,
            scope_type=AccessScopeType.LAB,
            role_key=BACKUP_OPERATOR,
            inherit_to_children=False,
            created_by_user_id=current_user.id,
        )
        db_session.add(grant)
        await db_session.flush()
        add_audit(
            db_session,
            grant,
            current_user.id,
            AccessAuditAction.CREATED,
            None,
            grant_state(grant),
            BACKUP_OPERATOR,
        )
    if not body.enabled:
        for grant in grants:
            before = grant_state(grant)
            grant.revoked_at = utcnow_naive()
            add_audit(
                db_session,
                grant,
                current_user.id,
                AccessAuditAction.REVOKED,
                before,
                grant_state(grant),
                BACKUP_OPERATOR,
            )
    await db_session.commit()
    return {"enabled": body.enabled}


@router.get("")
def get_backups(access=Depends(require_backup_operator)):
    with state() as data:
        return {
            **{k: v for k, v in data.items() if k != "last_slot"},
            "access_source": access[1],
        }


@router.put("/policy", dependencies=[Depends(require_backup_operator)])
def update_policy(body: PolicyChange):
    try:
        with state() as data:
            set_policy(body, data)
            return {"revision": data["revision"]}
    except Conflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc


@router.post(
    "/requests", status_code=202, dependencies=[Depends(require_backup_operator)]
)
def request_backup(body: BackupRequest):
    try:
        with state() as data:
            queue(body, data)
        return {"queued": True}
    except Conflict as exc:
        raise HTTPException(409, detail=str(exc)) from exc
