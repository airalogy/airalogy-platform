"""Daily backup administration for the configured single organization."""

import os

from sqlalchemy import or_, select

from app.models.access_control import AccessGrant, AccessScopeType, AccessSubjectType
from app.models.lab import LabRole
from app.services.access_control import utcnow_naive

BACKUP_OPERATOR = "backup_operator"


def deployment_operators():
    return {
        value.strip()
        for value in os.getenv("BACKUP_OPERATOR_IDS", "").split(",")
        if value.strip()
    }


def operator_grants(lab_id):
    return select(AccessGrant).where(
        AccessGrant.lab_id == lab_id,
        AccessGrant.scope_type == AccessScopeType.LAB,
        AccessGrant.subject_type == AccessSubjectType.USER,
        AccessGrant.role_key == BACKUP_OPERATOR,
        AccessGrant.revoked_at.is_(None),
        or_(AccessGrant.expires_at.is_(None), AccessGrant.expires_at > utcnow_naive()),
    )


async def backup_access_source(db, lab_id, user_id, role):
    if role == LabRole.OWNER:
        return "owner"
    if role != LabRole.MANAGER:
        return None
    if str(user_id) in deployment_operators():
        return "deployment"
    active = operator_grants(lab_id).where(AccessGrant.user_id == user_id)
    if await db.scalar(active.exists().select()):
        return "delegated"
    return None
