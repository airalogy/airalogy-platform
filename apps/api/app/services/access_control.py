from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.access_control import AccessGrant, AccessScopeType
from app.models.group import Group, GroupProject, GroupUser
from app.models.lab import LabRole, LabUser
from app.models.project import PROTOCOL_COLLABORATION, Project, ProjectRole, ProjectUser
from app.models.project_group import (
    ProjectGroupProtocol,
    ProjectGroupUser,
    ProtocolUser,
)
from app.models.protocol import Protocol

PROJECT_MANAGER_CAPABILITIES = frozenset(
    {
        "access.manage",
        "project.manage",
        "role.assign.other",
        "protocol.create",
        "protocol.delete",
        "protocol.update",
        "protocol.read",
        "assigner.execute",
        "record.create",
        "record.delete",
        "record.export",
        "record.read",
        "resource.read",
        "resource.operate",
        "resource.custody",
        "resource.manage",
        "inventory.read",
        "inventory.operate",
        "equipment.book",
        "equipment.service",
        "equipment.qualify",
        "equipment.activate",
        "research.read",
        "research.create",
        "research.run",
        "research.assign",
        "research.approve",
        "research.compute.use",
        "research.compute.manage",
        "research.service.use",
        "research.service.manage",
        "knowledge.read",
        "knowledge.create",
        "knowledge.manage",
        "knowledge.review",
        "knowledge.publish",
        "knowledge.import",
        "knowledge.export",
        "log.read",
        "log.write",
    }
)

LAB_ADMIN_CAPABILITIES = PROJECT_MANAGER_CAPABILITIES | {"team.manage", "access.audit.read", "role.assign.manager"}
ALL_CAPABILITIES = LAB_ADMIN_CAPABILITIES | {"lab.own", "knowledge.restricted.read"}

ROLE_CAPABILITIES: dict[str, frozenset[str]] = {
    "lab_owner": ALL_CAPABILITIES,
    "lab_admin": LAB_ADMIN_CAPABILITIES,
    "project_owner": PROJECT_MANAGER_CAPABILITIES | {"role.assign.manager"},
    "project_manager": PROJECT_MANAGER_CAPABILITIES,
    "protocol_reader": PROTOCOL_COLLABORATION[ProjectRole.PROTOCOL_READER],
    "protocol_recorder": PROTOCOL_COLLABORATION[ProjectRole.PROTOCOL_RECORDER],
    "protocol_author": PROTOCOL_COLLABORATION[ProjectRole.PROTOCOL_AUTHOR],
    "protocol_author_recorder": PROTOCOL_COLLABORATION[ProjectRole.PROTOCOL_AUTHOR_RECORDER],
    "protocol_reviser": frozenset({"protocol.read", "protocol.update", "record.create", "record.read", "assigner.execute"}),
    "protocol_editor": frozenset(
        {
            "protocol.create",
            "protocol.delete",
            "protocol.update",
            "protocol.read",
            "assigner.execute",
            "record.create",
            "record.delete",
            "record.read",
            "role.assign.other",
            "research.read",
            "research.create",
            "research.run",
            "research.assign",
            "research.compute.use",
            "research.service.use",
            "knowledge.read",
            "knowledge.create",
            "knowledge.import",
            "knowledge.export",
            "log.read",
            "log.write",
        }
    ),
    "contributor": frozenset(
        {
            "protocol.create",
            "protocol.read",
            "assigner.execute",
            "record.create",
            "record.read",
            "research.read",
            "research.create",
            "research.run",
            "research.compute.use",
            "research.service.use",
            "knowledge.read",
            "knowledge.create",
            "knowledge.import",
            "knowledge.export",
            "log.read",
            "log.write",
        }
    ),
    "recorder": frozenset(
        {
            "protocol.create",
            "protocol.read",
            "assigner.execute",
            "record.create",
            "record.read",
            "research.read",
            "research.run",
            "research.compute.use",
            "research.service.use",
            "knowledge.read",
            "knowledge.create",
            "knowledge.import",
            "knowledge.export",
            "log.read",
            "log.write",
        }
    ),
    "viewer": frozenset(
        {
            "protocol.read",
            "record.read",
            "research.read",
            "knowledge.read",
            "knowledge.export",
            "log.read",
        }
    ),
    "knowledge_librarian": frozenset(
        {
            "knowledge.read",
            "knowledge.create",
            "knowledge.manage",
            "knowledge.import",
            "knowledge.export",
        }
    ),
    "knowledge_reviewer": frozenset(
        {
            "knowledge.read",
            "knowledge.create",
            "knowledge.review",
            "knowledge.publish",
            "knowledge.export",
        }
    ),
    "knowledge_restricted_reader": frozenset(
        {"knowledge.read", "knowledge.restricted.read", "knowledge.export"}
    ),
    "lab_log_publisher": frozenset({"log.read", "log.write"}),
    "research_service_manager": frozenset(
        {
            "research.read",
            "research.service.use",
            "research.service.manage",
        }
    ),
    "research_compute_manager": frozenset(
        {
            "research.read",
            "research.compute.use",
            "research.compute.manage",
        }
    ),
    "resource_manager": frozenset(
        {
            "resource.read",
            "resource.operate",
            "resource.custody",
            "resource.manage",
            "inventory.read",
            "inventory.operate",
            "equipment.book",
            "equipment.service",
        }
    ),
    "resource_custodian": frozenset(
        {
            "resource.read",
            "resource.operate",
            "resource.custody",
            "inventory.read",
            "inventory.operate",
            "equipment.book",
            "equipment.service",
        }
    ),
    "resource_operator": frozenset(
        {
            "resource.read",
            "resource.operate",
            "inventory.read",
            "inventory.operate",
            "equipment.book",
        }
    ),
    "resource_viewer": frozenset({"resource.read", "inventory.read"}),
}

