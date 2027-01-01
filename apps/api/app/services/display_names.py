"""Resolve account labels without modifying ORM users or using private contact notes.

Callers pass the resource's organization, never the last organization visited.
Public surfaces must supply the reader (None means anonymous). Internal callers
already enforce organization membership and resource access before projection.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import aliased

from app.config import config
from app.models.lab import Lab, LabUser
from app.models.project_guest import OrganizationGuestProfile
from app.models.user import User


def personal_name(user):
    return (user.name or "").strip() or user.username


def personal_expression():
    return func.coalesce(func.nullif(func.trim(User.name), ""), User.username)


def organization_display_name():
    """For queries already joined to the correct LabUser row."""
    return func.coalesce(
        func.nullif(func.trim(LabUser.alias), ""), personal_expression()
    ).label("display_name")


def member_name(lab_id):
    """Correlate by user AND organization, including mixed-organization lists."""
    member = aliased(LabUser)
    alias = select(func.nullif(func.trim(member.alias), "")).where(
        member.user_id == User.id, member.lab_id == lab_id
    ).correlate_except(member).scalar_subquery()
    if config.is_single_lab:
        guest = aliased(OrganizationGuestProfile)
        guest_name = select(func.nullif(func.trim(guest.display_name), "")).where(
            guest.user_id == User.id, guest.lab_id == lab_id, User.project_guest.is_(True)
        ).correlate_except(guest).scalar_subquery()
        return func.coalesce(alias, guest_name, personal_expression())
    return func.coalesce(alias, personal_expression())


def visible_name(lab_id, reader):
    """Public resources may be visible without access to a member directory."""
    from sqlalchemy import case

    if reader is None:
        return personal_expression()
    membership = aliased(LabUser)
    allowed = select(membership.id).where(
        membership.user_id == reader.id, membership.lab_id == lab_id
    ).correlate_except(membership).exists()
    return case((allowed, member_name(lab_id)), else_=personal_expression())


async def names_for(db, lab_id, users):
    """Resolve one batch after access checks, falling back for former members."""
    people = {u.id: personal_name(u) for u in users if u is not None}
    if not people or (lab_id is None and not config.is_single_lab):
        return people
    if lab_id is None:
        lab_id = select(Lab.id).where(Lab.uid == config.SINGLE_LAB_UID).scalar_subquery()
    rows = await db.execute(select(User.id, member_name(lab_id)).where(User.id.in_(people)))
    people.update(rows.all())
    return people


async def name_for(db, lab_id, user):
    return (await names_for(db, lab_id, [user]))[user.id]


async def visible_name_for(db, lab_id, user, reader):
    if reader is None:
        return personal_name(user)
    value = await db.scalar(select(visible_name(lab_id, reader)).where(User.id == user.id))
    return value or personal_name(user)
