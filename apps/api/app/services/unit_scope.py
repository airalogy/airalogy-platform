"""Organizational responsibility narrows queries. It never grants access."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select

from app.config import config
from app.models.access_control import AccessGrant
from app.models.group import Group, GroupProject
from app.models.lab import Lab, LabRole, LabUser
from app.models.project import Project
from app.services.access_control import organizational_unit_ids_for_user, utcnow_naive


async def unit_membership(db, lab_id: UUID, user_id: UUID):
    if config.effective_lab_structure_mode != "structured":
        raise HTTPException(404, "Organization structure unavailable")
    query = select(LabUser).join(Lab, Lab.id == LabUser.lab_id).where(
        LabUser.lab_id == lab_id, LabUser.user_id == user_id
    )
    if config.is_single_lab:
        query = query.where(Lab.uid == config.SINGLE_LAB_UID)
    member = await db.scalar(query)
    if not member:
        raise HTTPException(403, "Organization membership required")
    return member


async def validate_responsibility(db, lab_id, user_id, unit_id, previous=None):
    member = await unit_membership(db, lab_id, user_id)
    if unit_id is not None:
        unit = await db.scalar(select(Group.id).where(
            Group.lab_id == lab_id, Group.id == unit_id
        ).with_for_update(read=True))
        if unit is None:
            raise HTTPException(422, "Unit must belong to the project organization")
    if member.role > LabRole.MANAGER:
        allowed = await organizational_unit_ids_for_user(db, user_id, lab_id)
        if any(key is not None and key not in allowed for key in (unit_id, previous)):
            raise HTTPException(403, "You cannot assign this project to or from that unit")


def branch_ids(parents: dict[int, int | None], root: int, include_descendants: bool):
    if root not in parents:
        raise HTTPException(404, "Organizational unit unavailable")
    result = {root}
    if include_descendants:
        children: dict[int, list[int]] = {}
        for key, parent in parents.items():
            if parent is not None:
                children.setdefault(parent, []).append(key)
        pending = [root]
        while pending:
            for child in children.get(pending.pop(), []):
                if child in result:
                    raise HTTPException(409, "Invalid organization structure")
                result.add(child)
                pending.append(child)
    return result


async def scoped_unit_ids(db, lab_id, user_id, unit_id, descendants):
    await unit_membership(db, lab_id, user_id)
    if unit_id == 0:
        return set()
    parents = dict((await db.execute(
        select(Group.id, Group.parent_group_id).where(Group.lab_id == lab_id)
    )).all())
    return branch_ids(parents, unit_id, descendants)


async def project_unit_filter(db, lab_id, user_id, unit_id, descendants=True, shared=False):
    """0 means directly under the institution. Always AND with the caller's ACL."""
    units = await scoped_unit_ids(db, lab_id, user_id, unit_id, descendants)
    if unit_id == 0:
        return (Project.lab_id == lab_id) & Project.responsible_unit_id.is_(None)
    owned = Project.responsible_unit_id.in_(units)
    if shared:
        grants = select(AccessGrant.project_id).where(
            AccessGrant.lab_id == lab_id, AccessGrant.scope_type == "project",
            AccessGrant.group_id.in_(units), AccessGrant.revoked_at.is_(None),
            or_(AccessGrant.expires_at.is_(None), AccessGrant.expires_at > utcnow_naive()),
        )
        legacy = select(GroupProject.project_id).where(GroupProject.group_id.in_(units))
        owned = or_(owned, Project.id.in_(grants), Project.id.in_(legacy))
    return (Project.lab_id == lab_id) & owned