GRANTABLE_ROLE_KEYS = frozenset(ROLE_CAPABILITIES) - {"protocol_reviser", "protocol_author_recorder", "protocol_reader", "protocol_recorder", "protocol_author", "project_owner", "lab_owner", "lab_admin"}

ROLE_LABELS = {
    "lab_owner": "Lab owner",
    "lab_admin": "Lab administrator",
    "project_owner": "Project owner",
    "protocol_author": "Protocol editor (without recording)",
    "protocol_author_recorder": "Protocol reviser and record submitter",
    "protocol_reader": "Protocol reader",
    "protocol_recorder": "Protocol record submitter",
    "project_manager": "Project manager",
    "protocol_editor": "Protocol editor",
    "protocol_reviser": "Protocol reviser",
    "contributor": "Contributor",
    "recorder": "Recorder",
    "viewer": "Viewer",
    "resource_manager": "Resource manager",
    "resource_custodian": "Resource custodian",
    "resource_operator": "Resource operator",
    "resource_viewer": "Resource viewer",
    "knowledge_librarian": "Knowledge librarian",
    "knowledge_reviewer": "Knowledge reviewer",
    "knowledge_restricted_reader": "Restricted knowledge reader",
    "lab_log_publisher": "Lab Log publisher",
    "research_service_manager": "Research service manager",
    "research_compute_manager": "Research compute manager",
}

ROLE_LEGACY_PROJECT_ROLE = {
    "lab_owner": ProjectRole.OWNER,
    "lab_admin": ProjectRole.MANAGER,
    "project_owner": ProjectRole.OWNER,
    "protocol_author": ProjectRole.PROTOCOL_AUTHOR,
    "protocol_author_recorder": ProjectRole.PROTOCOL_AUTHOR_RECORDER,
    "protocol_reader": ProjectRole.PROTOCOL_READER,
    "protocol_recorder": ProjectRole.PROTOCOL_RECORDER,
    "project_manager": ProjectRole.MANAGER,
    "protocol_editor": ProjectRole.PROTOCOL_OWNER,
    "protocol_reviser": ProjectRole.PROTOCOL_EDITOR,
    "contributor": ProjectRole.COLLABORATOR,
    "recorder": ProjectRole.RECORDER,
    "viewer": ProjectRole.VIEWER,
}

ACCESS_MANAGE_ROLE_KEYS = frozenset(
    key
    for key, capabilities in ROLE_CAPABILITIES.items()
    if "access.manage" in capabilities
)

