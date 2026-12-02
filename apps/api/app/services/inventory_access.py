"""Stock is shared by default. Dedicated lots follow internal project membership."""

from sqlalchemy import and_, or_, select

from app.models.access_control import AccessGrant, AccessScopeType
from app.models.group import GroupProject, GroupUser
from app.models.lab import LabRole, LabUser
from app.models.project import Project, ProjectUser
from app.models.resource import (
    Resource,
    ResourceContainer,
    ResourceLot,
    ResourceVisibility,
)
from app.services.access_control import (
    ROLE_CAPABILITIES,
    organizational_unit_ids_for_user,
    utcnow_naive,
)


def inventory_projects(lab_id, user_id):
    membership = (
        select(LabUser.role)
        .where(LabUser.lab_id == lab_id, LabUser.user_id == user_id)
        .scalar_subquery()
    )
    direct = select(ProjectUser.project_id).where(ProjectUser.user_id == user_id)
    groups = (
        select(GroupProject.project_id)
        .join(GroupUser, GroupProject.group_id == GroupUser.group_id)
        .where(GroupUser.user_id == user_id)
    )
    return (
        select(Project.id)
        .where(
            Project.lab_id == lab_id,
            Project.deleted_at.is_(None),
            membership.is_not(None),
            or_(
                membership <= LabRole.MANAGER,
                Project.id.in_(direct),
                Project.id.in_(groups),
            ),
        )
        .correlate(None)
    )


def project_visible(column, lab_id, user_id):
    return or_(column.is_(None), column.in_(inventory_projects(lab_id, user_id)))


def lot_for_project(project_id, lab_id, user_id):
    return or_(
        ResourceLot.project_id.is_(None),
        and_(
            ResourceLot.project_id == project_id,
            ResourceLot.project_id.in_(inventory_projects(lab_id, user_id)),
        ),
    )


async def can_use_project(db, lab_id, user_id, project_id):
    return (
        await db.scalar(
            inventory_projects(lab_id, user_id).where(Project.id == project_id)
        )
        is not None
    )


async def lot_matches_project(db, container, project_id, user_id):
    if not container.lot_id:
        return True
    lot = await db.get(ResourceLot, container.lot_id)
    return (
        lot is not None
        and lot.resource_id == container.resource_id
        and (
            lot.project_id is None
            or (
                lot.project_id == project_id
                and await can_use_project(db, container.lab_id, user_id, project_id)
            )
        )
    )


def _admin(lab_id, user_id):
    return (
        select(LabUser.id)
        .where(
            LabUser.lab_id == lab_id,
            LabUser.user_id == user_id,
            LabUser.role <= LabRole.MANAGER,
        )
        .exists()
    )


async def _active_grants(db, lab_id, user_id):
    groups = await organizational_unit_ids_for_user(db, user_id, lab_id)
    return select(AccessGrant.id).where(
        AccessGrant.lab_id == lab_id,
        AccessGrant.revoked_at.is_(None),
        or_(AccessGrant.expires_at.is_(None), AccessGrant.expires_at > utcnow_naive()),
        or_(AccessGrant.user_id == user_id, AccessGrant.group_id.in_(groups)),
    )


def _resource_grant_scope():
    # A resource is the most specific scope, followed by its location, type and lab.
    return or_(
        and_(
            AccessGrant.scope_type == AccessScopeType.RESOURCE,
            AccessGrant.resource_id == Resource.id,
        ),
        and_(
            AccessGrant.scope_type == AccessScopeType.RESOURCE_TYPE,
            AccessGrant.inherit_to_children.is_(True),
            AccessGrant.resource_type_id == Resource.resource_type_id,
        ),
    )


async def container_operation_allowed(db, lab_id, user_id):
    roles = [
        role for role, caps in ROLE_CAPABILITIES.items() if "inventory.operate" in caps
    ]
    active = await _active_grants(db, lab_id, user_id)
    grant = (
        active.where(
            AccessGrant.role_key.in_(roles),
            or_(
                _resource_grant_scope(),
                and_(
                    AccessGrant.inherit_to_children.is_(True),
                    or_(
                        AccessGrant.scope_type == AccessScopeType.LAB,
                        and_(
                            AccessGrant.scope_type == AccessScopeType.LOCATION,
                            AccessGrant.location_id == ResourceContainer.location_id,
                        ),
                    ),
                ),
            ),
        )
        .correlate(Resource, ResourceContainer)
        .exists()
    )
    return and_(
        Resource.archived_at.is_(None),
        ResourceContainer.archived_at.is_(None),
        or_(_admin(lab_id, user_id), grant),
    )


async def readable_resources(db, lab_id, user_id):
    """The resource/type exceptions follow resolve_resource_access inheritance."""
    active = await _active_grants(db, lab_id, user_id)
    grant = active.where(_resource_grant_scope()).correlate(Resource).exists()
    return (
        select(Resource.id)
        .where(
            Resource.lab_id == lab_id,
            or_(
                Resource.visibility == ResourceVisibility.LAB.value,
                _admin(lab_id, user_id),
                grant,
            ),
        )
        .correlate(None)
    )


def readable_containers(resources, lab_id, user_id, project_id=None):
    scope = (
        project_visible(ResourceLot.project_id, lab_id, user_id)
        if project_id is None
        else lot_for_project(project_id, lab_id, user_id)
    )
    return (
        select(ResourceContainer.id)
        .outerjoin(ResourceLot, ResourceLot.id == ResourceContainer.lot_id)
        .where(
            ResourceContainer.lab_id == lab_id,
            ResourceContainer.resource_id.in_(resources),
            scope,
        )
        .correlate(None)
    )