LEGACY_ROLE_KEY = {
    ProjectRole.OWNER: "project_owner",
    ProjectRole.PROTOCOL_AUTHOR: "protocol_author",
    ProjectRole.PROTOCOL_AUTHOR_RECORDER: "protocol_author_recorder",
    ProjectRole.PROTOCOL_READER: "protocol_reader",
    ProjectRole.PROTOCOL_RECORDER: "protocol_recorder",
    ProjectRole.MANAGER: "project_manager",
    ProjectRole.COLLABORATOR: "contributor",
    ProjectRole.PROTOCOL_OWNER: "protocol_editor",
    ProjectRole.PROTOCOL_EDITOR: "protocol_reviser",
    ProjectRole.RECORDER: "recorder",
    ProjectRole.RECORDER_SELF_ONLY: "recorder",
    ProjectRole.EXPLORER: "viewer",
    ProjectRole.EXPLORER_SELF_ONLY: "viewer",
    ProjectRole.VIEWER: "viewer",
    ProjectRole.VIEWER_SELF_ONLY: "viewer",
}

ACTION_CAPABILITY = {
    "set_role_manager": "role.assign.manager",
    "set_role_other": "role.assign.other",
    "create_project": "project.manage",
    "update_project": "project.manage",
    "delete_project": "project.manage",
    "create_protocol": "protocol.create",
    "delete_protocol": "protocol.delete",
    "update_protocol": "protocol.update",
    "read_protocol": "protocol.read",
    "read_project": "protocol.read",
    "exec_assigner": "assigner.execute",
    "create_record": "record.create",
    "delete_record": "record.delete",
    "export_records": "record.export",
    "read_record": "record.read",
    "read_resource": "resource.read",
    "operate_resource": "resource.operate",
    "manage_resource": "resource.manage",
    "read_inventory": "inventory.read",
    "operate_inventory": "inventory.operate",
    "book_equipment": "equipment.book",
    "service_equipment": "equipment.service",
    "read_research": "research.read",
    "create_research": "research.create",
    "run_research": "research.run",
    "assign_research": "research.assign",
    "approve_research": "research.approve",
    "use_research_compute": "research.compute.use",
    "manage_research_compute": "research.compute.manage",
    "use_research_service": "research.service.use",
    "manage_research_service": "research.service.manage",
    "read_knowledge": "knowledge.read",
    "create_knowledge": "knowledge.create",
    "manage_knowledge": "knowledge.manage",
    "review_knowledge": "knowledge.review",
    "publish_knowledge": "knowledge.publish",
    "import_knowledge": "knowledge.import",
    "export_knowledge": "knowledge.export",
    "read_restricted_knowledge": "knowledge.restricted.read",
    "read_log": "log.read",
    "write_log": "log.write",
}


@dataclass(frozen=True)
class AccessSource:
    source_type: str
    role_key: str
    scope_type: str
    scope_id: str
    inherited: bool = False
    grant_id: str | None = None
    expires_at: datetime | None = None
    subject_type: str | None = None
    subject_id: str | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "source_type": self.source_type,
            "role_key": self.role_key,
            "scope_type": self.scope_type,
            "scope_id": self.scope_id,
            "inherited": self.inherited,
            "grant_id": self.grant_id,
            "expires_at": self.expires_at.replace(tzinfo=UTC).isoformat() if self.expires_at else None,
            "subject_type": self.subject_type,
            "subject_id": self.subject_id,
        }


@dataclass
class AccessDecision:
    capabilities: set[str] = field(default_factory=set)
    role_keys: set[str] = field(default_factory=set)
    sources: list[AccessSource] = field(default_factory=list)

    def add(self, role_key: str, source: AccessSource) -> None:
        capabilities = ROLE_CAPABILITIES.get(role_key)
        if capabilities is None:
            return
        self.capabilities.update(capabilities)
        self.role_keys.add(role_key)
        self.sources.append(source)

    def allows(self, action_or_capability: str) -> bool:
        capability = ACTION_CAPABILITY.get(action_or_capability, action_or_capability)
        return capability in self.capabilities

    @property
    def strongest_project_role(self) -> ProjectRole | None:
        roles = [
            ROLE_LEGACY_PROJECT_ROLE[key]
            for key in self.role_keys
            if key in ROLE_LEGACY_PROJECT_ROLE
        ]
        return min(roles) if roles else None

    def as_dict(self) -> dict[str, Any]:
        return {
            "capabilities": sorted(self.capabilities),
            "role_keys": sorted(self.role_keys),
            "sources": [source.as_dict() for source in self.sources],
        }


def role_catalog() -> list[dict[str, Any]]:
    return [
        {
            "key": key,
            "label": ROLE_LABELS[key],
            "capabilities": sorted(capabilities),
            "grantable": key in GRANTABLE_ROLE_KEYS,
        }
        for key, capabilities in ROLE_CAPABILITIES.items()
    ]


def utcnow_naive() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


async def organizational_unit_ids_for_user(
    db_session: AsyncSession, user_id: UUID, lab_id: UUID
) -> set[int]:
    direct_ids = set(
        (
            await db_session.scalars(
                select(GroupUser.group_id)
                .join(Group, Group.id == GroupUser.group_id)
                .where(GroupUser.user_id == user_id, Group.lab_id == lab_id)
            )
        ).all()
    )
    if not direct_ids:
        return set()

    parents = dict(
        (
            await db_session.execute(
                select(Group.id, Group.parent_group_id).where(Group.lab_id == lab_id)
            )
        ).all()
    )
    result = set(direct_ids)
    for group_id in direct_ids:
        current = group_id
        visited: set[int] = set()
        while current in parents and parents[current] is not None:
            if current in visited:
                break
            visited.add(current)
            current = parents[current]
            result.add(current)
    return result


async def _project_scope_chain(
    db_session: AsyncSession, project: Project
) -> list[tuple[str, str]]:
    chain: list[tuple[str, str]] = [(AccessScopeType.PROJECT, str(project.id))]
    current = project
    visited = {project.id}
    while current.inherit_permissions and current.parent_project_id is not None:
        parent = await Project.find_by(db_session, [Project.id == current.parent_project_id])
        if parent is None or parent.id in visited or parent.lab_id != project.lab_id:
            break
        chain.append((AccessScopeType.PROJECT, str(parent.id)))
        visited.add(parent.id)
        current = parent
    if current.inherit_permissions:
        chain.append((AccessScopeType.LAB, str(project.lab_id)))
    return chain


async def resource_scope_chain(
    db_session: AsyncSession,
    lab_id: UUID,
    project: Project | None = None,
    protocol: Protocol | None = None,
) -> list[tuple[str, str]]:
    if protocol is not None:
        chain = [(AccessScopeType.PROTOCOL, str(protocol.id))]
        if not protocol.inherit_permissions:
            return chain
        if project is None:
            project = await Project.find(db_session, protocol.project_id)
        return chain + await _project_scope_chain(db_session, project)
    if project is not None:
        return await _project_scope_chain(db_session, project)
    return [(AccessScopeType.LAB, str(lab_id))]


def _grant_scope_id(grant: AccessGrant) -> str:
    if grant.scope_type == AccessScopeType.PROTOCOL:
        return str(grant.protocol_id)
    if grant.scope_type == AccessScopeType.PROJECT:
        return str(grant.project_id)
    if grant.scope_type == AccessScopeType.RESOURCE_TYPE:
        return str(grant.resource_type_id)
    if grant.scope_type == AccessScopeType.RESOURCE:
        return str(grant.resource_id)
    if grant.scope_type == AccessScopeType.LOCATION:
        return str(grant.location_id)
    return str(grant.lab_id)


async def resolve_resource_access(
    db_session: AsyncSession,
    user_id: UUID,
    lab_id: UUID,
    *,
    resource_type_id: UUID | None = None,
    resource_id: UUID | None = None,
    location_id: UUID | None = None,
) -> AccessDecision:
    """Resolve Lab and resource-scoped grants without requiring a Project."""

    decision = AccessDecision()
    membership = await LabUser.find_by(
        db_session, [LabUser.lab_id == lab_id, LabUser.user_id == user_id]
    )
    if membership is None:
        return decision
    if membership.role <= LabRole.MANAGER:
        role_key = (
            "lab_owner"
            if membership.role == LabRole.OWNER
            else "lab_admin"
        )
        decision.add(
            role_key,
            AccessSource(
                source_type="lab_membership",
                role_key=role_key,
                scope_type=AccessScopeType.LAB,
                scope_id=str(lab_id),
                subject_type="user",
                subject_id=str(user_id),
            ),
        )
    else:
        decision.add(
            "resource_viewer",
            AccessSource(
                source_type="lab_membership",
                role_key="resource_viewer",
                scope_type=AccessScopeType.LAB,
                scope_id=str(lab_id),
                subject_type="user",
                subject_id=str(user_id),
            ),
        )

    chain = [(AccessScopeType.LAB, str(lab_id))]
    if resource_type_id is not None:
        chain.insert(0, (AccessScopeType.RESOURCE_TYPE, str(resource_type_id)))
    if location_id is not None:
        chain.insert(0, (AccessScopeType.LOCATION, str(location_id)))
    if resource_id is not None:
        chain.insert(0, (AccessScopeType.RESOURCE, str(resource_id)))
    positions = {scope: index for index, scope in enumerate(chain)}
    org_unit_ids = await organizational_unit_ids_for_user(
        db_session, user_id, lab_id
    )
    subject_condition = AccessGrant.user_id == user_id
    if org_unit_ids:
        subject_condition = or_(
            subject_condition, AccessGrant.group_id.in_(org_unit_ids)
        )
    grants = (
        await db_session.scalars(
            select(AccessGrant).where(
                AccessGrant.lab_id == lab_id,
                AccessGrant.revoked_at.is_(None),
                or_(
                    AccessGrant.expires_at.is_(None),
                    AccessGrant.expires_at > utcnow_naive(),
                ),
                subject_condition,
            )
        )
    ).all()
    for grant in grants:
        scope = (grant.scope_type, _grant_scope_id(grant))
        position = positions.get(scope)
        if position is None or (position > 0 and not grant.inherit_to_children):
            continue
        subject_id = (
            grant.user_id if grant.user_id is not None else grant.group_id
        )
        decision.add(
            grant.role_key,
            AccessSource(
                source_type="grant",
                role_key=grant.role_key,
                scope_type=grant.scope_type,
                scope_id=scope[1],
                inherited=position > 0,
                grant_id=str(grant.id),
                expires_at=grant.expires_at,
                subject_type=grant.subject_type,
                subject_id=str(subject_id),
            ),
        )
    return decision


async def resolve_structured_access(
    db_session: AsyncSession,
    user_id: UUID,
    lab_id: UUID,
    project: Project | None = None,
    protocol: Protocol | None = None,
    *,
    include_legacy: bool = True,
) -> AccessDecision:
    decision = AccessDecision()
    chain = await resource_scope_chain(db_session, lab_id, project, protocol)
    chain_positions = {scope: index for index, scope in enumerate(chain)}

    lab_user = await LabUser.find_by(
        db_session, [LabUser.lab_id == lab_id, LabUser.user_id == user_id]
    )
    if lab_user is None:
        return decision
    if lab_user is not None and lab_user.role <= LabRole.MANAGER:
        role_key = "lab_owner" if lab_user.role == LabRole.OWNER else "lab_admin"
        decision.add(
            role_key,
            AccessSource(
                source_type="lab_membership",
                role_key=role_key,
                scope_type=AccessScopeType.LAB,
                scope_id=str(lab_id),
                inherited=chain[0][0] != AccessScopeType.LAB,
                subject_type="user",
                subject_id=str(user_id),
            ),
        )

    org_unit_ids = await organizational_unit_ids_for_user(db_session, user_id, lab_id)
    subject_condition = AccessGrant.user_id == user_id
    if org_unit_ids:
        subject_condition = or_(
            subject_condition, AccessGrant.group_id.in_(org_unit_ids)
        )
    grants = (
        await db_session.scalars(
            select(AccessGrant).where(
                AccessGrant.lab_id == lab_id,
                AccessGrant.revoked_at.is_(None),
                or_(AccessGrant.expires_at.is_(None), AccessGrant.expires_at > utcnow_naive()),
                subject_condition,
            )
        )
    ).all()
    for grant in grants:
        scope = (grant.scope_type, _grant_scope_id(grant))
        position = chain_positions.get(scope)
        if position is None or (position > 0 and not grant.inherit_to_children):
            continue
        subject_id = grant.user_id if grant.user_id is not None else grant.group_id
        decision.add(
            grant.role_key,
            AccessSource(
                source_type="grant",
                role_key=grant.role_key,
                scope_type=grant.scope_type,
                scope_id=scope[1],
                inherited=position > 0,
                grant_id=str(grant.id),
                expires_at=grant.expires_at,
                subject_type=grant.subject_type,
                subject_id=str(subject_id),
            ),
        )

    if include_legacy and project is not None:
        await _add_legacy_project_sources(
            db_session, decision, user_id, project, org_unit_ids
        )
        if protocol is not None:
            await _add_legacy_protocol_sources(db_session, decision, user_id, protocol)
    return decision


async def structured_project_ids_for_action(
    db_session: AsyncSession,
    user_id: UUID,
    projects: list[Project],
    action: str,
    *,
    role_key_filter: str | None = None,
    include_protocol_grants: bool = True,
) -> set[UUID]:
    """Resolve project access, optionally including discovery through a single protocol."""
    result: set[UUID] = set()
    projects_by_lab: dict[UUID, list[Project]] = {}
    for project in projects:
        projects_by_lab.setdefault(project.lab_id, []).append(project)

    for lab_id, candidates in projects_by_lab.items():
        membership = await LabUser.find_by(
            db_session, [LabUser.lab_id == lab_id, LabUser.user_id == user_id]
        )
        if membership is None:
            continue
        if membership.role <= LabRole.MANAGER:
            role_key = (
                "lab_owner" if membership.role == LabRole.OWNER else "lab_admin"
            )
            if (role_key_filter is None or role_key == role_key_filter) and ACTION_CAPABILITY.get(action, action) in ROLE_CAPABILITIES[role_key]:
                result.update(project.id for project in candidates)
                continue

        org_unit_ids = await organizational_unit_ids_for_user(
            db_session, user_id, lab_id
        )
        subject_condition = AccessGrant.user_id == user_id
        if org_unit_ids:
            subject_condition = or_(
                subject_condition, AccessGrant.group_id.in_(org_unit_ids)
            )
        grants = (
            await db_session.scalars(
                select(AccessGrant).where(
                    AccessGrant.lab_id == lab_id,
                    AccessGrant.revoked_at.is_(None),
                    or_(
                        AccessGrant.expires_at.is_(None),
                        AccessGrant.expires_at > utcnow_naive(),
                    ),
                    subject_condition,
                )
            )
        ).all()
        capability = ACTION_CAPABILITY.get(action, action)
        grants = [
            grant
            for grant in grants
            if (role_key_filter is None or grant.role_key == role_key_filter)
            and capability in ROLE_CAPABILITIES.get(grant.role_key, frozenset())
        ]
        if not grants:
            continue

        all_projects = (
            await db_session.scalars(select(Project).where(Project.lab_id == lab_id))
        ).all()
        project_map = {project.id: project for project in all_projects}
        protocol_project_ids: dict[UUID, UUID] = {}
        protocol_ids = [
            grant.protocol_id for grant in grants if grant.protocol_id is not None
        ]
        if include_protocol_grants and protocol_ids and capability == "protocol.read":
            protocol_project_ids = dict(
                (
                    await db_session.execute(
                        select(Protocol.id, Protocol.project_id).where(
                            Protocol.id.in_(protocol_ids)
                        )
                    )
                ).all()
            )

        for project in candidates:
            chain: list[tuple[str, str]] = [
                (AccessScopeType.PROJECT, str(project.id))
            ]
            current = project
            visited = {project.id}
            while current.inherit_permissions and current.parent_project_id is not None:
                parent = project_map.get(current.parent_project_id)
                if parent is None or parent.id in visited:
                    break
                chain.append((AccessScopeType.PROJECT, str(parent.id)))
                visited.add(parent.id)
                current = parent
            if current.inherit_permissions:
                chain.append((AccessScopeType.LAB, str(lab_id)))
            positions = {scope: index for index, scope in enumerate(chain)}
            for grant in grants:
                if (
                    grant.protocol_id is not None
                    and protocol_project_ids.get(grant.protocol_id) == project.id
                ):
                    result.add(project.id)
                    break
                scope = (grant.scope_type, _grant_scope_id(grant))
                position = positions.get(scope)
                if position is not None and (
                    position == 0 or grant.inherit_to_children
                ):
                    result.add(project.id)
                    break
    return result


async def structured_protocol_ids_for_action(
    db_session: AsyncSession,
    user_id: UUID,
    project: Project,
    protocols: list[Protocol],
    action: str,
) -> set[UUID]:
    if not protocols:
        return set()

    membership = await LabUser.find_by(
        db_session,
        [LabUser.lab_id == project.lab_id, LabUser.user_id == user_id],
    )
    if membership is None:
        return set()

    capability = ACTION_CAPABILITY.get(action, action)
    if membership.role <= LabRole.MANAGER:
        role_key = "lab_owner" if membership.role == LabRole.OWNER else "lab_admin"
        if capability in ROLE_CAPABILITIES[role_key]:
            return {protocol.id for protocol in protocols}

    org_unit_ids = await organizational_unit_ids_for_user(
        db_session, user_id, project.lab_id
    )
    subject_condition = AccessGrant.user_id == user_id
    if org_unit_ids:
        subject_condition = or_(
            subject_condition, AccessGrant.group_id.in_(org_unit_ids)
        )
    grants = list(
        (
            await db_session.scalars(
                select(AccessGrant).where(
                    AccessGrant.lab_id == project.lab_id,
                    AccessGrant.revoked_at.is_(None),
                    or_(
                        AccessGrant.expires_at.is_(None),
                        AccessGrant.expires_at > utcnow_naive(),
                    ),
                    subject_condition,
                )
            )
        ).all()
    )
    grants = [
        grant
        for grant in grants
        if capability in ROLE_CAPABILITIES.get(grant.role_key, frozenset())
    ]
    if not grants:
        return set()

    project_chain = await _project_scope_chain(db_session, project)
    result: set[UUID] = set()
    for protocol in protocols:
        chain = [(AccessScopeType.PROTOCOL, str(protocol.id))]
        if protocol.inherit_permissions:
            chain.extend(project_chain)
        positions = {scope: index for index, scope in enumerate(chain)}
        for grant in grants:
            position = positions.get((grant.scope_type, _grant_scope_id(grant)))
            if position is not None and (position == 0 or grant.inherit_to_children):
                result.add(protocol.id)
                break
    return result


async def manageable_scope_ids(
    db_session: AsyncSession, user_id: UUID, lab_id: UUID
) -> tuple[bool, set[UUID], set[UUID]]:
    membership = await LabUser.find_by(
        db_session, [LabUser.lab_id == lab_id, LabUser.user_id == user_id]
    )
    if membership is None:
        return False, set(), set()

    projects = list(
        (
            await db_session.scalars(
                select(Project).where(
                    Project.lab_id == lab_id,
                    Project.deleted_at.is_(None),
                )
            )
        ).all()
    )
    project_id_set = {project.id for project in projects}
    protocols = list(
        (
            await db_session.scalars(
                select(Protocol).where(
                    Protocol.project_id.in_(project_id_set),
                    Protocol.deleted_at.is_(None),
                )
            )
        ).all()
    ) if project_id_set else []

    if membership.role <= LabRole.MANAGER:
        return True, project_id_set, {protocol.id for protocol in protocols}

    lab_decision = await resolve_structured_access(
        db_session, user_id, lab_id, include_legacy=False
    )
    lab_access = lab_decision.allows("access.manage")
    structured_project_ids = await structured_project_ids_for_action(
        db_session, user_id, projects, "access.manage"
    )
    org_unit_ids = await organizational_unit_ids_for_user(
        db_session, user_id, lab_id
    )

    legacy_project_ids = set(
        (
            await db_session.scalars(
                select(ProjectUser.project_id).where(
                    ProjectUser.user_id == user_id,
                    ProjectUser.project_id.in_(project_id_set),
                    ProjectUser.role <= ProjectRole.MANAGER,
                )
            )
        ).all()
    ) if project_id_set else set()
    if org_unit_ids and project_id_set:
        legacy_project_ids.update(
            (
                await db_session.scalars(
                    select(GroupProject.project_id).where(
                        GroupProject.group_id.in_(org_unit_ids),
                        GroupProject.project_id.in_(project_id_set),
                        GroupProject.role <= ProjectRole.MANAGER,
                    )
                )
            ).all()
        )
    project_ids = structured_project_ids | legacy_project_ids

    protocol_ids = {
        protocol.id
        for protocol in protocols
        if protocol.project_id in legacy_project_ids
        or (
            protocol.inherit_permissions
            and protocol.project_id in structured_project_ids
        )
    }
    protocol_id_set = {protocol.id for protocol in protocols}
    if protocol_id_set:
        subject_condition = AccessGrant.user_id == user_id
        if org_unit_ids:
            subject_condition = or_(
                subject_condition, AccessGrant.group_id.in_(org_unit_ids)
            )
        exact_protocol_ids = (
            await db_session.scalars(
                select(AccessGrant.protocol_id).where(
                    AccessGrant.lab_id == lab_id,
                    AccessGrant.scope_type == AccessScopeType.PROTOCOL,
                    AccessGrant.protocol_id.in_(protocol_id_set),
                    AccessGrant.role_key.in_(ACCESS_MANAGE_ROLE_KEYS),
                    AccessGrant.revoked_at.is_(None),
                    or_(
                        AccessGrant.expires_at.is_(None),
                        AccessGrant.expires_at > utcnow_naive(),
                    ),
                    subject_condition,
                )
            )
        ).all()
        protocol_ids.update(item for item in exact_protocol_ids if item is not None)
        protocol_ids.update(
            (
                await db_session.scalars(
                    select(ProtocolUser.protocol_id).where(
                        ProtocolUser.user_id == user_id,
                        ProtocolUser.protocol_id.in_(protocol_id_set),
                        ProtocolUser.role <= ProjectRole.MANAGER,
                    )
                )
            ).all()
        )
        protocol_ids.update(
            (
                await db_session.scalars(
                    select(ProjectGroupProtocol.protocol_id)
                    .join(
                        ProjectGroupUser,
                        ProjectGroupProtocol.project_group_id
                        == ProjectGroupUser.project_group_id,
                    )
                    .where(
                        ProjectGroupUser.user_id == user_id,
                        ProjectGroupProtocol.protocol_id.in_(protocol_id_set),
                        ProjectGroupProtocol.role <= ProjectRole.MANAGER,
                    )
                )
            ).all()
        )
    return lab_access, project_ids, protocol_ids


async def _add_legacy_project_sources(
    db_session: AsyncSession,
    decision: AccessDecision,
    user_id: UUID,
    project: Project,
    org_unit_ids: set[int],
) -> None:
    direct_roles = (
        await db_session.scalars(
            select(ProjectUser.role).where(
                ProjectUser.user_id == user_id, ProjectUser.project_id == project.id
            )
        )
    ).all()
    org_unit_roles: list[int] = []
    if org_unit_ids:
        org_unit_roles = list(
            (
                await db_session.scalars(
                    select(GroupProject.role).where(
                        GroupProject.group_id.in_(org_unit_ids),
                        GroupProject.project_id == project.id,
                    )
                )
            ).all()
        )
    for role_value in [*direct_roles, *org_unit_roles]:
        role = ProjectRole(role_value)
        role_key = LEGACY_ROLE_KEY[role]
        decision.add(
            role_key,
            AccessSource(
                source_type="legacy_project_role",
                role_key=role_key,
                scope_type=AccessScopeType.PROJECT,
                scope_id=str(project.id),
                subject_type="user",
                subject_id=str(user_id),
            ),
        )


async def _add_legacy_protocol_sources(
    db_session: AsyncSession,
    decision: AccessDecision,
    user_id: UUID,
    protocol: Protocol,
) -> None:
    direct_roles = (
        await db_session.scalars(
            select(ProtocolUser.role).where(
                ProtocolUser.user_id == user_id, ProtocolUser.protocol_id == protocol.id
            )
        )
    ).all()
    project_group_roles = (
        await db_session.scalars(
            select(ProjectGroupProtocol.role)
            .join(
                ProjectGroupUser,
                ProjectGroupProtocol.project_group_id == ProjectGroupUser.project_group_id,
            )
            .where(
                ProjectGroupProtocol.protocol_id == protocol.id,
                ProjectGroupUser.user_id == user_id,
            )
        )
    ).all()
    for role_value in [*direct_roles, *project_group_roles]:
        role = ProjectRole(role_value)
        role_key = LEGACY_ROLE_KEY[role]
        decision.add(
            role_key,
            AccessSource(
                source_type="legacy_protocol_role",
                role_key=role_key,
                scope_type=AccessScopeType.PROTOCOL,
                scope_id=str(protocol.id),
                subject_type="user",
                subject_id=str(user_id),
            ),
        )


def can_delegate(actor: AccessDecision, role_key: str) -> bool:
    requested = ROLE_CAPABILITIES.get(role_key)
    return (
        role_key in GRANTABLE_ROLE_KEYS
        and requested is not None
        and (role_key != "project_manager" or actor.allows("role.assign.manager"))
        and "access.manage" in actor.capabilities
        and requested.issubset(actor.capabilities)
    )
